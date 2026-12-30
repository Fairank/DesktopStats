"""Watch one child through a private in-memory heartbeat, without importing Qt in its parent."""

import ctypes as c
import logging
import mmap
import os
import struct
import subprocess
import sys
import time
from ctypes import wintypes as w
from functools import cache

from memory_pressure import read_memory

POLL_SECONDS = 5
STARTUP_GRACE = 60
STALE_SECONDS = 45
RECOVERY_GRACE = 30
HANG_EXIT = 74
_ENV = "_DESKTOP_STATS_HEARTBEAT"
_FRAME = struct.Struct("<QQ?")  # serial, owned session-notification HWND, safe to replace
log = logging.getLogger("recovery")


@cache
def _kernel():
    k = c.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [c.c_void_p, w.BOOL, w.LPCWSTR]
    k.CreateMutexW.restype = w.HANDLE
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.WaitForSingleObject.restype = w.DWORD
    for fn in (k.ReleaseMutex, k.CloseHandle):
        fn.argtypes, fn.restype = [w.HANDLE], w.BOOL
    k.CheckRemoteDebuggerPresent.argtypes = [w.HANDLE, c.POINTER(w.BOOL)]
    k.CheckRemoteDebuggerPresent.restype = w.BOOL
    return k


class Heartbeat:
    """Per-launch pagefile mapping and mutex. No files or reopened PIDs."""

    def __init__(self, name):
        self.page = mmap.mmap(-1, _FRAME.size, tagname=name)
        self.mutex = _kernel().CreateMutexW(None, False, name + "-guard")
        if not self.mutex:
            self.page.close()
            raise c.WinError(c.get_last_error())

    def close(self):
        self.page.close()
        if self.mutex:
            _kernel().CloseHandle(self.mutex)
            self.mutex = None

    def read(self):
        return _FRAME.unpack_from(self.page)

    def publish(self, hwnd, safe):
        # The desktop cannot re-enter an editor while the final ownership check runs.
        acquired = _kernel().WaitForSingleObject(self.mutex, 0xFFFFFFFF)
        if acquired not in (0, 0x80):  # acquired or abandoned
            raise c.WinError(c.get_last_error())
        try:
            _FRAME.pack_into(self.page, 0, self.read()[0] + 1, hwnd, safe)
        finally:
            _kernel().ReleaseMutex(self.mutex)

    def retire_if_unchanged(self, process, expected, cancelled):
        # Never wait for an unresponsive child to unlock anything.
        acquired = _kernel().WaitForSingleObject(self.mutex, 0)
        if acquired not in (0, 0x80):
            return False
        try:
            if (acquired or not expected[0] or not expected[1] or not expected[2]
                    or self.read() != expected or process.poll() is not None
                    or not _owned_and_hung(process, expected[1]) or cancelled()):
                return False
            # Popen.terminate on Windows uses this exact creation handle, never a PID lookup.
            process.terminate()
            return True
        finally:
            _kernel().ReleaseMutex(self.mutex)


@cache
def _user():
    u = c.WinDLL("user32", use_last_error=True)
    u.OpenInputDesktop.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    u.OpenInputDesktop.restype = w.HANDLE
    u.CloseDesktop.argtypes = [w.HANDLE]
    u.GetUserObjectInformationW.argtypes = [
        w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD),
    ]
    u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    u.IsHungAppWindow.argtypes = [w.HWND]
    u.SendMessageTimeoutW.argtypes = [
        w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t),
    ]
    u.SendMessageTimeoutW.restype = c.c_ssize_t
    return u


def _interactive():
    # A locked desktop or UAC prompt generally denies access altogether. Also
    # verify the desktop name and reject disconnected remote sessions.
    user = _user()
    handle = user.OpenInputDesktop(0, False, 0x1)  # DESKTOP_READOBJECTS
    if not handle:
        return False
    try:
        name, size = c.create_unicode_buffer(128), w.DWORD()
        if not user.GetUserObjectInformationW(handle, 2, name, c.sizeof(name), c.byref(size)):
            return False
        if name.value.casefold() != "default":
            return False
    finally:
        user.CloseDesktop(handle)
    wts = c.WinDLL("wtsapi32", use_last_error=True)
    state = c.POINTER(w.DWORD)()
    wts.WTSQuerySessionInformationW.argtypes = [
        w.HANDLE, w.DWORD, c.c_int, c.POINTER(c.POINTER(w.DWORD)), c.POINTER(w.DWORD),
    ]
    wts.WTSFreeMemory.argtypes = [c.c_void_p]
    if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 8, c.byref(state), c.byref(size)):
        return False
    try:
        return bool(state) and size.value >= 4 and state[0] == 0  # WTSActive
    finally:
        wts.WTSFreeMemory(state)


def _eligible(process):
    memory = read_memory()
    if not memory or not memory.recovered or not _interactive():
        return False
    debug = w.BOOL(True)
    return bool(_kernel().CheckRemoteDebuggerPresent(int(process._handle), c.byref(debug))
                and not debug.value)


def _owned_and_hung(process, hwnd):
    pid = w.DWORD()
    user = _user()
    return bool(hwnd and user.GetWindowThreadProcessId(hwnd, c.byref(pid))
                and pid.value == process.pid and user.IsHungAppWindow(hwnd))


def _probe(process, hwnd):
    """Ask Windows to wake the app with WM_NULL. Only a confirmed timeout counts."""
    if not _owned_and_hung(process, hwnd):
        return False
    result = c.c_size_t()
    c.set_last_error(0)
    # SMTO_BLOCK | SMTO_ERRORONEXIT. Never hold the mutex during a bounded probe.
    start = time.monotonic()
    replied = _user().SendMessageTimeoutW(hwnd, 0, 0, 0, 0x21, 750, c.byref(result))
    error = c.get_last_error()
    return bool(not replied and (error == 1460 or (error == 0 and time.monotonic() - start >= .7))
                and _owned_and_hung(process, hwnd))


class HangCheck:
    """A missed sample is not a hung UI. Require multiple observations after startup."""

    def __init__(self):
        self.started = self.last_check = self.last_beat = time.monotonic()
        self.frame = None
        self.warning = None
        self.confirmed = None

    def check(self, process, channel, cancelled, report):
        now, frame = time.monotonic(), channel.read()
        gap, self.last_check = now - self.last_check, now
        if frame != self.frame or not 0 <= gap <= 2 * POLL_SECONDS:
            # Resume, debugger pause or a long scheduling gap restarts the observation.
            self.frame, self.last_beat = frame, now
            self.warning = self.confirmed = None
            return False
        if now - self.started < STARTUP_GRACE or now - self.last_beat < STALE_SECONDS:
            return False
        if cancelled() or not _eligible(process):
            self.last_beat, self.confirmed = now, None
            return False
        serial, hwnd, safe = frame
        if self.warning is None:
            self.warning = now
            log.warning("Desktop heartbeat overdue, checking responsiveness (safe=%s)", safe)
            report("hang", seconds=int(now - self.last_beat), safe=int(bool(serial and hwnd and safe)))
        if not serial or not safe or not hwnd or not _probe(process, hwnd):
            self.confirmed = None
            return False
        if self.confirmed is None:
            self.confirmed = now
        if now - self.confirmed < RECOVERY_GRACE or not _eligible(process):
            return False
        return channel.retire_if_unchanged(process, frame, cancelled)


def wait_for_worker(command, cancelled, report, restarting):
    """Wait on the process handle. Only stale UI heartbeats require native probes."""
    name = "Local\\DesktopStatsPulse-" + os.urandom(16).hex()
    try:
        channel = Heartbeat(name)
    except (OSError, MemoryError):
        log.exception("Heartbeat unavailable, retaining crash-only supervision")
        return subprocess.run(command, creationflags=subprocess.CREATE_NO_WINDOW).returncode
    try:
        process = subprocess.Popen(command, env={**os.environ, _ENV: name},
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            check = HangCheck()
            while True:
                try:
                    return process.wait(timeout=POLL_SECONDS)
                except subprocess.TimeoutExpired:
                    if cancelled():
                        return process.wait()
                    if restarting and channel.read()[0]:
                        report("restarted")
                        restarting = False
                    if check.check(process, channel, cancelled, report):
                        log.warning("Unresponsive background desktop retired after the recovery grace period")
                        process.wait()
                        return HANG_EXIT
        except Exception:
            # A failed observer must never leave an unowned child and start a duplicate.
            log.exception("Heartbeat check failed, retaining crash-only supervision")
            return process.wait()
    finally:
        channel.close()


def _safe(runtime):
    """Revoke permission for any editor, modal UI, pending input or uncertain state."""
    if (runtime.shutting_down or runtime.hibernating or runtime._settings_loading
            or runtime.drag_origins or runtime.controller.dirty is not False
            or runtime.memory_guard.active or sys.gettrace() is not None):
        return False
    if runtime.settings is not None and (
            runtime._settings_window().isVisible() or runtime.settings.isVisible()
            or runtime.settings.property("pendingEdits") is not False):
        return False
    app = runtime.app
    return not (app.activeModalWidget() or app.activePopupWidget() or app.mouseButtons()
                or app.modalWindow() or app.focusWindow())


def attach_watchdog(runtime):
    """Attach to the existing GUI timer. The supervisor never imports Qt."""
    name = os.environ.pop(_ENV, None)
    if not name or not runtime.supervised:
        return None
    from PySide6.QtCore import QObject

    class DesktopPulse(QObject):
        def __init__(self):
            super().__init__(runtime)
            self.channel = Heartbeat(name)
            self.hwnd = getattr(runtime.session_notifications, "_handle", None) or 0
            self.allowed = False
            self.beats = 0
            runtime.memory_timer.timeout.connect(self.beat)
            runtime.controller.draftChanged.connect(self.hold)
            runtime.controller.moveStarted.connect(self.hold)
            runtime.controller.menuRequested.connect(self.hold)
            runtime.app.focusWindowChanged.connect(self.hold)
            runtime.app.aboutToQuit.connect(self.close)

        def hold(self, *_):
            if self.channel and self.allowed:
                self.channel.publish(self.hwnd, False)
                self.allowed = False

        def beat(self):
            if not self.channel:
                return
            try:
                allowed = _safe(runtime)
            except (AttributeError, RuntimeError, TypeError):
                allowed = False
            self.channel.publish(self.hwnd, allowed)
            self.beats += 1
            self.allowed = allowed

        def close(self):
            if self.channel:
                self.hold()
                self.channel.close()
                self.channel = None

    try:
        return DesktopPulse()
    except (OSError, MemoryError):
        log.exception("Desktop heartbeat could not attach")
        return None
