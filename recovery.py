"""Small Windows supervisor. No Qt, hardware polling or desktop in this process."""

import ctypes as c
import hashlib
import json
import logging
import sys
import time
from collections import deque
from ctypes import wintypes as w
from functools import cache
from logging.handlers import RotatingFileHandler
from pathlib import Path

from memory_pressure import StableMemory, read_memory
from watchdog import HANG_EXIT, wait_for_worker

MEMORY_EXIT = 73
RETRY_DELAYS = (30, 60, 120)
RETRY_WINDOW = 600
log = logging.getLogger("recovery")


@cache
def _kernel():
    k = c.WinDLL("kernel32", use_last_error=True)
    k.CreateEventW.argtypes = [c.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
    k.CreateEventW.restype = w.HANDLE
    k.OpenEventW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    k.OpenEventW.restype = w.HANDLE
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.WaitForSingleObject.restype = w.DWORD
    for func in (k.SetEvent, k.CloseHandle):
        func.argtypes, func.restype = [w.HANDLE], w.BOOL
    return k


def _key(profile):
    return "Local\\DesktopStatsRecovery-" + hashlib.sha256(profile.ipc_key.encode()).hexdigest()[:24]


class Event:
    """One session-local, profile-specific lifetime. Windows removes it on last close."""

    def __init__(self, name, *, create=False):
        kernel = _kernel()
        self.name = name
        if create:
            c.set_last_error(0)
            self.handle = kernel.CreateEventW(None, True, False, name)
            self.owner = c.get_last_error() != 183  # ERROR_ALREADY_EXISTS
        else:
            self.owner = False
            self.handle = kernel.OpenEventW(0x100002, False, name)  # SYNCHRONIZE | EVENT_MODIFY_STATE
            if not self.handle and c.get_last_error() == 2:
                return
        if not self.handle:
            raise c.WinError(c.get_last_error())

    def wait(self, ms=0):
        state = _kernel().WaitForSingleObject(self.handle, ms)
        if state not in (0, 258):
            raise c.WinError(c.get_last_error())
        return state == 0

    def signal(self):
        if self.handle and not _kernel().SetEvent(self.handle):
            raise c.WinError(c.get_last_error())

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.handle:
            _kernel().CloseHandle(self.handle)
            self.handle = None


def stop_recovery(profile, *, wait=False):
    """Cancel pending recovery on intentional exit, including during an upgrade."""
    name = _key(profile)
    with Event(name) as event:
        if not event.handle:
            return
        event.signal()
    if wait:
        for _ in range(50):
            time.sleep(0.1)
            with Event(name) as event:
                if not event.handle:
                    return
        raise RuntimeError("Desktop Stats recovery is still exiting. Retry installation later.")


def _cancelled(stop, ms=0):
    return stop.wait(ms) or bool(c.windll.user32.GetSystemMetrics(0x2000))  # SM_SHUTTINGDOWN


def supervisor_stopped(profile):
    with Event(_key(profile)) as stop:
        return not stop.handle or _cancelled(stop)


def _wait_for_memory(stop, delay):
    """Sleep on a cancellable kernel event until the system can host the desktop."""
    with Event(stop.name + "-waiting", create=True):
        gate = StableMemory()
        deadline = time.monotonic() + delay
        while not _cancelled(stop):
            now = time.monotonic()
            if gate.update(read_memory(), now) and now >= deadline:
                return True
            if _cancelled(stop, 3000):
                break
    return False


def _launch(arguments, *, stop=None, report=None, restarting=False):
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(Path(__file__).with_name("app.py")))
    return wait_for_worker(
        [*command, "--supervised", *arguments],
        lambda: stop is None or _cancelled(stop), report, restarting,
    )


def supervise(stop, arguments, *, directory=None):
    """One worker at a time. Ordinary exit ends supervision, pressure pauses it."""
    def report(kind, **details):
        if directory is not None:
            try:
                from incidents import record_event

                record_event(directory, kind, **details)
            except Exception:
                log.exception("Unable to record recovery incident")

    failures = deque()
    sample = read_memory()
    delay = 0
    restarting = False
    waiting = bool(sample and sample.level != "normal")
    while not _cancelled(stop):
        if waiting:
            log.info("Waiting for stable memory before starting the desktop (delay %ds)", delay)
            if not _wait_for_memory(stop, delay) or _cancelled(stop):
                return 0
        try:
            if directory is None:
                code = _launch(arguments)
            else:
                code = _launch(arguments, stop=stop, report=report, restarting=restarting)
        except (OSError, MemoryError):
            log.exception("Could not start desktop worker")
            code = 1
        if not code or _cancelled(stop):
            return 0
        arguments = ["--background"]
        restarting = True
        waiting = True
        delay = 0
        if code == MEMORY_EXIT:
            log.warning("Desktop released for low memory")
            continue
        if code != HANG_EXIT:
            report("crash", code=code)
        now = time.monotonic()
        while failures and now - failures[0] >= RETRY_WINDOW:
            failures.popleft()
        if len(failures) >= len(RETRY_DELAYS):
            report("retry_limit", code=code)
            log.error("Retry limit reached after exit %#x. Start Desktop Stats manually.", code)
            return 1
        delay = RETRY_DELAYS[len(failures)]
        failures.append(now)
        log.warning("Unexpected desktop exit %#x. Retry in at least %ds", code, delay)
    return 0


def dispatch(profile, args):
    """Return an exit code or None to continue to the worker / existing Qt IPC."""
    name = _key(profile)
    if args.supervised:
        if supervisor_stopped(profile):
            return 0
        sample = read_memory()
        return MEMORY_EXIT if sample and sample.level != "normal" else None
    with Event(name + "-waiting") as paused:
        if paused.handle:
            if args.quit:
                stop_recovery(profile)
                print(json.dumps({"ok": True, "running": False, "recovery_waiting": False}))
            elif args.status or args.diagnose:
                print(json.dumps({"ok": False, "running": False, "recovery_waiting": True}))
            return 0
    if args.quit:
        stop_recovery(profile)
    if args.status or args.quit or args.diagnose:
        return None
    with Event(name, create=True) as stop:
        if not stop.owner:
            # A second click may show settings, but must never start its own worker.
            return 0 if args.background else None
        profile.directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            profile.directory / "recovery.log", maxBytes=65536, backupCount=1, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        try:
            return supervise(stop, sys.argv[1:], directory=profile.directory)
        finally:
            log.removeHandler(handler)
            handler.close()
