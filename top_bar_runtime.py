"""Owned, opt-in AppBar presentation over the existing controller's readings.

No collector, display change, native API or window creation occurs on import or
manager construction. Native calls are lazy and require an explicitly enabled
saved configuration on the Windows platform. Tests inject an entirely fake adapter.
"""

from __future__ import annotations

import copy
import ctypes as c
import math
import os
import secrets
import sys
from collections import OrderedDict
from ctypes import wintypes as w
from dataclasses import dataclass
from types import SimpleNamespace

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QAbstractNativeEventFilter,
    QModelIndex,
    QObject,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QCursor, QFont, QFontMetricsF
from PySide6.QtQml import QQmlComponent

from appbar_platform import (
    ABM_QUERYPOS,
    WINDOW_GENERATION_PROPERTY,
    AppBarError,
    AppBarSession,
    NativeAppBarBackend,
)
from compact_labels import label_options
from modern_menu import ModernMenu as QMenu
from modern_menu import set_action_icon
from native_card import ui_font
from skin_styles import GLASS_SKINS, effective_skin, glass_options, palette
from stats_config import ASSETS
from top_bar_config import MAX_ITEM_WIDTH, MIN_ITEM_WIDTH, screen_rows, screen_style, top_bar_style, valid_width
from top_bar_layout import MetricItem, PixelRect, highlight_rows, plan_top_bar, present_metric

OVERFLOW = "__overflow__"
CODEX_ROWS = ("__codex__", "__codex_0__", "__codex_1__")
WM_ACTIVATE, WM_WINDOWPOSCHANGED, WM_DISPLAYCHANGE = 0x0006, 0x0047, 0x007E
WM_DPICHANGED, WM_NCDESTROY = 0x02E0, 0x0082
ABN_POSCHANGED, ABN_FULLSCREENAPP = 1, 2


class MonitorInfo(c.Structure):
    _fields_ = [
        ("cbSize", c.c_uint32),
        ("rcMonitor", w.RECT),
        ("rcWork", w.RECT),
        ("dwFlags", c.c_uint32),
        ("szDevice", c.c_wchar * 32),
    ]


@dataclass
class Binding:
    window: object
    token: object
    screen_name: str
    monitor: PixelRect
    work: PixelRect
    dpi: int
    monitor_handle: int = 0
    screen: object = None

    @property
    def hwnd(self):
        return self.token.hwnd


@dataclass(frozen=True)
class ScreenIdentity:
    native_id: str
    monitor_handle: int
    friendly_name: str


class WindowPreparationError(AppBarError):
    """Keep an owned HWND alive when its generation cleanup is not confirmed."""

    def __init__(self, message, binding):
        super().__init__(message)
        self.binding = binding


class BarMaterial:
    """One own-window blur backend, retained until its clear is confirmed."""

    def __init__(self, backend, validate):
        self.backend, self._validate = backend, validate
        self.bridge, self.binding = None, None
        self.attempted = False
        self.cleanup = {}
        self.closed = False
        self._prepare_before_show = None
        self.bound_surface = None

    def bind(self, binding):
        self.binding = binding
        status = getattr(self.bridge, "status", None)
        context = status() if callable(status) else None
        self.bound_surface = ((context.get("surface_serial"), context.get("surface_handle"))
                              if isinstance(context, dict) else None)

    def check(self, handle):
        if self.binding is None or handle != self.binding.hwnd:
            raise AppBarError("Top bar material has no current prepared window")
        self._validate(self.binding.token)

    def apply(self, handle, enabled, policy):
        if self.closed:
            raise AppBarError("Top bar material is closed")
        self.check(handle)
        self.attempted = True
        report = self.backend.apply(handle, enabled=enabled, policy=policy)
        report["coating_translucent"] = bool(
            report.get("coating_allowed") and report.get("blur_configured")
            and report.get("ok") and enabled
        )
        if not report["coating_translucent"]:
            report["material"] = "solid"
        report["compositing_verified"] = False
        return report

    def clear(self, handle):
        if not self.attempted:
            return dict(ok=True, cleanup_complete=True, noop=True)
        self.check(handle)
        result = self.backend.clear(handle)
        if result.get("cleanup_complete"):
            self.attempted = False
        return result

    def request(self, reason):
        return self.bridge.request(reason)

    def prepare_before_show(self):
        """Details-only bootstrap, after a hidden HWND has been retained."""
        if self.closed:
            raise AppBarError("Top bar material is closed")
        if self._prepare_before_show is not None:
            return self._prepare_before_show()
        return None

    def status(self):
        return dict(self.bridge.status(), material_cleanup=dict(self.cleanup))

    def close(self):
        self.closed = True
        self.bridge.close()
        if self.attempted:
            self.check(self.binding.hwnd)
        self.cleanup = self.backend.close()
        if not self.cleanup.get("complete") or not self.cleanup.get("ok"):
            raise AppBarError("Own top bar material cleanup is incomplete")
        self.attempted = False

    def deleteLater(self):
        self.bridge.deleteLater()


class WindowsTopBarAdapter:
    """Own-window AppBar operations and read-only Shell generation metadata."""

    native = True

    def __init__(self, *, shell_identity_reader=None):
        self.backend = NativeAppBarBackend()
        self._functions = None
        self._native_api_loaded = False
        self._shell_identity_reader = shell_identity_reader
        self._monitor_info_function = None
        self.callback_message = self.taskbar_message = 0

    def _monitor_info(self, monitor):
        # Inventory resolution must not register AppBar messages or create an
        # HWND. Tests may inject this exact read-only function with the API set.
        function = (self._functions or {}).get("monitor_info")
        if function is None:
            if self._monitor_info_function is None:
                if sys.platform != "win32":
                    raise AppBarError("Windows screen identity is unavailable on this platform")
                function = c.WinDLL("user32", use_last_error=True).GetMonitorInfoW
                function.argtypes = [c.c_void_p, c.POINTER(MonitorInfo)]
                function.restype = c.c_int32
                self._monitor_info_function = function
            function = self._monitor_info_function
        info = MonitorInfo()
        info.cbSize = c.sizeof(MonitorInfo)
        if not function(monitor, c.byref(info)) or not info.szDevice:
            raise AppBarError("Selected Qt screen's native monitor information is unavailable")
        return info

    def screen_identity(self, screen):
        """Map this QScreen's actual HMONITOR, never its label or logical geometry."""
        try:
            interface = screen.nativeInterface()
            monitor = int(interface.handle())
        except (AttributeError, RuntimeError, TypeError, ValueError, OverflowError) as error:
            raise AppBarError(
                "Selected Qt screen's Windows native interface is unavailable"
            ) from error
        if not 0 < monitor < 1 << (c.sizeof(c.c_void_p) * 8):
            raise AppBarError("Selected Qt screen's native monitor handle is unavailable")
        info = self._monitor_info(monitor)
        return ScreenIdentity(info.szDevice, monitor, screen.name())

    def _api(self):
        if self._functions is None:
            if sys.platform != "win32":
                raise AppBarError("Windows AppBar is unavailable on this platform")
            user, kernel = (
                c.WinDLL("user32", use_last_error=True),
                c.WinDLL("kernel32", use_last_error=True),
            )
            definitions = {
                "thread": (kernel.GetCurrentThreadId, [], c.c_uint32),
                "owner": (
                    user.GetWindowThreadProcessId,
                    [c.c_void_p, c.POINTER(c.c_uint32)],
                    c.c_uint32,
                ),
                "get_prop": (user.GetPropW, [c.c_void_p, c.c_wchar_p], c.c_void_p),
                "set_prop": (user.SetPropW, [c.c_void_p, c.c_wchar_p, c.c_void_p], c.c_int32),
                "remove_prop": (user.RemovePropW, [c.c_void_p, c.c_wchar_p], c.c_void_p),
                "monitor": (user.MonitorFromWindow, [c.c_void_p, c.c_uint32], c.c_void_p),
                "monitor_info": (
                    user.GetMonitorInfoW,
                    [c.c_void_p, c.POINTER(MonitorInfo)],
                    c.c_int32,
                ),
                "dpi": (user.GetDpiForWindow, [c.c_void_p], c.c_uint32),
                "visible": (user.IsWindowVisible, [c.c_void_p], c.c_int32),
                "foreground": (user.GetForegroundWindow, [], c.c_void_p),
                "message": (user.RegisterWindowMessageW, [c.c_wchar_p], c.c_uint32),
                "position": (
                    user.SetWindowPos,
                    [
                        c.c_void_p,
                        c.c_void_p,
                        c.c_int32,
                        c.c_int32,
                        c.c_int32,
                        c.c_int32,
                        c.c_uint32,
                    ],
                    c.c_int32,
                ),
            }
            functions = {}
            for key, (function, arguments, result) in definitions.items():
                function.argtypes, function.restype = arguments, result
                functions[key] = function
            self.callback_message = int(functions["message"]("DesktopStats.TopBar.Callback"))
            self.taskbar_message = int(functions["message"]("TaskbarCreated"))
            if (
                not 0xC000 <= self.callback_message <= 0xFFFF
                or not 0xC000 <= self.taskbar_message <= 0xFFFF
            ):
                raise AppBarError("AppBar notification messages could not be registered")
            self._functions = functions
            self._native_api_loaded = True
        return self._functions

    def shell_identity(self):
        """Read Shell process metadata only after real native initialization."""
        if self._shell_identity_reader is None:
            if not self._native_api_loaded:
                return None  # Injected/offscreen APIs must never load real DLLs.
            from shell_identity import ShellIdentityReader

            self._shell_identity_reader = ShellIdentityReader()
        return self._shell_identity_reader.read()

    def _check_current_window(self, hwnd):
        api = self._api()
        pid = c.c_uint32()
        thread = int(api["owner"](hwnd, c.byref(pid)))
        if pid.value != os.getpid() or not thread or thread != int(api["thread"]()):
            raise AppBarError("Top bar HWND is not on this process's GUI thread")

    def prepare(self, window, screen):
        # Qt handles the initial logical screen placement. Native coordinates
        # below are obtained from that very HWND and checked against its target.
        identity = self.screen_identity(screen)
        window.setScreen(screen)
        center = screen.geometry().center()
        window.setPosition(center.x() - window.width() // 2, center.y() - window.height() // 2)
        hwnd = int(window.winId())
        self._check_current_window(hwnd)
        api = self._api()
        if api["get_prop"](hwnd, WINDOW_GENERATION_PROPERTY):
            raise AppBarError("Own top bar HWND already has a generation cookie")
        nonce = secrets.randbits(c.sizeof(c.c_void_p) * 8 - 1) or 1
        if not api["set_prop"](hwnd, WINDOW_GENERATION_PROPERTY, c.c_void_p(nonce)):
            raise AppBarError("Cannot retain own top bar window generation")
        token = None
        try:
            token = self.backend.retain_window(hwnd, nonce)
            info = self._snapshot(token, identity.native_id, identity.monitor_handle)
            return Binding(
                window, token, identity.native_id, *info, identity.monitor_handle, screen
            )
        except Exception as error:
            try:
                if token is not None:
                    self.backend.validate(token)
                self._check_current_window(hwnd)
                if int(api["get_prop"](hwnd, WINDOW_GENERATION_PROPERTY) or 0) != nonce:
                    raise AppBarError("Own window generation changed during preparation")
                if int(api["remove_prop"](hwnd, WINDOW_GENERATION_PROPERTY) or 0) != nonce:
                    raise AppBarError("Own window preparation cleanup was not confirmed")
                if token is not None:
                    self.backend.release_window(token)
            except Exception as cleanup_error:
                # A failed retain can leave a valid cookie without a sealed token.
                # Preserve this actual own QWindow rather than destroy an unproved
                # generation; retry will fail closed until the process exits.
                retained = token or SimpleNamespace(hwnd=hwnd, generation=nonce)
                binding = Binding(
                    window,
                    retained,
                    identity.native_id,
                    None,
                    None,
                    96,
                    identity.monitor_handle,
                    screen,
                )
                raise WindowPreparationError(
                    f"{error}; cleanup: {cleanup_error}", binding
                ) from error
            raise

    def _snapshot(self, token, screen_name, selected_monitor):
        self.backend.validate(token)
        api = self._api()
        monitor = int(api["monitor"](token.hwnd, 0) or 0)  # No nearest-monitor fallback.
        if not monitor or monitor != selected_monitor:
            raise AppBarError("Owned window HMONITOR does not match the selected Qt screen")
        info = self._monitor_info(monitor)
        if info.szDevice.casefold() != screen_name.casefold():
            raise AppBarError("Owned window monitor does not match the selected display")
        dpi = int(api["dpi"](token.hwnd))
        if not 48 <= dpi <= 768:
            raise AppBarError("Owned window's per-monitor DPI is unavailable")

        def rect(value):
            return PixelRect(value.left, value.top, value.right, value.bottom)

        return rect(info.rcMonitor), rect(info.rcWork), dpi

    def snapshot(self, binding):
        identity = self.screen_identity(binding.screen)
        if identity.native_id.casefold() != binding.screen_name.casefold():
            raise AppBarError("Selected Qt screen's native device identity changed")
        binding.monitor, binding.work, binding.dpi = self._snapshot(
            binding.token, binding.screen_name, identity.monitor_handle
        )
        binding.monitor_handle = identity.monitor_handle
        return binding.monitor, binding.work, binding.dpi

    def session(self, binding):
        return AppBarSession(self.backend, binding.token, self.callback_message)

    def proposed_band(self, binding, height):
        approved = self.backend.send(binding.token, ABM_QUERYPOS, rect=binding.monitor)
        pixels = math.ceil(height * binding.dpi / 96)
        if approved.height < pixels:
            raise AppBarError("Selected display cannot fit the requested top bar")
        return PixelRect(approved.left, approved.top, approved.right, approved.top + pixels)

    def show(self, binding, *, activate=False):
        self.backend.validate(binding.token)
        api = self._api()
        foreground = int(api["foreground"]() or 0)
        binding.window.show()
        self.backend.validate(binding.token)
        if not api["visible"](binding.hwnd):
            raise AppBarError("Owned top bar window did not become visible")
        if (
            not activate
            and foreground != binding.hwnd
            and int(api["foreground"]() or 0) == binding.hwnd
        ):
            self.hide(binding)
            raise AppBarError("Non-activating top bar unexpectedly took focus")
        if activate:
            binding.window.requestActivate()  # Only from a user's click/keyboard action.

    def hide(self, binding):
        self.backend.hide(binding.token)
        binding.window.hide()

    def release(self, binding):
        self.backend.validate(binding.token)
        api = self._api()
        removed = int(api["remove_prop"](binding.hwnd, WINDOW_GENERATION_PROPERTY) or 0)
        if removed != binding.token.generation:
            raise AppBarError("Own window generation removal could not be confirmed")
        self.backend.release_window(binding.token)

    def place_panel(self, binding, anchor, work, dpi):
        self.backend.validate(binding.token)
        scale = dpi / 96
        width = min(math.ceil(binding.window.width() * scale), max(1, work.width - 16))
        height = min(math.ceil(binding.window.height() * scale), max(1, work.height - 16))
        left = min(
            max(anchor.left + (anchor.width - width) // 2, work.left + 8), work.right - width - 8
        )
        top = min(max(anchor.bottom + math.ceil(6 * scale), work.top + 8), work.bottom - height - 8)
        if not self._api()["position"](
            binding.hwnd, c.c_void_p(-1), left, top, width, height, 0x0010
        ):
            raise AppBarError("Owned detail panel positioning failed")

    def coating_allowed(self):
        # Same policy and alpha surface as existing widgets; no new glass backend.
        from native_platform import transparency_enabled

        return transparency_enabled()


class MetricRows(QAbstractListModel):
    """Stable metric delegates: live readings must not restart hover gestures."""

    lengthChanged = Signal()
    READING_ROLE = int(Qt.ItemDataRole.UserRole) + 1

    def __init__(self, parent):
        super().__init__(parent)
        self._values = []

    def roleNames(self):
        return {self.READING_ROLE: b"modelData"}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._values)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == self.READING_ROLE and 0 <= index.row() < len(self._values):
            return self._values[index.row()]
        return None

    length = Property(int, lambda self: len(self._values), notify=lengthChanged)

    def update(self, values):
        if [row["id"] for row in values] != [row["id"] for row in self._values]:
            self.beginResetModel()
            self._values = list(values)
            self.endResetModel()
            self.lengthChanged.emit()
            return
        changed = []
        for index, value in enumerate(values):
            if value != self._values[index]:
                self._values[index] = value
                changed.append(index)
        # One notification per contiguous range retains every changed reading
        # without re-creating delegates or dispatching sixty-four Qt signals.
        while changed:
            first = last = changed.pop(0)
            while changed and changed[0] == last + 1:
                last = changed.pop(0)
            self.dataChanged.emit(self.index(first, 0), self.index(last, 0), [self.READING_ROLE])

    # Retain ordinary sequence access for the manager and isolated QA.
    def __getitem__(self, index):
        return self._values[index]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


def _screen_refresh_rate(screen):
    try:
        value = float(screen.refreshRate()) if screen is not None else 60.0
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return 60.0
    return value if math.isfinite(value) and 0 < value <= 1000 else 60.0


class BarViewState(QObject):
    changed = Signal()
    motionChanged = Signal()
    detailChanged = Signal()
    materialChanged = Signal()
    operationChanged = Signal()

    def __init__(self, manager, host_id, screen=None):
        super().__init__(manager)
        self.manager, self._host_id = manager, host_id
        self._refresh_rate = _screen_refresh_rate(screen)
        self._rows, self._config, self._menu, self._overflow = [], {}, {}, None
        self._codex_x = {}
        self._row_model = MetricRows(self)
        self._overflow_model = MetricRows(self)
        self._colors = {}
        self._spacing = 12.0
        self._detail, self._coating, self._overflow_count, self._panel_maximum = {}, False, 0, 480.0
        self._policy_allowed, self._material_reports = None, {}
        self._native_material, self._detail_coating = False, False
        self._operation_message = ""
        self._operation_timer = QTimer(self)
        self._operation_timer.setSingleShot(True)
        self._operation_timer.setInterval(3200)
        self._operation_timer.timeout.connect(self._clear_operation)

    hostId = Property(str, lambda self: self._host_id, constant=True)
    refreshRate = Property(float, lambda self: self._refresh_rate, notify=changed)
    motionEnabled = Property(
        bool, lambda self: (getattr(getattr(self.manager, 'controller', None), 'motionEnabled', False) is True
                            and not getattr(self.manager, "_game_active", False)),
        notify=motionChanged,
    )
    rows = Property(QObject, lambda self: self._row_model, constant=True)
    overflowRows = Property(QObject, lambda self: self._overflow_model, constant=True)
    config = Property("QVariantMap", lambda self: self._config, notify=changed)
    insights = Property(QObject, lambda self: getattr(getattr(self.manager, "controller", None), "insights", None), constant=True)
    menuRect = Property("QVariantMap", lambda self: self._menu, notify=changed)
    overflowRect = Property("QVariant", lambda self: self._overflow, notify=changed)
    overflowCount = Property(int, lambda self: self._overflow_count, notify=changed)
    spacing = Property(
        float,
        lambda self: self._spacing,
        notify=changed,
    )
    coatingTranslucent = Property(bool, lambda self: self._coating, notify=changed)
    detailCoatingTranslucent = Property(
        bool, lambda self: self._detail_coating if self._native_material else self._coating,
        notify=materialChanged
    )
    ink = Property(str, lambda self: self._colors.get("ink", "#202833"), notify=changed)
    muted = Property(str, lambda self: self._colors.get("muted", "#566272"), notify=changed)
    fontFamily = Property(
        str, lambda self: ui_font(self._config.get("language", "en")), notify=changed
    )
    detail = Property("QVariantMap", lambda self: self._detail, notify=detailChanged)
    pinned = Property(bool, lambda self: self._detail.get("mode") == "pinned", notify=detailChanged)
    panelMaximumHeight = Property(float, lambda self: self._panel_maximum, notify=changed)
    materialReports = Property("QVariantMap", lambda self: self._material_reports, notify=materialChanged)
    operationMessage = Property(str, lambda self: self._operation_message, notify=operationChanged)

    def _clear_operation(self):
        self._operation_timer.stop()
        if self._operation_message:
            self._operation_message = ""
            self.operationChanged.emit()

    @Slot(int, float, bool)
    def codexAction(self, index, x, pin):
        if not -1<=index<=1 or not math.isfinite(x):
            return
        item=CODEX_ROWS[index+1]
        self._codex_x[item]=x
        if pin:
            self.manager.click(self._host_id,item)
        else:
            self.manager.hover(self._host_id,item)

    @Slot(str)
    def hoverMetric(self, item):
        self.manager.hover(self._host_id, item)

    @Slot()
    def leaveBar(self):
        self.manager.leave()

    @Slot()
    def enterPanel(self):
        self.manager.enter_panel()

    @Slot()
    def leavePanel(self):
        self.manager.leave()

    @Slot(str)
    def clickMetric(self, item):
        self.manager.click(self._host_id, item)

    @Slot(str, str, str, result=bool)
    def moveMetric(self, item, before, placement):
        self._clear_operation()
        if self._host_id in getattr(self.manager, "_config", {}).get("top_bar", {}).get("screen_layouts", {}):
            moved = self.manager.move_metric(item, before, placement, screen=self._host_id)
        else:
            moved = self.manager.move_metric(item, before, placement)
        return self._finish_operation(moved)

    @Slot(str, int, result=bool)
    def resizeMetric(self, item, width):
        self._clear_operation()
        if not any(row["id"] == item for row in self._rows):
            return False
        screen = self._host_id if self._host_id in self.manager._config["top_bar"].get("screen_layouts", {}) else None
        return self._finish_operation(self.manager.resize_metric(item, width, screen))

    def _finish_operation(self, moved):
        if not moved:
            message = getattr(self.manager.controller, "status", "")
            self._operation_message = message if isinstance(message, str) and message else self.tr("未能保存，请重试")
            self.operationChanged.emit()
            self._operation_timer.start()
        return moved

    @Slot()
    def closePanel(self):
        self.manager.close_panel()

    @Slot()
    def openSettings(self):
        self.manager.open_settings()

    @Slot()
    def openHistory(self):
        self.manager.open_history(self._host_id)

    @Slot()
    def menu(self):
        self.manager.menu(self._host_id)

    @Slot()
    def pause(self):
        self.manager.pause()

    @Slot(str, result=str)
    def tr(self, text):
        from localization import translate

        return translate(text, self._config.get("language", "en"))


@dataclass
class Host:
    screen: object
    state: BarViewState
    window: object
    binding: object = None
    session: object = None
    rect: PixelRect | None = None
    overflow_ids: tuple = ()
    closing: bool = False
    applied_monitor: PixelRect | None = None
    applied_dpi: int | None = None
    applied_height: int | None = None
    shell_epoch: int = 0
    fullscreen_observed: bool | None = None
    fullscreen_notice_serial: int = -1
    geometry_key: object = None
    geometry: object = None
    material_bridge: object = None
    foreground_hidden: bool = False
    fans: object = None


class NativeBarEvents(QAbstractNativeEventFilter):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) != b"windows_generic_MSG" or self.manager.closed:
            return False, 0
        address = int(message) if message is not None else 0
        if address:
            native = w.MSG.from_address(address)
            self.manager.native_message(
                int(native.hWnd or 0), int(native.message), int(native.wParam), int(native.lParam)
            )
        return False, 0  # Qt still handles its own DPI/geometry/activation messages.


class TopBarManager(QObject):
    """One reserved host per selected screen, one optional shared details window."""

    # Explorer can announce TaskbarCreated before it accepts ABM_NEW again.
    # The last lost host cannot receive another native notification.
    _RECOVERY_DELAYS_MS = (750, 2000, 5000, 15000, 30000, 60000)

    def __init__(self, runtime, *, adapter=None, window_factory=None,
                 fullscreen_guard_factory=None):
        super().__init__(runtime if isinstance(runtime, QObject) else None)
        self.runtime, self.app, self.controller = runtime, runtime.app, runtime.controller
        self.adapter = adapter if adapter is not None else WindowsTopBarAdapter()
        self._injected = adapter is not None
        self._fan_pool = None
        self._window_factory = window_factory
        self.hosts, self.retired, self._components = {}, [], {}
        self.closed = self.paused = self._applying = self._closing = False
        self._config, self._rows, self._widths, self._errors = {}, [], {}, []
        self._coating, self._style = False, {}
        self._preview_style = None
        self._pending_appearance = None
        self._reported_status = ("disabled", "", ())
        self._content_widths = OrderedDict()
        self._font_metrics, self._text_widths, self._short_labels = (
            OrderedDict(), OrderedDict(), OrderedDict()
        )
        self._panel = self._pending_hover = None
        self._detail_component = self._detail_wait = None
        self._detail_serial, self._detail_attempt = 0, {}
        self._detail_request_host = None
        self._notifications, self._shell_pending, self._shell_epoch = {}, False, 0
        self._shell_identity, self._shell_identity_observed = None, False
        self._shell_notice_serial = 0
        self._dispatching_fullscreen = False
        self._game_active = False
        self._fullscreen_guard_factory = fullscreen_guard_factory
        self._fullscreen_guard = None
        self._fullscreen_guard_error = None
        self._foreground_hidden_screens = frozenset()
        self._foreground_timer = QTimer(self)
        self._foreground_timer.setSingleShot(True)
        self._foreground_timer.setInterval(0)
        self._foreground_timer.timeout.connect(self._foreground_visibility_changed)
        self._filter, self._filter_installed, self._menu = NativeBarEvents(self), False, None
        self._menu_host_id = None
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(50)
        self._refresh_timer.timeout.connect(self._refresh)
        self._target_ids = set()
        self._recovery_attempt = 0
        self._recovery_timer = QTimer(self)
        self._recovery_timer.setSingleShot(True)
        self._recovery_timer.timeout.connect(self._recover_top_bar)
        self._rows_timer = QTimer(self)
        self._rows_timer.setSingleShot(True)
        self._rows_timer.setInterval(100)
        self._rows_timer.timeout.connect(self._rows_tick)
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self._open_hover)
        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.setInterval(250)
        self._close_timer.timeout.connect(self.close_panel)
        self._panel_geometry_timer = QTimer(self)
        self._panel_geometry_timer.setSingleShot(True)
        self._panel_geometry_timer.setInterval(0)
        self._panel_geometry_timer.timeout.connect(self._position_panel_safely)
        self._detail_compile_timer = QTimer(self)
        self._detail_compile_timer.setSingleShot(True)
        self._detail_compile_timer.timeout.connect(self._precompile_details)
        self.controller.dataChanged.connect(self.queue_rows)
        self._health_key = None
        health_signal = getattr(self.controller, "healthChanged", None)
        if health_signal is not None:
            health_signal.connect(self._health_changed)
        motion_signal = getattr(self.controller, 'motionChanged', None)
        if motion_signal is not None:
            motion_signal.connect(self._motion_changed)

    @Slot()
    def _motion_changed(self):
        for identifier, host in tuple(self.hosts.items()):
            if self.closed:
                return
            if self.hosts.get(identifier) is host:
                host.state.motionChanged.emit()

    def detail_diagnostics(self):
        """Read only retained Python/Qt state; never create/query a native HWND."""
        errors = []

        def error(scope, code):
            if len(errors) < 8:
                errors.append(dict(scope=scope, code=code))

        def flag(obj, name, scope, default=None):
            try:
                value = getattr(obj, name, default)
                if value is None or type(value) is bool:
                    return value
                error(scope, "invalid_flag")
            except Exception:
                error(scope, "state_unavailable")
            return None

        def qt_flag(window, name, scope):
            if window is None:
                return None
            try:
                getter = getattr(window, name, None)
                if not callable(getter):
                    error(scope, "getter_unavailable")
                    return None
                value = getter()
                if name == "windowState":
                    return bool(value & Qt.WindowMinimized)
                if type(value) is bool:
                    return value
                error(scope, "invalid_flag")
            except RuntimeError:
                error(scope, "qt_object_unavailable")
            except Exception:
                error(scope, "getter_failed")
            return None

        hosts = self.hosts
        session_flags, pending_flags = [], []
        for index, host in enumerate(hosts.values()):
            if index == 16:
                break
            session_flags.append(flag(getattr(host, "session", None), "_fullscreen", "fullscreen", False))
        for index, flags in enumerate(self._notifications.values()):
            if index == 16:
                break
            if isinstance(flags, dict) and "fullscreen" in flags:
                value = flags["fullscreen"]
                pending_flags.append(value if type(value) is bool else None)
                if type(value) is not bool:
                    error("fullscreen", "invalid_flag")
        dispatching = flag(self, "_dispatching_fullscreen", "fullscreen", False)
        truncated = len(hosts) > 16 or len(self._notifications) > 16
        fullscreen = (True if dispatching is True or True in session_flags or True in pending_flags
                      else None if truncated or dispatching is None or None in session_flags or None in pending_flags
                      else False)
        hover = dict(pending=self._pending_hover is not None, host_current=None, item_current=None,
                     timer_active=qt_flag(self._hover_timer, "isActive", "hover_timer"))
        target = self._pending_hover
        if isinstance(target, tuple) and len(target) == 2:
            hover["host_current"] = target[0] in hosts
            hover["item_current"] = target[1] == OVERFLOW or target[1] in CODEX_ROWS or any(row.get("id") == target[1] for row in self._rows[:64])

        record = self._panel
        panel = dict(record_present=record is not None, current_host=None, host_closing=None,
                     binding_present=None, pinned=None, detail_data_present=None,
                     host_qt_visible=None, host_qt_exposed=None, host_qt_minimized=None,
                     client_present=None, client_qt_visible=None, client_qt_exposed=None,
                     client_qt_minimized=None, positive_size=None)
        if isinstance(record, dict):
            host, window = record.get("host"), record.get("window")
            state = getattr(host, "state", None)
            panel.update(current_host=hosts.get(getattr(state, "_host_id", None)) is host and host is not None,
                         host_closing=flag(host, "closing", "panel", False),
                         binding_present=record.get("binding") is not None,
                         pinned=record.get("pinned") if type(record.get("pinned")) is bool else None,
                         detail_data_present=bool(getattr(state, "_detail", None)))
            for field, getter in (("visible", "isVisible"), ("exposed", "isExposed"), ("minimized", "windowState")):
                panel["host_qt_" + field] = qt_flag(window, getter, "panel_host")
            try:
                client = getattr(window, "quick_client", None)
                panel["client_present"] = client is not None
            except Exception:
                client = None
                error("panel_client", "state_unavailable")
            for field, getter in (("visible", "isVisible"), ("exposed", "isExposed"), ("minimized", "windowState")):
                panel["client_qt_" + field] = qt_flag(client, getter, "panel_client")
            try:
                width, height = window.width(), window.height()
                panel["positive_size"] = (type(width) in (int, float) and type(height) in (int, float)
                                          and math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0)
            except RuntimeError:
                error("panel_host", "qt_object_unavailable")
            except Exception:
                error("panel_host", "getter_failed")
        elif record is not None:
            error("panel", "invalid_record")

        attempt = getattr(self, "_detail_attempt", {})
        attempt = attempt if isinstance(attempt, dict) else {}
        allowed = {
            "kind": {"none", "hover", "click", "focus"},
            "phase": {"idle", "request", "hover_wait", "hover_fire", "data", "cleanup", "create_window",
                      "create_material", "prepare_native", "bind_material", "position", "prepare_before_show",
                      "show", "show_returned", "deferred_position", "close"},
            "outcome": {"none", "pending", "accepted", "no_op", "blocked", "failed", "closed", "returned"},
            "reason": {"none", "closed", "paused", "host_missing", "host_closing", "host_replaced", "binding_missing",
                       "fullscreen_pending", "fullscreen_session", "fullscreen_dispatching", "pinned_hover",
                       "unknown_row", "already_open", "hover_cancelled", "row_missing", "cleanup_pending",
                       "reentrant_replacement", "operation_failed", "explicit_toggle", "hover_leave", "fullscreen",
                       "host_drop", "row_removed", "pause", "shutdown"},
        }
        sequence = attempt.get("seq", 0)
        last = dict(seq=min(sequence, 2147483647) if type(sequence) is int and sequence >= 0 else None)
        for field, values in allowed.items():
            value = attempt.get(field, "idle" if field == "phase" else "none")
            last[field] = value if type(value) is str and value in values else "unknown"
        return dict(available=True, closed=flag(self, "closed", "manager"), paused=flag(self, "paused", "manager"),
                    fullscreen=dict(effective=fullscreen, dispatching=dispatching,
                                    session_active_count=session_flags.count(True),
                                    pending_enter_count=pending_flags.count(True), pending_exit_count=pending_flags.count(False),
                                    truncated=truncated, policy="window_order_only", blocks_user_details=False),
                    hover=hover, panel=panel,
                    close_timer_active=qt_flag(self._close_timer, "isActive", "close_timer"),
                    geometry_timer_active=qt_flag(self._panel_geometry_timer, "isActive", "geometry_timer"),
                    retired_count=min(len(self.retired), 2147483647), last_attempt=last, errors=errors)

    def _status(self, state, reason="", missing=()):
        self._reported_status = (state, reason, tuple(missing))
        hosts = []
        for screen_id, host in list(self.hosts.items())[:16]:
            visible = getattr(host.window, "isVisible", None)
            status = getattr(host.material_bridge, "status", None)
            life = status() if callable(status) else {}
            hosts.append(dict(
                screen_id=screen_id,
                visible=bool(visible() if callable(visible) else getattr(host.window, "visible", False)),
                fullscreen_hidden=bool(host.foreground_hidden),
                width=host.window.width(), height=host.window.height(),
                visible_metric_count=len(host.state._rows), overflow_count=len(host.overflow_ids),
                material=dict(host.state._material_reports.get("bar", {})),
                material_lifecycle={key: life[key] for key in (
                    "state", "started", "surface_alive", "render_ready", "render_gate",
                    "first_frame_observed", "exposed", "attempt", "applies_total", "timer_active", "backend"
                ) if key in life},
            ))
        report = dict(
            state=state,
            enabled=bool(self._config.get("top_bar", {}).get("enabled")),
            active_screens=list(self.hosts),
            missing_screens=list(missing),
            reason=reason,
            detail=reason,
            errors=list(self._errors),
            paused=self.paused,
            native_blur_verified=False,
            hosts=hosts,
            game_mode_active=self._game_active,
            fullscreen_avoidance=dict(
                active=self._fullscreen_guard is not None,
                hidden_screens=sorted(self._foreground_hidden_screens),
                error=self._fullscreen_guard_error or getattr(self._fullscreen_guard, "failure", None),
            ),
        )
        self.controller.set_top_bar_status(report)
        if not self._applying:
            self._update_recovery()

    def _needs_recovery(self):
        state = self._reported_status[0]
        if (self.closed or self.paused or self._closing
                or not self._config.get("top_bar", {}).get("enabled")):
            return False
        # A disconnected monitor, intentional fullscreen hiding or a broken
        # details popup must never trigger rebuilding a functioning bar.
        return ((state == "failed" and not self.hosts)
                or (state in ("failed", "partial") and bool(self._target_ids.difference(self.hosts))))

    def _update_recovery(self, *, restart=False):
        if not self._needs_recovery():
            self._recovery_timer.stop()
            self._recovery_attempt = 0
            return
        if getattr(getattr(self.runtime, "memory_guard", None), "active", False):
            self._recovery_timer.stop()
            return
        if self._recovery_timer.isActive():
            return
        if restart:
            self._recovery_attempt = 0
        if self._recovery_attempt < len(self._RECOVERY_DELAYS_MS):
            self._recovery_timer.start(self._RECOVERY_DELAYS_MS[self._recovery_attempt])

    def retry_missing_hosts(self):
        """An unlock or the end of memory protection permits a fresh attempt."""
        if not self._applying:
            self._update_recovery(restart=True)

    def _recover_top_bar(self):
        if self._applying or not self._needs_recovery():
            return
        if getattr(getattr(self.runtime, "memory_guard", None), "active", False):
            return
        if self._recovery_attempt >= len(self._RECOVERY_DELAYS_MS):
            return
        self._recovery_attempt += 1
        if not self.hosts:
            self._shell_identity_observed = False
        # Reconcile the latest committed layout. apply() reuses healthy hosts
        # and finishes any outstanding release before claiming another band.
        self.apply(self._config, recover_missing=True)

    def _available(self):
        return self._injected or (
            not self.runtime.headless
            and sys.platform == "win32"
            and self.app.platformName() == "windows"
        )

    def _targets(self, bar):
        screens = self.app.screens()
        mode = bar.get("monitor_mode", "primary")
        if mode == "primary":
            primary = self.app.primaryScreen()
            screens = [primary] if primary is not None else []
        names = set(bar.get("screens", []))
        if mode == "selected" and not names:
            return [], []
        identified, errors, duplicates = {}, [], set()
        for screen in screens:
            try:
                identifier = self.adapter.screen_identity(screen).native_id
                if identifier in identified:
                    duplicates.add(identifier)
                identified[identifier] = screen
            except Exception as error:
                errors.append(screen.name() + ": " + str(error))
        for identifier in duplicates:
            identified.pop(identifier)
            self._errors.append(identifier + ": ambiguous native screen identity")
        missing = sorted(names - set(identified)) if mode == "selected" else []
        if mode != "selected" or missing:
            self._errors.extend(errors)
        return [
            (identifier, screen)
            for identifier, screen in identified.items()
            if mode != "selected" or identifier in names
        ], missing

    def apply(self, config, *, recover_missing=False):
        if self.closed or self._applying:
            return
        self._applying = True
        try:
            previous = self._config.get("top_bar")
            self._config = copy.deepcopy(config)
            bar = self._config.get("top_bar", {})
            self._sync_game_mode()
            if previous != bar:
                self.paused = False
                self._widths.clear()
                self._recovery_timer.stop()
                self._recovery_attempt = 0
            self._errors = []
            if not bar.get("enabled") or self.paused:
                self._close_hosts()
                self._retry_retired()
                self._status(
                    "failed" if self.retired else "paused" if self.paused else "disabled",
                    "顶部状态栏清理未完成。" if self.retired else "",
                )
                return
            self._retry_retired()
            if self.retired:
                self._status("failed", "顶部状态栏清理未完成。")
                return
            if not self._available():
                self._status("unavailable", "顶部状态栏仅可在 Windows 桌面模式使用。")
                return
            targets, missing = self._targets(bar)
            self._target_ids = {identifier for identifier, screen in targets}
            if targets or (recover_missing and self.hosts):
                self._ensure_fullscreen_guard()
            else:
                self._stop_fullscreen_guard()
            self._coating = self.adapter.coating_allowed()
            self._style = copy.deepcopy(self._preview_style) if self._preview_style is not None else top_bar_style(config)
            # A retry is not a display-change notification. Explorer may also
            # temporarily fail to identify or query an otherwise working band.
            if not recover_missing:
                for name in list(self.hosts):
                    if name not in self._target_ids:
                        self._drop(name)
            if self.retired:
                self._status(
                    "partial" if self.hosts else "failed", "顶部状态栏清理未完成。", missing
                )
                return
            if not recover_missing or not self.hosts:
                self.update_rows()
            for name, screen in targets:
                if self.closed or self.paused:
                    return
                if self.retired:
                    self._status(
                        "partial" if self.hosts else "failed", "顶部状态栏清理未完成。", missing
                    )
                    return
                host = self.hosts.get(name)
                if recover_missing and host is not None:
                    continue
                try:
                    if host is not None and host.screen is not screen:
                        self._drop(name)
                        host = None
                        if self.retired:
                            raise AppBarError("Prior display generation cleanup is incomplete")
                    if host is None:
                        host = self._new_host(screen, name)
                        self.hosts[name] = host
                    self._sync_host(host)
                    if self.closed or self.paused:
                        return
                except Exception as error:
                    if self.closed or self.paused:
                        self._status(
                            "failed" if self.retired else "disabled" if self.closed else "paused",
                            "顶部状态栏清理未完成。" if self.retired else "",
                        )
                        return
                    self._errors.append(name + ": " + str(error))
                    if name in self.hosts:
                        self._drop(name)
                    elif host is not None:
                        self._dispose(host)
            if self.hosts and not self._filter_installed and not self._injected:
                self.app.installNativeEventFilter(self._filter)
                self._filter_installed = True
            if not self.hosts:
                self._stop_fullscreen_guard()
            state = "ready" if self.hosts else "missing_screen"
            if self._errors:
                state = "partial" if self.hosts else "failed"
            elif missing and self.hosts:
                state = "partial"
            self._status(
                state,
                "无法为部分显示器预留顶部空间。"
                if self._errors
                else "所选显示器未连接。"
                if missing
                else "",
                missing,
            )
        except Exception as error:
            self._errors.append(str(error))
            if not recover_missing or not self.hosts:
                self._close_hosts()
            self._status("partial" if self.hosts else "failed", "无法创建顶部状态栏。")
        finally:
            self._applying = False
            self._update_recovery()
            pending = self._pending_appearance
            if pending is not None and not self.closed and not self.paused:
                self._pending_appearance = None
                self.preview_appearance(pending[0], active=pending[1])
            if (self.hosts and self._rows and not self.closed and not self.paused
                    and self._window_factory is None and self._detail_component is None
                    and 'TopBarDetails.qml' not in self._components):
                self._detail_compile_timer.start(0)

    def _new_host(self, screen, native_id):
        if self.closed or self.paused:
            raise AppBarError("Top bar stopped before preparing its own window")
        state = BarViewState(self, native_id, screen)
        state._config = screen_style(self._style, self._config.get("top_bar", {}).get("screen_layouts", {}).get(state._host_id))
        state._coating = self._coating
        window = self._make_window("bar", state, screen, False)
        # A host created after a pending Shell broadcast is already registered
        # with that new Shell. It must not be registered a second time later.
        host = Host(screen, state, window, shell_epoch=self._shell_epoch + int(self._shell_pending))
        try:
            if self.closed or self.paused:
                raise AppBarError("Top bar stopped while creating its own window")
            host.material_bridge = self._material_bridge(window, state)
            if self.closed or self.paused:
                raise AppBarError("Top bar stopped while creating its material")
            host.binding = self.adapter.prepare(window, screen)
            self._bind_material(host.material_bridge, host.binding)
            if self.closed or self.paused:
                raise AppBarError("Top bar stopped while retaining its own window")
            if host.binding.screen_name.casefold() != native_id.casefold():
                raise AppBarError("Selected native display changed while preparing the top bar")
            host.session = self.adapter.session(host.binding)
            if self._native_windows() and not self._window_factory:
                from fan_compositor import FanPresenter, GraphicsPool
                if self._fan_pool is None:
                    self._fan_pool = GraphicsPool()
                host.fans = FanPresenter(window, self._fan_pool, host.binding, self.adapter.backend.validate)
                window.setProperty("fanPresenter", host.fans)
            return host
        except Exception as error:
            if isinstance(error, WindowPreparationError):
                host.binding = error.binding
                self._bind_material(host.material_bridge, host.binding)
            self._dispose(host)
            raise

    def _precompile_details(self):
        """Compile only, after bars are ready. Never create a window or HWND."""
        self._detail_compile_timer.stop()
        if (self.closed or self.paused or not self.hosts or self._window_factory is not None
                or self._detail_component is not None or 'TopBarDetails.qml' in self._components):
            return
        component = QQmlComponent(self.runtime.engine)
        self._detail_component = component
        component.statusChanged.connect(self._detail_component_changed)
        component.loadUrl(QUrl.fromLocalFile(str(ASSETS / 'native/TopBarDetails.qml')),
                          QQmlComponent.Asynchronous)

    def _detail_component_changed(self, status):
        component = self._detail_component
        if component is None or status not in (QQmlComponent.Ready, QQmlComponent.Error):
            return
        component.statusChanged.disconnect(self._detail_component_changed)
        self._detail_component = None
        if self.closed:
            component.deleteLater()
            return
        cached = self._components.setdefault('TopBarDetails.qml', component)
        if cached is not component:
            component.deleteLater()
        waiting = self._detail_wait
        if waiting is not None:
            QTimer.singleShot(0, lambda: self._resume_compiled_detail(waiting))

    def _resume_compiled_detail(self, request):
        if self._detail_wait is not request:
            return
        self._detail_wait = None
        if (request['sequence'] == self._detail_serial
                and self._details_allowed(request['host'])):
            self._show_panel(request['host'], request['item'], request['pinned'])

    def _await_detail_component(self, host, item, pinned, sequence):
        if self._window_factory is not None or 'TopBarDetails.qml' in self._components:
            return False
        self._precompile_details()
        if self._detail_component is not None and self._detail_component.isLoading():
            self._detail_wait = dict(host=host, item=item, pinned=pinned, sequence=sequence)
            self._trace_detail(sequence, 'component_loading')
            return True
        return False

    def _make_window(self, kind, state, screen, pinned):
        if self._window_factory:
            return self._window_factory(kind, state, screen, pinned)
        name = "TopBar.qml" if kind == "bar" else "TopBarDetails.qml"
        if name not in self._components:
            component = self._detail_component if kind == 'details' else None
            if component is None:
                component = QQmlComponent(
                    self.runtime.engine, QUrl.fromLocalFile(str(ASSETS / "native" / name))
                )
            if component.isLoading():
                raise AppBarError('Detail component is still compiling')
            if component.isError():
                raise AppBarError("; ".join(error.toString() for error in component.errors()))
            self._components[name] = component
        component = self._components[name]
        if component.isError():
            raise AppBarError('; '.join(error.toString() for error in component.errors()))
        window = self._components[name].createWithInitialProperties({"barState": state})
        if window is None:
            raise AppBarError("Could not create own top bar window")
        window.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus, not pinned)
        if kind == "bar":
            window.resize(1, 1)
        elif self._native_windows() and not self._injected:
            from top_bar_backdrop_host import TopBarBackdropHost

            window = TopBarBackdropHost(window, pinned=pinned, close_panel=self.close_panel)
        return window

    def _material_bridge(self, window, state, kind="bar"):
        # Injected/offscreen clients cannot opt into native material by merely
        # furnishing a fake HWND. Attach before prepare() creates our HWND.
        if not self._native_windows():
            return None
        from native_platform import transparency_policy
        from native_widget_material import MenuBarAcrylicBackend, WidgetBlurBackend
        from settings_material_bridge import SettingsMaterialBridge

        quick_client = getattr(window, "quick_client", None)
        raster_details = kind == "details" and quick_client is not None
        backend = (MenuBarAcrylicBackend() if kind == "bar" else WidgetBlurBackend()) if not raster_details else None
        material = BarMaterial(backend,
                               self.adapter.backend.validate)
        if raster_details:
            from top_bar_backdrop_host import DetailAcrylicBackend

            material.backend = DetailAcrylicBackend(window, validate=material.check)
        state._native_material = True
        if kind == "bar":
            state._policy_allowed = state._coating = False
        else:
            state._detail_coating = False
            state._material_reports = {
                key: value for key, value in state._material_reports.items() if key != "details"
            }
            state.materialChanged.emit()

        prepared = None
        recovery_events = {
            "theme_changed", "composition_changed", "power_changed", "display_changed",
            "system_preferences", "preference_changed",
        }

        def current_details():
            panel = self._panel
            return bool(not self.closed and not material.closed and panel is not None
                        and panel["window"] is window and panel["host"].state is state
                        and panel.get("binding") is material.binding
                        and panel.get("material_bridge") is material)

        def detail_surface():
            if not current_details():
                raise AppBarError("Detail material no longer belongs to the current panel")
            material.check(material.binding.hwnd)
            context = material.bridge.status()
            identity = (context.get("surface_serial"), context.get("surface_handle"))
            if (not context.get("surface_alive") or type(identity[0]) is not int or identity[0] <= 0
                    or identity[1] != material.binding.hwnd or identity != material.bound_surface):
                raise AppBarError("Detail material surface has changed since preparation")
            return identity, context

        def compose(handle, policy):
            nonlocal prepared
            style = state._config
            enabled = effective_skin(style) in GLASS_SKINS
            if kind == "details":
                if material.binding is None or handle != material.binding.hwnd:
                    raise AppBarError("Detail request does not match its retained window")
                surface, context = detail_surface()
                reasons = (context.get("last_request") or {}).get("reasons", ())
                key = (material.binding.token, surface, enabled, dict(policy))
                if prepared is not None and prepared[0] == key and not recovery_events.intersection(reasons):
                    # First-frame/show/activation and automatic retries adopt
                    # the hidden setup; they must not switch a visible fallback
                    # into glass. Real policy/style/system changes may retry.
                    return copy.deepcopy(prepared[1])
                # A genuine recovery/policy change ends bootstrap adoption.
                # Its finite retry episode must reach the backend again.
                prepared = None
            report = material.apply(handle, enabled, policy)
            if kind == "details":
                after, _ = detail_surface()  # Native calls can dispatch surface replacement.
                if after != surface:
                    raise AppBarError("Detail panel changed during material preparation")
                report = dict(report, surface_serial=surface[0],
                              preparation="before-show" if not window.isVisible() else "recovery")
                if not window.isVisible():
                    prepared = key, copy.deepcopy(report)
            return report

        def publish(report):
            if self.closed:
                return
            if kind == "details":
                if not current_details():
                    return
                surface, _ = detail_surface()
                if report.get("surface_serial") != surface[0]:
                    return
            state._material_reports = dict(state._material_reports, **{kind: dict(report)})
            translucent = report.get("coating_translucent") is True
            if kind == "details":
                state._detail_coating = translucent
                state.materialChanged.emit()
            else:
                state.materialChanged.emit()
                if state._policy_allowed != translucent:
                    state._policy_allowed = translucent
                    host = self.hosts.get(state._host_id)
                    if host is not None and not host.closing:
                        self._layout(host)
            if self.hosts.get(state._host_id) is not None:
                self._status(*self._reported_status)

        material.bridge = SettingsMaterialBridge(
            window, self, compose_once=compose, policy_reader=transparency_policy,
            backend="system-blur",
            publish=publish, release_surface=material.clear,
            wait_for_first_frame=True,
            frame_source=quick_client if raster_details else None,
        )
        material.bridge.start()
        if kind == "details":
            def prepare_before_show():
                if window.isVisible() or not current_details():
                    raise AppBarError("Detail material requires the current hidden panel")
                binding = material.binding
                report = compose(binding.hwnd, transparency_policy())
                publish(report)  # QML sees the final coating before its first paint.
                return report

            material._prepare_before_show = prepare_before_show
        return material

    def _native_windows(self):
        return (not self._injected and not self.runtime.headless and sys.platform == "win32"
                and self.app.platformName() == "windows")

    @staticmethod
    def _bind_material(material, binding):
        bind = getattr(material, "bind", None)
        if callable(bind):
            bind(binding)

    def _read_shell_identity(self):
        reader = getattr(self.adapter, "shell_identity", None)
        try:
            return reader() if callable(reader) else None
        except Exception:
            return None  # Unknown identity cannot invalidate a fullscreen guard.

    def _ensure_fullscreen_guard(self):
        if self._fullscreen_guard is not None:
            if getattr(self._fullscreen_guard, "closed", False):
                self._stop_fullscreen_guard()
                if self._fullscreen_guard is not None:
                    raise AppBarError("Fullscreen listener cleanup is incomplete")
            else:
                return
        if self._fullscreen_guard_factory is None and not self._native_windows():
            return
        factory = self._fullscreen_guard_factory
        if factory is None:
            from fullscreen_guard import FullscreenGuard

            factory = FullscreenGuard
        guard = factory(self._queue_foreground_visibility)
        self._fullscreen_guard = guard
        guard.start()

    def _queue_foreground_visibility(self):
        # OUTOFCONTEXT WinEvents arrive on this GUI thread. Never manipulate
        # an HWND from the native callback; one queued turn merges event bursts.
        if (not self.closed and not self.paused and self._fullscreen_guard is not None
                and not self._foreground_timer.isActive()):
            self._foreground_timer.start()

    def _invalidate_foreground_visibility(self):
        guard = self._fullscreen_guard
        if guard is not None:
            guard.invalidate()
            self._queue_foreground_visibility()

    def _sync_game_mode(self):
        # Reuse the existing per-monitor foreground listener. Leave the Qt/system
        # motion preference alone so that exiting fullscreen restores it exactly.
        active = bool(self._config.get("top_bar", {}).get("game_mode")
                      and self._foreground_hidden_screens)
        if active != self._game_active:
            self._game_active = active
            self._motion_changed()

    def _read_foreground_visibility(self):
        guard = self._fullscreen_guard
        if guard is None:
            self._foreground_hidden_screens = frozenset()
            self._sync_game_mode()
            return
        monitors = {
            name: host.binding.monitor for name, host in self.hosts.items()
            if not host.closing and host.binding is not None
        }
        try:
            self._foreground_hidden_screens = guard.blocked(monitors)
            self._fullscreen_guard_error = None
        except Exception as error:
            # A failed fact read must never reveal a bar over an unknown game.
            self._fullscreen_guard_error = type(error).__name__
            self._foreground_hidden_screens = frozenset(monitors)
        self._sync_game_mode()

    def _apply_host_visibility(self, host, *, query=True, force=False):
        if self._fullscreen_guard is None:
            if force:
                self.adapter.show(host.binding, activate=False)
            return
        binding = host.binding

        def current():
            return (not self.closed and not self.paused and not host.closing
                    and self.hosts.get(host.state._host_id) is host
                    and host.binding is binding)

        if not current():
            return
        if query:
            self._read_foreground_visibility()
        if not current():
            return
        hidden = host.state._host_id in self._foreground_hidden_screens
        changed = hidden != host.foreground_hidden
        host.foreground_hidden = hidden
        if hidden:
            if changed:
                # An earlier explicit pin must yield as well. Incrementing
                # the detail serial invalidates any in-flight publication.
                if (self._pending_hover and self._pending_hover[0] == host.state._host_id
                        or self._detail_request_host == host.state._host_id
                        or self._panel and self._panel["host"] is host):
                    self.close_panel()
                if self._menu_host_id == host.state._host_id:
                    self._close_menu()
            if changed or force:
                self.adapter.hide(binding)  # Both QWindow and native visibility.
        elif changed or force:
            material = host.material_bridge
            self.adapter.show(binding, activate=False)
            if (changed and current() and not host.foreground_hidden
                    and host.material_bridge is material and material is not None):
                material.request("composition_changed")

    def fan_status(self):
        return [host.fans.status() for host in self.hosts.values()
                if host.fans is not None and not host.closing]

    def check_fan_devices(self):
        for host in tuple(self.hosts.values()):
            if host.fans is not None and not host.closing:
                host.fans.check()

    def refresh_materials(self, reason="composition_changed"):
        """Recover only current owned surfaces through their existing gates."""
        panel = self._panel
        panel_identity = tuple(panel.get(key) for key in ("host", "window", "binding", "material_bridge")) if panel else None
        for host in tuple(self.hosts.values()):
            if self.closed or self.paused or self._closing:
                return
            material, binding = host.material_bridge, host.binding
            if not host.closing and host.fans is not None:
                host.fans.reset()
            if (not host.closing and binding is not None and material is not None
                    and self.hosts.get(host.state._host_id) is host):
                material.request(reason)
        if self.closed or self.paused or self._closing or panel is None or self._panel is not panel:
            return
        host, window, binding, material = panel_identity
        if (not host.closing and self.hosts.get(host.state._host_id) is host
                and binding is not None and material is not None
                and panel.get("host") is host and panel.get("window") is window
                and panel.get("binding") is binding and panel.get("material_bridge") is material):
            material.request(reason)

    def _foreground_visibility_changed(self):
        if self.closed or self.paused or self._fullscreen_guard is None:
            return
        self._read_foreground_visibility()
        for name, host in tuple(self.hosts.items()):
            try:
                self._apply_host_visibility(host, query=False)
            except Exception as error:
                self._errors.append(name + ": " + str(error))
                if self.hosts.get(name) is host:
                    self._drop(name)
        if not self.hosts:
            self._stop_fullscreen_guard()
        state, reason, missing = self._reported_status
        self._status("partial" if self._errors and self.hosts else
                     "failed" if self._errors else state, reason, missing)

    def _stop_fullscreen_guard(self):
        self._foreground_timer.stop()
        guard = self._fullscreen_guard
        if guard is not None:
            try:
                complete = guard.close()
            except Exception as error:
                self._errors.append("fullscreen guard cleanup: " + str(error))
            else:
                if complete is False:
                    self._errors.append("fullscreen guard cleanup is incomplete")
                else:
                    self._fullscreen_guard = None
        self._foreground_hidden_screens = frozenset()
        self._sync_game_mode()

    def _sync_host(self, host, *, shell_recreated=False, invalidate_fullscreen=False,
                   fullscreen=None, shell_epoch=None):
        binding = host.binding

        def current():
            return (not self.closed and not self.paused and not host.closing
                    and self.hosts.get(host.state._host_id) is host
                    and host.binding is binding)

        if not current():
            return
        sync_epoch = ((host.shell_epoch if host.rect is None else self._shell_epoch)
                      if shell_epoch is None else shell_epoch)
        self.adapter.snapshot(binding)
        if not current():
            return
        if not self._shell_identity_observed:
            self._shell_identity = self._read_shell_identity()
            self._shell_identity_observed = True
        if not current():
            return
        bar = self._config["top_bar"]
        height = bar.get("screen_layouts", {}).get(host.state._host_id, bar)["height"]
        if shell_recreated:
            if (invalidate_fullscreen
                    and getattr(host, "fullscreen_notice_serial", -1) < self._shell_notice_serial):
                host.fullscreen_observed = None
            result = (host.session.shell_recreated(sync_epoch, invalidate_fullscreen=True)
                      if invalidate_fullscreen else host.session.shell_recreated(sync_epoch))
            if not current():
                return
            if result.ready and (
                host.applied_monitor != binding.monitor
                or host.applied_dpi != binding.dpi
                or host.applied_height != height
            ):
                result = host.session.relayout(binding.monitor, dpi=binding.dpi, height_dip=height)
        elif host.rect is None:
            result = host.session.register(binding.monitor, dpi=binding.dpi, height_dip=height)
        else:
            proposed = self.adapter.proposed_band(binding, height)
            if not current():
                return
            if (
                proposed == host.rect
                and binding.dpi == host.applied_dpi
                and binding.monitor == host.applied_monitor
                and height == host.applied_height
            ):
                self._layout(host)
                if getattr(self, "_fullscreen_guard", None) is not None:
                    self._apply_host_visibility(host)
                return
            result = host.session.relayout(binding.monitor, dpi=binding.dpi, height_dip=height)
        if not current():
            return
        if not result.ready:
            raise AppBarError("; ".join(result.errors) or "AppBar reservation is not ready")
        host.rect = result.physical_rect
        host.shell_epoch = sync_epoch
        host.applied_monitor, host.applied_dpi, host.applied_height = (
            binding.monitor,
            binding.dpi,
            height,
        )
        self._layout(host)
        if not current():
            return
        # ABM_NEW can synchronously deliver a fresh fullscreen notification.
        # Apply it after the busy reservation and before the first visible frame.
        pending = self._notifications.get(host.state._host_id, {})
        fresh_fullscreen = pending.get("fullscreen", fullscreen)
        if fresh_fullscreen is not None:
            if not host.session.fullscreen(fresh_fullscreen).ok:
                raise AppBarError("Could not update AppBar fullscreen order")
        if not current():
            return
        if getattr(self, "_fullscreen_guard", None) is not None:
            self._apply_host_visibility(host, force=True)
        else:
            self.adapter.show(binding, activate=False)

    @staticmethod
    def _cached(cache, key, create, maximum):
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
        value = create()
        cache[key] = value
        if len(cache) > maximum:
            cache.popitem(last=False)
        return value

    def _measure(self, family, size, weight, text, dpi, *, tabular=False):
        key = (family, size, weight, tabular, dpi)

        def metrics():
            font = QFont(family)
            font.setPixelSize(size)
            font.setWeight(weight)
            if tabular:
                font.setFeature(QFont.Tag("tnum"), 1)
            return QFontMetricsF(font)

        measured = self._cached(self._font_metrics, key, metrics, 24)
        return self._cached(
            self._text_widths, (key, text), lambda: measured.horizontalAdvance(text), 2048
        )

    def _content_width(self, row, family, dpi):
        channels = tuple((str(child.get("number_text", "—")), str(child.get("unit_text", "")))
                         for child in row.get("paired_rows", [])[:2])
        key = (dpi, family, row["style"], row.get("bar_label") or row["label"],
               row.get("number_text"), row.get("unit_text"), row.get("number_reserve"),
               row.get("unit"), str(row.get("value")) if row.get("number_text") is None else "", channels)
        return self._cached(self._content_widths, key, lambda: self._measure_content(row, family, dpi), 768)

    def _measure_content(self, row, family, dpi):
        """Measure one unchanged single-reading renderer in logical pixels."""
        style = row['style']
        short = row.get('bar_label') or row['label']
        size = 9 if style == 'graph' else 11 if style in ('stacked', 'duplex') else 12
        split = isinstance(row.get('number_text'), str)
        number = row['number_text'] if split else str(row['value'])
        unit = row.get('unit_text', '') if split else ''
        suffix = 3 + self._measure(
            family, 9 if style in ('graph', 'stacked') else 10,
            QFont.Weight.Normal, unit, dpi,
        ) if unit else 0
        actual = self._measure(family, size, QFont.Weight.Medium, number, dpi, tabular=True) + suffix
        reserve = row.get('number_reserve', '999.9') if split else '999.9 ' + row.get('unit', '')
        stable_value = actual if style == 'graph' else max(
            actual, self._measure(family, size, QFont.Weight.Medium, reserve, dpi, tabular=True) + suffix,
        )
        if style == 'label_value':
            return min(110, self._measure(family, 11, QFont.Weight.Normal, short, dpi)) + 6 + stable_value
        if style == 'stacked':
            return max(min(66, self._measure(family, 9, QFont.Weight.Normal, short, dpi)), stable_value)
        if style == 'graph':
            return max(44, actual)
        if style in ('duplex', 'duplex_inline'):
            widths = [18 + max(
                self._measure(family, 11, QFont.Weight.Medium, str(channel.get('number_text', '—')), dpi, tabular=True),
                self._measure(family, 11, QFont.Weight.Medium, '999.9', dpi, tabular=True),
            ) + (3 + self._measure(family, 9, QFont.Weight.Normal, str(channel.get('unit_text', '')), dpi)
                 if channel.get('unit_text') else 0) for channel in row.get('paired_rows', [])[:2]]
            return (sum(widths) + 12 * max(0, len(widths)-1)
                    if style == 'duplex_inline' else max(widths, default=stable_value))
        return {'value': 0, 'icon_value': 23, 'trend_value': 42,
                'bar_value': 28, 'ring_value': 20}[style] + stable_value

    def _layout(self, host):
        binding, config, rows_snapshot = host.binding, self._config, self._rows

        def current():
            return (not self.closed and not self.paused and not host.closing
                    and self.hosts.get(host.state._host_id) is host
                    and host.binding is binding and binding is not None
                    and self._config is config and self._rows is rows_snapshot)

        if host.rect is None or not current():
            return
        state, rect = host.state, host.rect
        bar = config["top_bar"]
        layout = bar.get("screen_layouts", {}).get(state._host_id)
        sizing = layout or bar
        spacing = float(sizing.get("spacing", 12))
        dpi, scale = host.binding.dpi, host.binding.dpi / 96
        language = self._config.get("language", "en")
        family = ui_font(language)
        items, rows = [], []
        for row in screen_rows(self._rows, layout):
            value = dict(row)
            short = row.get("bar_label") or self._cached(
                self._short_labels, (row["metric"], row["label"], language),
                lambda: label_options(row["metric"], row["label"], language)[-1], 256
            )
            value["bar_label"] = short
            style = row["style"]
            children = row.get('group_rows', []) if row.get('grouped') is True else []
            width = (sum(self._content_width(child, family, dpi) for child in children)
                     + 10 * (len(children)-1)) if children else self._content_width(value, family, dpi)
            members = tuple((child['metric'], child.get('bar_label'), child.get('unit')) for child in children)
            key = (row["id"], style, short, row.get("unit", ""), family, dpi, members)
            self._widths[key] = max(width, self._widths.get(key, 0))
            # Width is the entire hit target in DIPs. Compress only the label,
            # never a value or unit. Keep automatic measurement independent of
            # overrides so restoring auto does not require a new sample.
            natural = self._widths[key]
            minimum = natural
            if style == "label_value" and not children:
                label = min(110, self._measure(family, 11, QFont.Weight.Normal, short, dpi))
                minimum -= max(0, label - 18)
            value["minimum_width_dip"] = max(MIN_ITEM_WIDTH, math.ceil(minimum + 12))
            value["maximum_width_dip"] = MAX_ITEM_WIDTH
            requested = row.get("width_dip", 0)
            ink = max(minimum, requested - 12) if requested else natural
            items.append(MetricItem(row["id"], ink, row["placement"], row.get("load_level") == 2))
            rows.append(value)
        # The reservation may be shifted by another AppBar; plan from its exact
        # final rectangle rather than the monitor top or Qt's global coordinates.
        geometry_key = (rect, dpi, sizing["height"], spacing,
                        tuple((item.id, item.measured_width_dip, item.placement, item.priority) for item in items))
        geometry_changed = host.geometry_key != geometry_key
        if geometry_changed:
            host.geometry = plan_top_bar(rect, dpi=dpi, items=items,
                                         height_dip=sizing["height"],
                                         gap_dip=spacing)
            host.geometry_key = geometry_key
        plan = host.geometry

        def relative(box):
            return dict(
                x=(box.left - rect.left) / scale,
                y=(box.top - rect.top) / scale,
                width=box.width / scale,
                height=box.height / scale,
            )

        by_id = {row["id"]: row for row in rows}
        visible, groups = [], set()
        for item in plan.items:
            value = dict(by_id[item.id], **relative(item.rect))
            value["group_start"] = value["placement"] not in groups
            groups.add(value["placement"])
            visible.append(value)
        refresh_rate = _screen_refresh_rate(host.screen)
        refresh_changed = state._refresh_rate != refresh_rate
        state._refresh_rate = refresh_rate
        prior_view = (state._menu, state._overflow, state._overflow_count,
                      state._panel_maximum, state._config, state._coating, state._spacing)
        state._rows, state._menu = visible, relative(plan.menu_hit)
        # The extra readouts only occupy free space, including after reorder/overflow.
        occupied = [state._menu, *(relative(item.rect) for item in plan.items)]
        if plan.overflow_hit:
            occupied.append(relative(plan.overflow_hit))
        edge, gap = 0, (0, 0)
        for region in sorted(occupied, key=lambda r: r["x"]):
            if region["x"] - edge > gap[1]:
                gap = (edge, region["x"] - edge)
            edge = max(edge, region["x"] + region["width"])
        if rect.width / scale - edge > gap[1]:
            gap = (edge, rect.width / scale - edge)
        state._menu.update(freeX=gap[0]+12, freeWidth=max(0, gap[1]-24))
        state._row_model.update(visible)
        if not current():
            return  # Model notifications can synchronously close/reconfigure a host.
        state._overflow = relative(plan.overflow_hit) if plan.overflow_hit else None
        if state._overflow and any(by_id[key].get("load_level") == 2 for key in plan.overflow_ids):
            state._overflow["alert"] = True
        state._overflow_count = len(plan.overflow_ids)
        state._panel_maximum = max(100, min(480, host.binding.work.height / scale - 16))
        state._config = screen_style(self._style, self._config.get("top_bar", {}).get("screen_layouts", {}).get(state._host_id))
        state._coating = self._coating if state._policy_allowed is None else state._policy_allowed
        state._spacing = spacing
        host.overflow_ids = plan.overflow_ids
        current_view = (state._menu, state._overflow, state._overflow_count,
                        state._panel_maximum, state._config, state._coating, state._spacing)
        if current_view != prior_view or not state._colors or refresh_changed:
            state._colors = palette(effective_skin(state._config), state._config.get("theme") == "dark",
                                    self._style.get("opacity", 94), frosted=state._coating,
                                    **glass_options(state._config))
            state.changed.emit()
        if not current():
            return
        native_changed = any(prior_view[4].get(key) != self._style.get(key)
                             for key in ("skin", "theme"))
        if native_changed:
            if host.material_bridge is not None:
                host.material_bridge.request("preference_changed")
            if not current():
                return
            if self._panel and self._panel["host"] is host:
                bridge = self._panel.get("material_bridge")
                if bridge is not None:
                    bridge.request("preference_changed")
        if geometry_changed and self._panel and self._panel["host"] is host:
            self._position_panel_safely()

    def preview_appearance(self, style, *, active=True):
        """Repaint existing bands/details only; no AppBar or metric-model work.

        Slider movement changes foreground coatings, not OS blur strength. Only
        a skin/theme change requests one coalesced native material update.
        """
        if self.closed:
            return
        self._preview_style = copy.deepcopy(style) if active else None
        if self.paused or self._applying:
            self._pending_appearance = copy.deepcopy(style), active
            return
        self._pending_appearance = None
        if style == self._style:
            return
        self._style = copy.deepcopy(style)
        selected = self._style
        for host in tuple(self.hosts.values()):
            if self.closed or self.paused or self._style is not selected:
                return
            if self.hosts.get(host.state._host_id) is not host or host.closing:
                continue
            state, previous = host.state, host.state._config
            state._config = screen_style(self._style, self._config.get("top_bar", {}).get("screen_layouts", {}).get(state._host_id))
            state._colors = palette(effective_skin(state._config), state._config.get("theme") == "dark",
                                    self._style.get("opacity", 94), frosted=state._coating,
                                    **glass_options(state._config))
            state.changed.emit()
            if self.closed or self.paused or self._style is not selected:
                return
            if self.hosts.get(state._host_id) is not host or host.closing:
                continue
            if any(previous.get(key) != self._style.get(key) for key in ("skin", "theme")):
                if host.material_bridge is not None:
                    host.material_bridge.request("preference_changed")
                if self.closed or self._style is not selected or self.hosts.get(state._host_id) is not host or host.closing:
                    continue
                if self._panel and self._panel["host"] is host:
                    bridge = self._panel.get("material_bridge")
                    if bridge is not None:
                        bridge.request("preference_changed")

    @Slot()
    def queue_rows(self):
        if self.hosts and not self.closed and not self._rows_timer.isActive():
            self._rows_timer.start()

    def _bar_health(self):
        # Never initialize a health monitor or request a new sample for the bar.
        health = (getattr(self.controller, "healthState", {})
                  if getattr(self.controller, "_health", True) is not None else {})
        return health if isinstance(health, dict) else {}

    @staticmethod
    def _alert_key(health):
        return (tuple(health.get("active", ())), health.get("protected"),
                health.get("enabled"), tuple(health.get("enabledRules", {}).items()),
                tuple(health.get("limits", {}).items()))

    @Slot()
    def _health_changed(self):
        # The guard can tick faster than sensors. Only a rule / alarm change
        # needs an extra presentation update between regular reading batches.
        if self.hosts and not self.paused and not self.closed and not self._rows_timer.isActive():
            if self._alert_key(self._bar_health()) != self._health_key:
                self.queue_rows()

    @Slot()
    def update_rows(self):
        self._rows_timer.stop()
        if not self._config.get("top_bar", {}).get("enabled") or self.paused or self.closed:
            return
        config = self._config
        rows = self.controller.topBarRows()
        if self.closed or self.paused or self._config is not config:
            return
        if (
            not isinstance(rows, list)
            or len(rows) > 64
            or len({row["id"] for row in rows}) != len(rows)
        ):
            raise AppBarError("Controller returned an invalid top bar row list")
        prefs = {item["id"]: item["prefs"] for item in self._config["top_bar"]["items"]}
        # The real Controller already projects each saved row. Legacy injected
        # controllers still receive the same pure formatter once, not twice.
        rows = [row if all(key in row for key in ("style", "placement", "icon", "trend_points"))
                else present_metric(row, prefs.get(row["id"], {})) for row in rows]
        health = self._bar_health()
        self._health_key = self._alert_key(health)
        rows = highlight_rows(rows, prefs, health, self._rows)
        changed = rows != self._rows
        self._rows = rows
        if changed:
            valid = {row["id"] for row in rows} | {OVERFLOW}
            if self._config.get("top_bar",{}).get("ai_status"):
                valid.update(CODEX_ROWS)
            if self._pending_hover and self._pending_hover[1] not in valid:
                self._pending_hover = None
                self._hover_timer.stop()
            if self._panel and self._panel["item"] not in valid:
                self.close_panel()
            for host in tuple(self.hosts.values()):
                if self.closed or self.paused or self._config is not config:
                    return
                if self.hosts.get(host.state._host_id) is not host or host.closing:
                    continue
                self._layout(host)
        if self.closed or self.paused or self._config is not config:
            return
        if self._panel:
            self._detail_data(self._panel["host"], self._panel["item"], self._panel["pinned"])

    def move_metric(self, item, before, placement, screen=None):
        valid = {row["id"] for row in self._rows}
        if item not in valid or before and before not in valid or placement not in ("left", "right"):
            return False
        move = getattr(self.controller, "placeLiveTopBarMetric", None)
        if screen is not None:
            return bool(move(item, before, placement, screen=screen)) if callable(move) else False
        return bool(move(item, before, placement)) if callable(move) else False

    def resize_metric(self, item, width, screen=None):
        if (self.closed or self.paused or not valid_width(width)
                or not any(row["id"] == item for row in self._rows)):
            return False
        resize = getattr(self.controller, "resizeLiveTopBarMetric", None)
        return bool(resize(item, width, screen=screen)) if callable(resize) else False

    def _rows_tick(self):
        try:
            self.update_rows()
        except Exception as error:
            if self.closed or self.paused:
                return  # Preserve the deliberate shutdown/pause status.
            self._errors.append("readings: " + str(error))
            self._close_hosts()
            self._status("failed", "无法更新顶部状态栏读数。")

    def _fullscreen_active(self):
        # This observes Shell ordering state, not permission for user interaction.
        # ABN_FULLSCREENAPP has no screen/window identity and its close notice
        # may be missing. It must never permanently disable visible bar input.
        return (self._dispatching_fullscreen
                or any(getattr(host.session, "_fullscreen", False) for host in self.hosts.values())
                or any(flags.get("fullscreen") is True for flags in self._notifications.values()))

    def _valid_target(self,item):
        if item in CODEX_ROWS:
            return bool(self._config.get("top_bar",{}).get("ai_status")
                        and getattr(self.controller,"insights",None))
        return item == OVERFLOW or any(row["id"] == item for row in self._rows)

    def hover(self, host_id, item):
        host = self.hosts.get(host_id)
        if (not self._details_allowed(host)
                or self._detail_wait is not None and self._detail_wait['pinned']
                or self._panel and self._panel["pinned"] and self._panel_visible(self._panel)):
            return
        if not self._valid_target(item):
            return
        sequence = self._new_detail_attempt("hover", host_id)
        self._trace_detail(sequence, "hover_wait")
        self._close_timer.stop()
        target = (host_id, item)
        if (
            self._panel
            and self._panel["host"] is self.hosts[host_id]
            and self._panel["item"] == item
            and self._panel_visible(self._panel)
        ):
            self._trace_detail(sequence, "show_returned", "no_op", "already_open")
            return
        if target != self._pending_hover:
            self._pending_hover = target
            self._hover_timer.start(80 if self._panel else 350)

    def leave(self):
        if self._detail_wait is not None and not self._detail_wait['pinned']:
            self._detail_wait = None
        self._pending_hover = None
        self._hover_timer.stop()
        if self._panel and not self._panel["pinned"]:
            self._close_timer.start()

    def enter_panel(self):
        self._close_timer.stop()
        self._hover_timer.stop()
        self._pending_hover = None

    def _open_hover(self):
        target, self._pending_hover = self._pending_hover, None
        if target and target[0] in self.hosts:
            self._show_panel(self.hosts[target[0]], target[1], False)

    def click(self, host_id, item):
        host = self.hosts.get(host_id)
        if not self._details_allowed(host):
            sequence = self._new_detail_attempt("click", host_id)
            self._trace_detail(sequence, "request", "blocked", self._detail_block_reason(host))
            return
        if (
            self._panel
            and self._panel["host"] is host
            and self._panel["item"] == item
            and self._panel["pinned"]
            and self._panel_visible(self._panel)
        ):
            self.close_panel()
        else:
            self._show_panel(host, item, True)

    def _new_detail_attempt(self, kind, host_id=None):
        self._detail_wait = None
        self._detail_serial += 1
        self._detail_request_host = host_id
        self._detail_attempt = dict(seq=self._detail_serial, kind=kind, phase="request",
                                    outcome="pending", reason="none")
        return self._detail_serial

    def _trace_detail(self, sequence, phase, outcome="pending", reason="none"):
        if sequence == self._detail_serial:
            self._detail_attempt.update(phase=phase, outcome=outcome, reason=reason)

    @staticmethod
    def _panel_visible(panel):
        """A retained record is not proof that either Qt surface is visible."""
        try:
            window = panel["window"]
            surfaces = (window, getattr(window, "quick_client", None))
            for surface in surfaces:
                if surface is None:
                    continue
                visible = getattr(surface, "isVisible", None)
                if not bool(visible() if callable(visible) else getattr(surface, "visible", False)):
                    return False
                state = getattr(surface, "windowState", None)
                if callable(state) and state() & Qt.WindowMinimized:
                    return False
            return window is not None
        except (RuntimeError, AttributeError, TypeError):
            return False

    def _detail_data(self, host, item, pinned, *, request=None):
        if item in CODEX_ROWS:
            if not self._valid_target(item):
                self.close_panel()
                return False
            selected = dict(id=item, label="Codex", value="", codex=True,
                            account=CODEX_ROWS.index(item)-1, overflow=False)
        elif item == OVERFLOW:
            layout = self._config["top_bar"].get("screen_layouts", {}).get(host.state._host_id)
            items = [dict(row) for row in screen_rows(self._rows, layout) if row["id"] in host.overflow_ids]
            selected = dict(
                id=OVERFLOW,
                label=host.state.tr("更多指标"),
                value="",
                overflow=True,
                items=items,
            )
        else:
            getter = getattr(self.controller, "topBarDetailRow", None)
            selected = getter(item) if callable(getter) else next(
                (dict(row) for row in self._rows if row["id"] == item), None
            )
            if not isinstance(selected, dict) or selected.get("id") != item:
                selected = None
            if selected is None:
                self.close_panel()
                return False
            selected["overflow"] = False
        selected["mode"] = "pinned" if pinned else "hover"
        changed = host.state._detail != selected
        if item == OVERFLOW:
            host.state._overflow_model.update(items)
        if changed:
            host.state._detail = selected
        if request is not None:
            request["publication"] = host.state._detail
        if changed:
            host.state.detailChanged.emit()
        return True

    def _detail_block_reason(self, host):
        if self.closed:
            return "closed"
        if self.paused:
            return "paused"
        if host is None:
            return "host_missing"
        if host.closing:
            return "host_closing"
        if self.hosts.get(host.state._host_id) is not host:
            return "host_replaced"
        if host.binding is None:
            return "binding_missing"
        if getattr(self, "_fullscreen_guard", None) is not None:
            self._read_foreground_visibility()
            if host.state._host_id in self._foreground_hidden_screens:
                return "fullscreen"
        if getattr(host, "foreground_hidden", False):
            return "fullscreen"
        return None

    def _details_allowed(self, host):
        return self._detail_block_reason(host) is None

    def _show_panel(self, host, item, pinned):
        sequence = self._new_detail_attempt("click" if pinned else "hover",
                                            host.state._host_id if host is not None else None)
        request = self._detail_attempt

        def current():
            return sequence == self._detail_serial and self._details_allowed(host)

        self._hover_timer.stop()
        self._close_timer.stop()
        self._pending_hover = None
        if not self._details_allowed(host):
            self._trace_detail(sequence, "request", "blocked", self._detail_block_reason(host))
            return
        if not self._valid_target(item):
            self._trace_detail(sequence, "request", "blocked", "unknown_row")
            return
        if self._await_detail_component(host, item, pinned, sequence):
            return
        if self._panel and (self._panel["host"] is not host or self._panel["pinned"] != pinned
                            or not self._panel_visible(self._panel)):
            self._trace_detail(sequence, "cleanup")
            self.close_panel(_attempt=sequence)
            if self._panel is not None or not current():
                return  # A synchronous cleanup callback owns this replacement.
        self._retry_retired()
        if not current():
            return
        if self.retired:
            self._trace_detail(sequence, "cleanup", "blocked", "cleanup_pending")
            self._status("partial", "顶部状态栏清理未完成。")
            return
        self._trace_detail(sequence, "data")
        if not self._detail_data(host, item, pinned, request=request):
            return
        if not current():
            self._clear_detail_publication(host, sequence, request)
            return
        window = bridge = panel = pending = None
        failed = False
        try:
            if self._panel is None:
                self._trace_detail(sequence, "create_window")
                window = self._make_window("details", host.state, host.screen, pinned)
                pending = dict(host=host, item=item, pinned=pinned, window=window,
                               binding=None, material_bridge=None)
                if not current():
                    return
                self._trace_detail(sequence, "create_material")
                bridge = self._material_bridge(window, host.state, "details")
                pending["material_bridge"] = bridge
                if not current():
                    return
                # Keep the exact returned lease locally before bind() can emit
                # callbacks or fail. A late record must never revive _panel.
                self._trace_detail(sequence, "prepare_native")
                pending["binding"] = self.adapter.prepare(window, host.screen)
                self._trace_detail(sequence, "bind_material")
                self._bind_material(bridge, pending["binding"])
                if not current() or self._panel is not None:
                    return
                self._panel, pending = pending, None
                if self._native_windows():
                    window.widthChanged.connect(self._queue_panel_geometry)
                    window.heightChanged.connect(self._queue_panel_geometry)
            else:
                self._panel["item"] = item
            panel = self._panel
            self._trace_detail(sequence, "position")
            self._position_panel()
            if not current() or self._panel is not panel:
                if self._panel is panel and sequence == self._detail_serial:
                    self.close_panel(_attempt=sequence)
                return
            if window is not None:
                self._trace_detail(sequence, "prepare_before_show")
                prepare = getattr(bridge, "prepare_before_show", None)
                if callable(prepare):
                    prepare()
            if not current() or self._panel is not panel:
                if self._panel is panel and sequence == self._detail_serial:
                    self.close_panel(_attempt=sequence)
                return
            self._trace_detail(sequence, "show")
            self.adapter.show(panel["binding"], activate=pinned)
            if not current() or self._panel is not panel:
                if self._panel is panel and sequence == self._detail_serial:
                    self.close_panel(_attempt=sequence)
                return
            self._trace_detail(sequence, "show_returned", "returned")
            QTimer.singleShot(0, lambda: self._position_panel_safely(panel, sequence))
        except Exception as error:
            failed = True
            self._trace_detail(sequence, self._detail_attempt.get("phase", "request"), "failed", "operation_failed")
            self._errors.append("details: " + str(error))
            if pending is not None and isinstance(error, WindowPreparationError):
                pending["binding"] = error.binding
                try:
                    self._bind_material(bridge, pending["binding"])
                except Exception as bind_error:
                    self._errors.append("detail binding: " + str(bind_error))
            if panel is not None and self._panel is panel and sequence == self._detail_serial:
                self.close_panel(_attempt=sequence)
        finally:
            if pending is not None:
                self._dispose_panel(pending)
            self._clear_detail_publication(host, sequence, request)
            if self.closed or self.paused:
                self._status(
                    "failed" if self.retired else "disabled" if self.closed else "paused",
                    "顶部状态栏清理未完成。" if self.retired else "",
                )
            elif failed and sequence == self._detail_serial:
                self._status("partial", "无法打开指标详情。")
            elif pending is not None and self.retired and sequence == self._detail_serial:
                self._status("partial" if self.hosts else "failed", "顶部状态栏清理未完成。")

    def _clear_detail_publication(self, host, sequence, request):
        # A fullscreen transition can invalidate an automatic hover without
        # replacing it. Clear its own data, including cancellation during emit,
        # while preserving any newer publication or panel on this host.
        if sequence != self._detail_serial and not request.get("cancelled_hover"):
            return
        state, published = host.state, request.get("publication")
        if (published is None or state._detail is not published
                or self._panel is not None and self._panel["host"].state is state):
            return
        empty = {}
        state._detail, state._detail_coating = empty, False
        state.materialChanged.emit()
        if state._detail is empty:
            state.detailChanged.emit()

    def _position_panel_safely(self, expected=None, sequence=None):
        panel = self._panel if expected is None else expected
        sequence = self._detail_serial if sequence is None else sequence
        if self._panel is not panel or sequence != self._detail_serial:
            return
        try:
            self._position_panel()
            if sequence is not None and self._panel is expected:
                self._trace_detail(sequence, "deferred_position", "returned")
        except Exception as error:
            self._errors.append("details: " + str(error))
            if self._panel is panel and sequence == self._detail_serial:
                self.close_panel(_attempt=sequence)
                self._status("partial", "无法打开指标详情。")

    @Slot()
    def _queue_panel_geometry(self):
        if self._panel and not self.closed and not self._panel_geometry_timer.isActive():
            self._panel_geometry_timer.start()

    def _position_panel(self):
        if self.closed or not self._panel:
            return
        panel = self._panel
        host, item = panel["host"], panel["item"]
        local = (
            host.state._overflow
            if item == OVERFLOW
            else next((row for row in host.state._rows if row["id"] == item), None)
        )
        if item in CODEX_ROWS:
            left=host.state._menu.get("freeX",0)
            available=host.state._menu.get("freeWidth",0)
            if available<28 or not self._valid_target(item):
                self.close_panel()
                return
            center=max(left,min(left+available,host.state._codex_x.get(item,left+72)))
            local=dict(x=center-1,width=2)
        if local is None:
            local = host.state._overflow
        if local is None:
            self.close_panel()
            return
        scale = host.binding.dpi / 96
        anchor = PixelRect(
            host.rect.left + round(local["x"] * scale),
            host.rect.top,
            host.rect.left + round((local["x"] + local["width"]) * scale),
            host.rect.bottom,
        )
        self.adapter.place_panel(
            panel["binding"], anchor, host.binding.work, host.binding.dpi
        )
        if self._panel is not panel or self.closed:
            return
        if self._native_windows():
            from widget_material_geometry import rounded_mask

            window, binding = panel["window"], panel["binding"]
            configure_corners = getattr(window, "configure_native_corners", None)

            def current():
                if self.closed or self._panel is not panel or panel.get("binding") is not binding:
                    return False
                self.adapter.backend.validate(binding.token)
                return not self.closed and self._panel is panel and panel.get("binding") is binding

            if callable(configure_corners) and configure_corners(binding.hwnd, valid=current):
                panel["mask_size"] = None
                return
            if self._panel is not panel or self.closed:
                return
            if callable(configure_corners) and window.mask().isEmpty():
                # An unsuccessful native preference may have removed the old
                # region first. Restore fallback even when size is unchanged.
                panel["mask_size"] = None
            size = (window.width(), window.height())
            if panel.get("mask_size") != size:
                width, height = size
                window.setMask(rounded_mask(((0, 0, width, height, min(16, width / 2, height / 2)),)))
                panel["mask_size"] = size

    def close_panel(self, *, _attempt=None):
        self._detail_wait = None
        if _attempt is None:
            sequence = self._new_detail_attempt("none")
            self._trace_detail(sequence, "close", "closed")
        self._hover_timer.stop()
        self._close_timer.stop()
        self._panel_geometry_timer.stop()
        self._pending_hover = None
        panel, self._panel = self._panel, None
        if panel:
            self._dispose_panel(panel)
            state = panel["host"].state
            # Native cleanup may synchronously open a replacement on this
            # same host. The old panel must not erase its content/material.
            if self._panel is None or self._panel["host"].state is not state:
                state._detail = {}
                state._detail_coating = False
                state.materialChanged.emit()
                state.detailChanged.emit()

    def _dispose_panel(self, panel):
        hide_error = None
        if panel.get("binding") is not None:
            try:
                # Retain HWND/token/material for retry, but do not leave an
                # unclosed topmost panel covering work if material clear fails.
                self.adapter.hide(panel["binding"])
            except Exception as error:
                hide_error = error
                self._errors.append("detail hide: " + str(error))
        try:
            self._close_material(panel)
            if hide_error is not None:
                raise AppBarError("Own detail panel did not hide") from hide_error
            if panel.get("binding") is not None:
                self.adapter.release(panel["binding"])
                panel["binding"] = None
            client = getattr(panel["window"], "quick_client", None)
            dispose = getattr(panel["window"], "dispose", None)
            if callable(dispose):
                dispose()
                if client is not None:
                    client.deleteLater()
            panel["window"].deleteLater()
        except Exception as error:
            self._errors.append("detail cleanup: " + str(error))
            self.retired.append(panel)

    def open_settings(self):
        if self.closed:
            return
        self.close_panel()
        if self.closed:
            return
        self.runtime.show_settings("__top_bar__")

    def open_history(self, host_id):
        host = self.hosts.get(host_id)
        if self.closed or host is None or host.closing:
            return
        item_id = host.state._detail.get("id")
        item = next((item for item in self._config.get("top_bar", {}).get("items", [])
                     if item["id"] == item_id), None)
        self.close_panel()
        if self.closed or self.hosts.get(host_id) is not host or host.closing:
            return
        callback = getattr(self.controller, "openHistoryMetric", None)
        if item is not None and callable(callback):
            callback(item["metric"], item.get("prefs", {}))
        else:
            self.runtime.show_settings("__history__")

    def focus_details(self):
        """An explicit tray/keyboard action, never invoked by hover/data updates."""
        if self.closed:
            return
        if self.paused:
            self.resume()
        if self.hosts and self._rows:
            host = next(iter(self.hosts.values()))
            self.click(host.state._host_id, self._rows[0]["id"])
        else:
            self.open_settings()

    def menu(self, host_id):
        host = self.hosts.get(host_id)
        if getattr(self, "_fullscreen_guard", None) is not None:
            self._read_foreground_visibility()
            if host_id in self._foreground_hidden_screens:
                return
        if host is not None and getattr(host, "foreground_hidden", False):
            return
        if self.closed or host is None:
            return
        self.close_panel()
        if self.closed or self.hosts.get(host_id) is not host:
            return
        self._close_menu()
        if self.closed or self.hosts.get(host_id) is not host:
            return
        config = self._config or self.controller._saved
        self._menu = QMenu(theme=config.get("theme", "light"), language=config.get("language", "zh-CN"))
        self._menu_host_id = host_id
        tr = self.hosts[host_id].state.tr
        settings = self._menu.addAction(tr("顶部状态栏设置"), self.open_settings)
        set_action_icon(settings, "sliders-horizontal")
        self._menu.addSeparator()
        self._menu.addAction(tr("暂时隐藏"), self.pause)
        disable = self._menu.addAction(tr("关闭状态栏…").removesuffix("…"))
        disable.setObjectName("topBarDisable")
        set_action_icon(disable, "x")
        disable.triggered.connect(lambda: self.controller.setTopBarEnabled(False))
        self._menu.popup(QCursor.pos())

    def _close_menu(self):
        menu, self._menu = self._menu, None
        self._menu_host_id = None
        if menu is not None:
            menu.close()
            menu.deleteLater()

    def pause(self):
        if self.closed:
            return
        self.paused = True
        self._close_hosts()
        self._status(
            "failed" if self.retired else "paused", "顶部状态栏清理未完成。" if self.retired else ""
        )

    def resume(self):
        if self.closed:
            return
        self.paused = False
        self.apply(self._config)

    def refresh(self):
        if self.hosts and not self.closed and not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def native_message(self, hwnd, message, wparam=0, lparam=0):
        if self.closed:
            return
        host = next((record for record in self.hosts.values() if record.binding.hwnd == hwnd), None)
        if host is None or host.closing:
            return
        flags = self._notifications.setdefault(host.state._host_id, {})
        if message == self.adapter.taskbar_message:
            if not self._shell_pending:
                self._shell_notice_serial += 1
            self._shell_pending = True
        elif message == self.adapter.callback_message:
            if wparam == ABN_POSCHANGED:
                flags["position"] = True
            elif wparam == ABN_FULLSCREENAPP:
                previous = getattr(host, "fullscreen_observed", None)
                if previous is None:
                    previous = flags.get("fullscreen", getattr(host.session, "_fullscreen", False))
                # Retain the last receipt across queue hand-off: the session
                # may not yet have consumed this host's notification batch.
                host.fullscreen_observed = bool(lparam)
                host.fullscreen_notice_serial = self._shell_notice_serial
                flags["fullscreen"] = bool(lparam)
                flags["fullscreen_notice"] = self._shell_notice_serial
                if bool(lparam) and previous is not True:
                    self._fullscreen_enter(host)
                if getattr(self, "_fullscreen_guard", None) is not None:
                    self._invalidate_foreground_visibility()
        elif message == WM_ACTIVATE:
            flags["activation"] = bool(wparam & 0xFFFF)
        elif message == WM_WINDOWPOSCHANGED:
            flags["window_position"] = True
        elif message in (WM_DPICHANGED, WM_DISPLAYCHANGE):
            flags["position"] = True
            if getattr(self, "_fullscreen_guard", None) is not None:
                self._invalidate_foreground_visibility()
        elif message == WM_NCDESTROY:
            flags["destroyed"] = True
        else:
            return
        self.refresh()

    def _fullscreen_enter(self, host):
        """Cancel older automatic hover, without vetoing later user intent."""
        host_id = host.state._host_id
        if self._pending_hover and self._pending_hover[0] == host_id:
            self._pending_hover = None
            self._hover_timer.stop()
        if (self._detail_request_host == host_id
                and self._detail_attempt.get("kind") == "hover"):
            self._detail_attempt["cancelled_hover"] = True
            sequence = self._new_detail_attempt("hover")
            self._trace_detail(sequence, "hover_wait", "closed", "fullscreen")
        panel = self._panel
        if panel and panel["host"] is host and not panel["pinned"]:
            sequence = self._detail_serial
            # Never release an HWND from within the Shell's native callback.
            QTimer.singleShot(0, lambda: self._dismiss_fullscreen_hover(panel, sequence))

    def _dismiss_fullscreen_hover(self, panel, sequence):
        if (sequence == self._detail_serial and self._panel is panel
                and not panel["pinned"]):
            self.close_panel()

    def _refresh(self):
        if self.closed or self.paused:
            return
        notifications, self._notifications = self._notifications, {}
        shell, self._shell_pending = self._shell_pending, False
        shell_notice = self._shell_notice_serial
        shell_changed = False
        shell_same = False
        if shell:
            observed = self._read_shell_identity()
            shell_same = observed is not None and observed == self._shell_identity
            shell_changed = (observed is not None and self._shell_identity is not None
                             and observed != self._shell_identity)
            if observed is not None:
                self._shell_identity = observed
            self._shell_identity_observed = True
            if shell_changed:
                # TaskbarCreated is also sent for a primary-screen DPI change.
                # Only a verified replacement Shell invalidates its old notices.
                notifications = {name: {key: value for key, value in flags.items()
                                         if key not in ("fullscreen", "fullscreen_notice")
                                         or flags.get("fullscreen_notice", -1) >= shell_notice}
                                 for name, flags in notifications.items()}
        if self.closed or self.paused:
            return
        previous_fullscreen = self._dispatching_fullscreen
        self._dispatching_fullscreen = previous_fullscreen or any(
            flags.get("fullscreen") is True for flags in notifications.values()
        )
        try:
            if shell:
                self._shell_epoch += 1
            processed_epoch = self._shell_epoch
            for name, host in list(self.hosts.items()):
                if self.closed or self.paused:
                    break
                if self.hosts.get(name) is not host or host.closing:
                    continue
                flags = notifications.get(name, {})
                try:
                    recreate = shell and not shell_same and host.shell_epoch < self._shell_epoch
                    reset_fullscreen = recreate and shell_changed
                    if flags.get("destroyed"):
                        raise AppBarError("Owned top bar window was destroyed before unregister")
                    if "fullscreen" in flags and not reset_fullscreen:
                        result = host.session.fullscreen(flags["fullscreen"])
                        if not result.ok:
                            raise AppBarError("Could not update AppBar fullscreen order")
                    if "activation" in flags:
                        if not host.session.notify_activation(flags["activation"]).ok:
                            raise AppBarError("Could not notify AppBar activation")
                    if flags.get("window_position"):
                        if not host.session.notify_window_position().ok:
                            raise AppBarError("Could not notify AppBar window position")
                    self._sync_host(
                        host, shell_recreated=recreate, invalidate_fullscreen=reset_fullscreen,
                        fullscreen=flags.get("fullscreen") if reset_fullscreen else None,
                        shell_epoch=processed_epoch,
                    )
                except Exception as error:
                    self._errors.append(name + ": " + str(error))
                    if self.hosts.get(name) is host:
                        self._drop(name)
            if self._errors:
                self._status("partial" if self.hosts else "failed", "无法为部分显示器预留顶部空间。")
        finally:
            self._dispatching_fullscreen = previous_fullscreen

    def _dispose(self, host):
        host.closing = True
        if host.fans is not None:
            host.fans.close()
            host.fans = None
        hide_error = None
        if host.binding is not None:
            try:
                # Hide independently of material cleanup. A failed clear must
                # not leave a stale topmost bar covering the user's work.
                self.adapter.hide(host.binding)
            except Exception as error:
                hide_error = error
                self._errors.append(host.state._host_id + " hide: " + str(error))
        try:
            self._close_material(host)
            if hide_error is not None:
                raise AppBarError("Own top bar did not hide") from hide_error
            if host.session is not None:
                result = host.session.close()
                if not result.cleanup_complete:
                    raise AppBarError("; ".join(result.errors) or "AppBar cleanup incomplete")
            if host.binding is not None:
                self.adapter.release(host.binding)
                host.binding = None
            host.window.deleteLater()
            host.state.deleteLater()
        except Exception as error:
            self._errors.append(host.state._host_id + " cleanup: " + str(error))
            self.retired.append(host)  # Keep the actual owned object alive for a retry.

    def _drop(self, name):
        host = self.hosts.pop(name)
        self._notifications.pop(name, None)
        if self._panel and self._panel["host"] is host:
            self.close_panel()
        self._dispose(host)

    def _close_hosts(self):
        self._stop_fullscreen_guard()
        self._detail_compile_timer.stop()
        self._close_menu()
        self.close_panel()
        self._rows_timer.stop()
        self._refresh_timer.stop()
        self._notifications.clear()
        self._shell_pending = False
        for name in list(self.hosts):
            self._drop(name)

    def _retry_retired(self):
        pending, self.retired = self.retired, []
        for record in pending:
            if isinstance(record, Host):
                self._dispose(record)
            else:
                self._dispose_panel(record)

    @staticmethod
    def _close_material(record):
        bridge = record.material_bridge if isinstance(record, Host) else record.get("material_bridge")
        if bridge is None:
            return
        bridge.close()
        if isinstance(record, Host):
            record.material_bridge = None
        else:
            record["material_bridge"] = None
        delete = getattr(bridge, "deleteLater", None)
        if callable(delete):
            delete()

    def close(self):
        if self._closing or (self.closed and not self.retired and self._fullscreen_guard is None):
            return
        # Native hide/clear can synchronously dispatch Qt callbacks. Close the
        # admission gate first, while retained leases stay valid for cleanup.
        self.closed = True
        self._closing = True
        try:
            self._detail_compile_timer.stop()
            compiling, self._detail_component = self._detail_component, None
            if compiling is not None:
                compiling.statusChanged.disconnect(self._detail_component_changed)
                compiling.deleteLater()
            self._close_hosts()
            self._retry_retired()
            if self._filter_installed:
                self.app.removeNativeEventFilter(self._filter)
                self._filter_installed = False
            self._status(
                "failed" if self.retired or self._fullscreen_guard is not None else "disabled",
                "顶部状态栏清理未完成。" if self.retired or self._fullscreen_guard is not None else "",
            )
        finally:
            self._closing = False
