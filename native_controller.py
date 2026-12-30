"""Native Qt state, validated edits and sensor delivery. No browser or HTTP server."""

import copy
import hashlib
import json
import logging
import math
import threading
import time
import uuid
from collections import deque
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, Signal, Slot
from PySide6.QtQml import QJSValue
from PySide6.QtWidgets import QFileDialog

import process_usage
import sensors
from adaptive_sampling import SamplingPolicy, trend_frame
from backup_manager import BackupManager
from bar_insights import Insights
from compact_labels import display_label, label_options, metric_names
from configuration_scopes import SCOPE_FIELDS as CONFIGURATION_SCOPES
from configuration_scopes import merge_scope, rebase_saved_changes, scope_dirty
from desktop_placement import desktop_plan, distinguish_screens
from external_sensor import EXTERNAL_SLOTS, PROVIDER, inventory_display, sensor_binding
from history_store import DEFAULT_METRICS
from installer import set_autostart
from layout_assist import (
    align_layout,
    append_layout,
    assist_rect,
    distribute_layout,
    swap_layout,
)
from localization import LANGUAGES, MESSAGES, translate
from material_policy import render_policy
from metrics import METRICS, SCOPE_FIELDS, display_value, metric_info, numeric
from native_card import formatted
from native_layout import (
    LayoutCapacityError,
    effective_size,
    grid_plan,
    logical_widget_id,
    minimum_size,
    windows,
)
from presets import CATALOG_INFO, catalogue
from product_version import VERSION
from responsive_layout import (
    STRIP_HEIGHT,
    STRIP_MIN_HEIGHT,
    ResponsiveLayoutError,
    dimensions,
    is_responsive,
    metric_rects,
    minimum_dimensions,
    resize_minimum,
    responsive_plan,
)
from sensor_diagnostics import cooling_noise_rows, reading_source, source_rows, unavailable_reason
from skin_styles import GLASS_SKINS, effective_skin
from stats_config import DEFAULT, MAX_WIDGETS, MODULES, SKINS, load, save, validate
from top_bar_config import screen_defaults, valid_width
from top_bar_feedback import hardware_feedback
from top_bar_layout import metric_icon, present_metric
from top_bar_profiles import (
    align_pair_trends,
    can_gauge,
    detail_profile,
    effect_strength,
    group_channels,
    paired_channels,
    validate_group_metrics,
)
from widget_catalog import CATEGORIES, TEMPLATES, from_template
from workspace_tools import WorkspaceTools


def choices(value):
    return [dict(id=key, label=label) for key, label in value.items()]


class Controller(WorkspaceTools):
    healthChanged = Signal()
    experimentsChanged = Signal()
    experimentReadReady = Signal()
    experimentRefreshRequested = Signal()
    incidentsChanged = Signal()
    _samplingState = Signal(str, float)

    def set_sampling_state(self, mode, interval):
        self._samplingState.emit(mode, interval)

    @Slot(str, float)
    def _sampling_changed(self, mode, interval):
        self.sampling_mode = mode
        self.sampling_interval = interval
        self.healthChanged.emit()

    def experiment_monitor(self):
        if self._experiments is None:
            from experiments import ExperimentMonitor
            from stats_config import BASE
            self._experiments = ExperimentMonitor(BASE, self.experimentReadReady.emit)
        return self._experiments

    def notify_experiments(self):
        monitor = self._experiments
        self._experiment_busy = monitor.busy
        self._experiment_enabled = monitor.options["enabled"] and bool(
            self._experiment_visible or monitor.options["sharePath"] or
            any(j.get("state") == "running" for j in monitor.rows.get("local", {}).get("jobs", ())))
        self.experimentsChanged.emit()

    @Slot(bool)
    def setExperimentVisible(self, visible):
        self._experiment_visible = visible
        if self._experiments is not None:
            self.notify_experiments()

    @Property("QVariantMap", notify=experimentsChanged)
    def experimentState(self):
        return self.experiment_monitor().view(self.language == "en", self._memory_pressure.is_set())

    @Slot(int, result=bool)
    def setExperimentInterval(self, seconds):
        ok = self.experiment_monitor().set_interval(seconds)
        self.notify_experiments()
        return ok

    @Slot(str, str, result=bool)
    def renameExperimentSource(self, identifier, name):
        ok = self.experiment_monitor().rename(identifier, name)
        self.notify_experiments()
        return ok

    @Slot(str, bool, result=bool)
    def setExperimentOption(self, key, value):
        ok = self.experiment_monitor().set_option(key, value)
        self.notify_experiments()
        return ok

    @Slot(str, result=bool)
    def removeExperimentSource(self, identifier):
        ok = self.experiment_monitor().remove(identifier)
        self.notify_experiments()
        return ok

    @Slot()
    def refreshExperiments(self):
        if self.experiment_monitor().refresh():
            self.experimentRefreshRequested.emit()
        self.notify_experiments()

    @Slot(str, str, result=bool)
    def addExperimentSource(self, kind, value):
        en, config = self.language == "en", ""
        if kind == "ssh-file":
            config, _ = QFileDialog.getOpenFileName(None, "OpenSSH config" if en else "选择 OpenSSH 配置",
                                                    str(Path.home() / ".ssh"), "OpenSSH (*)")
            if not config:
                return True
            kind = "ssh"
        elif kind in ("log", "snapshot", "share"):
            if kind == "share":
                value, _ = QFileDialog.getSaveFileName(None, "Share readings" if en else "共享本机读数",
                                                       "desktop-stats.json", "JSON (*.json)")
            else:
                filters = "Progress (*.json *.jsonl *.ndjson *.log *.txt)" if kind == "log" else "JSON (*.json)"
                value, _ = QFileDialog.getOpenFileName(None, "Choose source" if en else "选择来源", "", filters)
            if not value:
                return True
        ok = self.experiment_monitor().add(kind, value, config)
        self.notify_experiments()
        return ok

    def health_monitor(self):
        if self._health is None:
            from health_monitor import HealthMonitor
            from stats_config import BASE

            self._health = HealthMonitor(BASE, self.incidentsChanged.emit)
            self.adaptiveEnabled = self._health.options["adaptive"]
            self._alert_sources = self._health.sources()
        return self._health

    @Property("QVariantMap", notify=healthChanged)
    def healthState(self):
        return self.health_monitor().state(self.sampling_mode, self.sampling_interval)

    @Property("QVariantList", notify=incidentsChanged)
    def incidents(self):
        return self.health_monitor().events()

    @Slot(str, "QVariant", result=bool)
    def setHealthOption(self, name, value):
        monitor = self.health_monitor()
        if not monitor.set_option(name, value):
            return False
        self.adaptiveEnabled = monitor.options["adaptive"]
        self._alert_sources = monitor.sources()
        self.healthChanged.emit()
        return True

    @Slot(str, result="QVariantMap")
    def incidentDetail(self, event_id):
        return self.health_monitor().detail(event_id)

    draftChanged = Signal()
    savedChanged = Signal()
    dataChanged = Signal()
    sensorsChanged = Signal()
    devicesChanged = Signal()
    statusChanged = Signal()
    materialChanged = Signal()
    motionChanged = Signal()
    _adaptiveMotionChanged = Signal(bool)
    topBarStatusChanged = Signal()
    previewChanged = Signal()
    catalogChanged = Signal()
    languageChanged = Signal()
    themeChanged = Signal()
    draftHistoryChanged = Signal()
    backups = Property(QObject, lambda self: self._backups, constant=True)
    # The Python sampler publishes one immutable snapshot per tick. Pass it to
    # the Python receiver directly, without a full QVariantMap round trip.
    sampleReady = Signal(object)
    processUsageChanged = Signal()
    _processUsageReady = Signal(int, object)
    applyRequested = Signal(bool)
    topBarApplyRequested = Signal()
    settingsRequested = Signal(str)
    positionChanged = Signal(str, int, int)
    moveStarted = Signal(str)
    moveFinished = Signal(str)
    menuRequested = Signal(str)
    windowCloseRequested = Signal(str)
    detailsRequested = Signal(str, int, float, float)
    quitRequested = Signal()

    def __init__(self):
        super().__init__()
        self._saved = load()
        self._health = None
        self._experiments = None
        self._experiment_busy = self._experiment_enabled = self._experiment_visible = False
        self._alert_sources = frozenset()
        self._guard_reading = None
        self.sampling_mode = "normal"
        self.sampling_interval = self._saved["refresh"]
        self.adaptiveEnabled = True
        self.sampling_interactive = False
        self._samplingState.connect(self._sampling_changed)
        self._draft = copy.deepcopy(self._saved)
        self._data = {}
        self._devices = {}
        self._history = deque(maxlen=40)
        self._minute_history = deque(maxlen=61)
        self._external_rows = {}
        self._discovered_ids = {}
        self._sensor_revision = 0
        self._sensor_notify_at = 0.0
        self._reading_notify_at = float("-inf")
        self._reading_notify_timer = QTimer(self)
        self._reading_notify_timer.setSingleShot(True)
        self._reading_notify_timer.timeout.connect(self._emit_reading)
        self._external_revision = None
        self._status = ""
        self._commit_error = ""
        self._material = {"material": "solid"}
        self._motion_enabled = True
        self._adaptive_motion_paused = False
        self._adaptiveMotionChanged.connect(self._set_adaptive_motion_paused)
        self._top_bar_status = {"state": "disabled", "detail": "顶部栏未启用"}
        self._window_materials = {}
        self._preview_area = None
        self._preview_screens = []
        self._preview_positions = {}
        self._undo_drafts = []
        self._redo_drafts = []
        self._replacement_backup = None
        self._last_edit_key = None
        self._last_edit_time = 0
        self._catalog_value = None
        self._catalog_state = self._catalog_fingerprint()
        self._notified_language = self._draft["language"]
        self._notified_theme = self._draft["theme"]
        self.stop = threading.Event()
        self._memory_pressure = threading.Event()
        self.thread = None
        self._process_monitor = None
        self._process_sampling_enabled = False
        self._process_requests, self._process_results = {}, {}
        self._process_generation = self._process_usage_revision = 0
        self._processUsageReady.connect(self._receive_process_usage)
        self.insights = Insights(self)
        self._backups = BackupManager(self)
        self.sampleReady.connect(self.receive)
        self.draftChanged.connect(self._update_catalog)
        self.draftChanged.connect(self.previewChanged.emit)
        self.draftChanged.connect(self._update_language)
        self.draftChanged.connect(self._update_theme)
        self.savedChanged.connect(self.historyRecordingChanged.emit)
        self.devicesChanged.connect(self.historyOptionsChanged.emit)

    draft = Property("QVariantMap", lambda self: self._draft, notify=draftChanged)
    saved = Property("QVariantMap", lambda self: self._saved, notify=savedChanged)
    scopeDirty = Property(
        "QVariantMap",
        lambda self: {scope: scope_dirty(self._saved, self._draft, scope) for scope in CONFIGURATION_SCOPES},
        notify=draftChanged,
    )
    replacementPending = Property(bool, lambda self: self._replacement_backup is not None, notify=draftChanged)
    readings = Property("QVariantMap", lambda self: self._data, notify=dataChanged)
    history = Property("QVariantList", lambda self: list(self._history), notify=dataChanged)
    sensorRevision = Property(int, lambda self: self._sensor_revision, notify=sensorsChanged)
    externalStatus = Property(
        "QVariantMap",
        lambda self: self._data.get(
            "external_status",
            {
                "state": "idle",
                "detail": "扩展采集器按需运行",
                "sensor_count": 0,
                "available_count": 0,
                "hardware_count": 0,
                "version": "0.9.6",
                "updated_at": None,
            },
        ),
        notify=sensorsChanged,
    )
    devices = Property("QVariantMap", lambda self: self._devices, notify=devicesChanged)
    language = Property(str, lambda self: self._draft["language"], notify=languageChanged)
    theme = Property(str, lambda self: self._draft["theme"], notify=themeChanged)
    panelStyle = Property(str, lambda self: self._draft["panel_style"], notify=draftChanged)
    texts = Property(
        "QVariantMap", lambda self: MESSAGES[self._draft["language"]], notify=languageChanged
    )
    dirty = Property(bool, lambda self: self._draft != self._saved, notify=draftChanged)
    canUndoDraft = Property(bool, lambda self: bool(self._undo_drafts), notify=draftHistoryChanged)
    canRedoDraft = Property(bool, lambda self: bool(self._redo_drafts), notify=draftHistoryChanged)
    status = Property(
        str, lambda self: translate(self._status, self._draft["language"]), notify=statusChanged
    )
    version = Property(str, lambda self: VERSION, constant=True)
    material = Property("QVariantMap", lambda self: self._material, notify=materialChanged)
    motionEnabled = Property(
        bool, lambda self: (self._motion_enabled and not self._memory_pressure.is_set()
                           and not self._adaptive_motion_paused),
        notify=motionChanged,
    )

    codexService = Property(QObject, lambda self: self.insights, constant=True)

    @Slot(bool)
    def setCodexPanelActive(self, active):
        if self.insights.panel_active != active:
            self.insights.panel_active = active
            if (not self.stop.is_set() and not self._memory_pressure.is_set()
                    and not getattr(self, "_headless", False)):
                self.insights.update(self._saved, self._data)

    def set_memory_pressure(self, active: bool):
        """Qt thread only. The collector owns hardware cleanup and reinitialization."""
        if self.stop.is_set() or active == self._memory_pressure.is_set():
            return
        if active:
            self._memory_pressure.set()
            self._history.clear()
            self._minute_history.clear()
            self._process_results.clear()
            self.insights.suspend()
        else:
            self._memory_pressure.clear()
        self._sync_process_requests()
        if self._motion_enabled:
            self.motionChanged.emit()

    @Slot(bool)
    def _set_adaptive_motion_paused(self, paused):
        if not self.stop.is_set() and paused != self._adaptive_motion_paused:
            self._adaptive_motion_paused = paused
            if self._motion_enabled and not self._memory_pressure.is_set():
                self.motionChanged.emit()

    def set_motion_enabled(self, enabled):
        enabled = bool(enabled)
        if enabled != self._motion_enabled:
            self._motion_enabled = enabled
            self.motionChanged.emit()

    topBarStatus = Property(
        "QVariantMap", lambda self: self._top_bar_status, notify=topBarStatusChanged
    )

    def set_top_bar_status(self, value):
        if self._top_bar_status != value:
            self._top_bar_status = copy.deepcopy(value)
            self.topBarStatusChanged.emit()

    @Slot(str, "QVariant")
    def changeTopBar(self, field, selected):
        if field not in ("enabled", "monitor_mode", "height", "screens", "spacing", "ai_status", "power_summary",
                         "game_mode", "motion_mode"):
            return
        # QVariant parameters retain a JavaScript array as QJSValue. Convert
        # this explicit list boundary before validation/deepcopy, not into the
        # persistent draft or an undo snapshot.
        if field == "screens" and isinstance(selected, QJSValue):
            selected = selected.toVariant()
        value = copy.deepcopy(self._draft)
        if field == "height" and isinstance(selected, float) and selected.is_integer():
            selected = int(selected)
        value["top_bar"][field] = selected
        self.edit(value, merge_key=("top_bar", field))

    @Slot(str, str, str, "QVariant", result=bool)
    def editScreenLayout(self, screen, item, field, selected):
        if screen not in {row["id"] for row in self._top_bar_screens()}:
            return False
        value = copy.deepcopy(self._draft)
        layouts = value["top_bar"].setdefault("screen_layouts", {})
        spec = layouts.get(screen)
        if field == "enabled" and type(selected) is bool:
            if selected:
                layouts.setdefault(screen, screen_defaults(value))
            else:
                layouts.pop(screen, None)
        elif spec is None:
            return False
        elif field in ("height", "spacing", "glass_transparency"):
            if type(selected) is float and selected.is_integer():
                selected = int(selected)
            spec[field] = selected
        else:
            entries = spec["entries"]
            entry = next((row for row in entries if row["id"] == item), None)
            if entry is None:
                return False
            if field in ("visible", "placement"):
                entry[field] = selected
            elif field == "width_dip" and selected == "inherit":
                entry.pop("width_dip", None)
            elif field == "move" and selected in (-1, 1):
                index = entries.index(entry)
                after = index + int(selected)
                if not 0 <= after < len(entries):
                    return False
                entries.insert(after, entries.pop(index))
            else:
                return False
        merge = ("screen", screen, field) if field in ("spacing", "glass_transparency") else None
        return self.edit(value, merge_key=merge)

    @Slot(str, bool, result=bool)
    def setTopBarScreenSelected(self, identifier, selected):
        """One checkbox edit; only native inventory IDs or stored offline IDs."""
        if identifier not in {row["id"] for row in self._top_bar_screens()}:
            return False
        current = self._draft["top_bar"]["screens"]
        identifiers = [screen for screen in current if screen != identifier]
        if selected:
            identifiers = list(current) if identifier in current else [*current, identifier]
        if identifiers == current:
            return True
        value = copy.deepcopy(self._draft)
        value["top_bar"]["screens"] = identifiers
        return self.edit(value)

    @Slot(str, "QVariant")
    def changeTopBarAppearance(self, field, selected):
        if field not in ("follow_global", "skin", "glass_transparency", "design"):
            return
        value = copy.deepcopy(self._draft)
        appearance = value["top_bar"]["appearance"]
        if field != "design" and (field != "follow_global" or selected is False):
            if appearance["follow_global"]:
                # The first local edit starts from what the user currently sees.
                appearance.update(
                    skin=value["skin"] if value["skin"] != "minimal" else "glass",
                    glass_transparency=value["glass_transparency"],
                )
            if field != "follow_global":
                appearance["follow_global"] = False
        appearance[field] = selected
        self.edit(value, merge_key=("top_bar_appearance", field))

    @Slot(str, str, float)
    def changeTopBarEffect(self, identifier, field, selected):
        if field not in ("effect_intensity", "effect_speed"):
            return
        value = copy.deepcopy(self._draft)
        item = next((row for row in value["top_bar"]["items"]
                     if row["id"] == identifier), None)
        if item is None:
            return
        item["prefs"][field] = selected
        self.edit(value, merge_key=("top_bar_effect", identifier, field))

    @Slot(str, result=bool)
    def applyTopBarPreset(self, name):
        if name not in ("compact", "balanced", "graphs"):
            return False
        value = copy.deepcopy(self._draft)
        for item in value["top_bar"]["items"]:
            metric = item["metric"]
            style = (
                "icon_value" if name == "compact" else
                "graph" if name == "graphs" else
                "duplex" if paired_channels(metric) else
                "ring_value" if metric == "battery_percent" else "stacked"
            )
            item["prefs"]["style"] = style
        value["top_bar"]["spacing"] = 4 if name == "compact" else 8
        return self.edit(value)

    def _commit_top_bar(self, enabled=None):
        """Save just the bar; never submit another editor's pending work."""
        if enabled is None and self._replacement_backup is not None:
            self.set_status("请应用或取消全部设置预览")
            return False
        try:
            value = copy.deepcopy(self._saved)
            if enabled is not None:
                value["top_bar"]["enabled"] = bool(enabled)
            else:
                value["top_bar"] = copy.deepcopy(self._draft["top_bar"])
            value = validate(value)
            save(value)
        except Exception:
            logging.exception("Top bar settings commit failed")
            self.set_status("未能保存，请重试", error=True)
            self.savedChanged.emit()  # Reset a clicked switch to the saved state.
            return False
        self._saved = value
        if enabled is not None:
            self._draft["top_bar"]["enabled"] = bool(enabled)
        else:
            self._draft["top_bar"] = copy.deepcopy(value["top_bar"])
        self._rebase_bar_history(enabled_only=enabled is not None)
        self.savedChanged.emit()
        self.draftChanged.emit()
        self.topBarApplyRequested.emit()
        self._applied_status("顶部栏设置已应用")
        return True

    @Slot(bool, result=bool)
    def setTopBarEnabled(self, enabled):
        return self._commit_top_bar(bool(enabled))

    @Slot(result=bool)
    def applyTopBar(self):
        return self._commit_top_bar()

    @Slot(result=bool)
    def revertTopBarDraft(self):
        """Discard the bar branch only, keeping other editors and their history."""
        if self._replacement_backup is not None:
            self.set_status("请应用或取消全部设置预览")
            return False
        if self._draft["top_bar"] == self._saved["top_bar"]:
            return False
        self._draft["top_bar"] = copy.deepcopy(self._saved["top_bar"])
        self._rebase_bar_history()
        self.draftChanged.emit()
        self.set_status("顶部栏修改已撤销")
        return True

    def _applied_status(self, message):
        status = self._top_bar_status
        if self._saved["top_bar"]["enabled"] and status.get("state") in (
            "error", "failed", "unavailable", "partial", "missing_screen", "unsupported"
        ):
            self.set_status(status.get("reason") or status.get("detail") or "顶部栏暂时无法显示")
        else:
            self.set_status(message)

    @Slot(str, result=bool)
    def addTopBarMetric(self, metric):
        value = copy.deepcopy(self._draft)
        if len(value["top_bar"]["items"]) >= 64:
            self.set_status("顶部栏最多添加 64 项指标")
            return False
        prefs = {"sensor_bindings": {}}
        if metric in self._discovered_ids:
            row = self._external_rows.get(self._discovered_ids[metric])
            if row is None:
                return False
            metric = EXTERNAL_SLOTS[0]
            prefs["sensor_bindings"][metric] = self._binding_for(row)
        elif metric not in METRICS or metric in EXTERNAL_SLOTS:
            return False
        value["top_bar"]["items"].append(
            dict(id="b_" + uuid.uuid4().hex, metric=metric, prefs=prefs)
        )
        return self.edit(value)

    @Slot(str)
    def removeTopBarMetric(self, identifier):
        value = copy.deepcopy(self._draft)
        value["top_bar"]["items"] = [
            item for item in value["top_bar"]["items"] if item["id"] != identifier
        ]
        self.edit(value)

    @Slot(str, int)
    def moveTopBarMetric(self, identifier, delta):
        value = copy.deepcopy(self._draft)
        items = value["top_bar"]["items"]
        index = next((i for i, item in enumerate(items) if item["id"] == identifier), -1)
        if index < 0 or delta not in (-1, 1) or not 0 <= index + delta < len(items):
            return
        items[index], items[index + delta] = items[index + delta], items[index]
        self.edit(value)

    @Slot(str, str, str, result=bool)
    def placeTopBarMetric(self, identifier, before_identifier, placement):
        """One constrained drop transaction; row IDs remain stable."""
        if placement not in ("left", "right") or identifier == before_identifier:
            return False
        value = copy.deepcopy(self._draft)
        items = value["top_bar"]["items"]
        item = next((row for row in items if row["id"] == identifier), None)
        before = next((row for row in items if row["id"] == before_identifier), None)
        if item is None or (before_identifier and (before is None or before["prefs"].get("placement", "right") != placement)):
            return False
        items.remove(item)
        item["prefs"]["placement"] = placement
        if before is not None:
            items.insert(items.index(before), item)
        else:
            index = max((i for i, row in enumerate(items) if row["prefs"].get("placement", "right") == placement), default=len(items)-1)
            items.insert(index+1, item)
        return self.edit(value)

    @Slot(str, str, str, result=bool)
    def placeLiveTopBarMetric(self, identifier, before_identifier, placement, screen=None):
        """Direct bar dragging commits only its order, preserving other editors."""
        if self._draft["top_bar"] != self._saved["top_bar"]:
            self.set_status("请先应用顶部栏的修改，再拖动实时顶部栏。")
            return False
        if placement not in ("left", "right") or identifier == before_identifier:
            return False
        value = copy.deepcopy(self._saved)
        bar = value["top_bar"]
        layout = bar.get("screen_layouts", {}).get(screen)
        if screen is not None and layout is None:
            return False
        items = layout["entries"] if layout else bar["items"]

        def prefs(row):
            return row if layout else row["prefs"]

        def locate(key):
            return next((row for row in items if row["id"] == key and row.get("visible", True)), None)

        item, before = locate(identifier), locate(before_identifier)
        if item is None or (before_identifier and (before is None or prefs(before)["placement"] != placement)):
            return False
        items.remove(item)
        prefs(item)["placement"] = placement
        if before is not None:
            items.insert(items.index(before), item)
        else:
            index = max((i for i, row in enumerate(items) if prefs(row)["placement"] == placement),
                        default=len(items) - 1)
            items.insert(index + 1, item)
        return self._save_live_bar(value)

    @Slot(str, int, result=bool)
    def setTopBarWidth(self, identifier, width):
        if not valid_width(width):
            return False
        value = copy.deepcopy(self._draft)
        item = next((row for row in value["top_bar"]["items"] if row["id"] == identifier), None)
        if item is None:
            return False
        if width:
            item["prefs"]["width_dip"] = width
        else:
            item["prefs"].pop("width_dip", None)
        return self.edit(value, merge_key=("bar_width", identifier))

    def resizeLiveTopBarMetric(self, identifier, width, screen=None):
        if self._draft["top_bar"] != self._saved["top_bar"]:
            self.set_status("请先应用顶部栏的修改，再拖动实时顶部栏。")
            return False
        if not valid_width(width):
            return False
        value = copy.deepcopy(self._saved)
        bar = value["top_bar"]
        layout = bar.get("screen_layouts", {}).get(screen)
        if screen is not None and not layout:
            return False
        items = layout["entries"] if layout else bar["items"]
        item = next((row for row in items if row["id"] == identifier and row.get("visible", True)), None)
        if item is None:
            return False
        if layout:
            item["width_dip"] = width
        elif width:
            item["prefs"]["width_dip"] = width
        else:
            item["prefs"].pop("width_dip", None)
        return value == self._saved or self._save_live_bar(value)

    def _save_live_bar(self, value):
        try:
            value = validate(value)
            save(value)
        except Exception:
            logging.exception("Live top bar layout commit failed")
            self.set_status("未能保存，请重试", error=True)
            return False
        self._saved = value
        self._draft["top_bar"] = copy.deepcopy(value["top_bar"])
        self._rebase_bar_history()
        self.savedChanged.emit()
        self.draftChanged.emit()
        self.topBarApplyRequested.emit()
        return True

    @Slot(str, str, str)
    def changeTopBarItem(self, identifier, field, selected):
        if field not in (
            "precision",
            "temperature_unit",
            "network_unit",
            "gpu_target",
            "network_target",
            "disk_target",
            "volume_target",
            "storage_target",
            "placement",
            "style",
            "icon_effect",
        ):
            return
        value = copy.deepcopy(self._draft)
        item = next((item for item in value["top_bar"]["items"] if item["id"] == identifier), None)
        if item is not None:
            item["prefs"][field] = selected
            self.edit(value)

    @Slot(str, str, bool, result=bool)
    def setIconMotion(self, identifier, metric, enabled):
        value = copy.deepcopy(self._draft)
        row = next((r for r in value["top_bar"]["items"] if r["id"] == identifier), None)
        if row is None:
            return False
        prefs = row["prefs"]
        choices = prefs.get("metrics", [row["metric"]])
        if prefs.get("style") in ("duplex", "duplex_inline"):
            choices = [key for key, _ in paired_channels(row["metric"])]
        if metric not in choices:
            return False
        paused = set(prefs.get("paused_icons", ()))
        if enabled:
            paused.discard(metric)
        else:
            paused.add(metric)
        if paused:
            prefs["paused_icons"] = sorted(paused)
        else:
            prefs.pop("paused_icons", None)
        return self.edit(value)

    @Slot(str, 'QVariantList', result=bool)
    def setTopBarGroupMetrics(self, identifier, metrics):
        value = copy.deepcopy(self._draft)
        item = next((row for row in value['top_bar']['items'] if row['id'] == identifier), None)
        if item is None:
            return False
        try:
            selected = validate_group_metrics(item['metric'], metrics)
        except ValueError as error:
            self.set_status(str(error))
            return False
        prefs = item['prefs']
        if "paused_icons" in prefs:
            retained = set(selected) | {key for key, _ in paired_channels(item["metric"])}
            paused = sorted(retained.intersection(prefs.pop("paused_icons")))
            if paused:
                prefs["paused_icons"] = paused
        if len(selected) == 1:
            prefs.pop('metrics', None)
        else:
            prefs['metrics'] = selected
            if (prefs.get('style') in ('duplex', 'duplex_inline')
                    or prefs.get('style') in ('bar_value', 'ring_value') and any(
                        not can_gauge(METRICS[metric]) for metric in selected)):
                prefs['style'] = 'icon_value'
        if value == self._draft:
            return True
        return self.edit(value)

    def _cpu_detail_context(self, data, prefs, language, stale):
        """Current logical CPU readings, never inferred physical-core telemetry."""
        source, api = "Windows / psutil", sensors.CPU_LOGICAL_API
        status = data.get("cpu_per_core_status", {})
        status = status if isinstance(status, dict) else {}
        timestamp = data.get("cpu_per_core_timestamp", data.get("time"))
        frame_stale = stale
        stale = stale or not numeric(timestamp) or not 0 <= time.time() - timestamp < 35
        values = sensors.logical_processor_values(data.get("cpu_per_core"))
        observed = len(values)
        raw_state = status.get("state", "available" if values else "invalid_data")
        reasons = {
            "query_failed": "逻辑处理器查询失败，将自动重试。",
            "warming_up": "逻辑处理器采样正在建立基线。",
            "not_requested": "当前未请求处理器采样。",
            "invalid_data": "Windows 未返回逻辑处理器使用率。",
        }
        reason = translate("读数已过期", language) if stale and values else translate(
            reasons.get(raw_state, "Windows 未返回逻辑处理器使用率。") if not values else "", language)
        errors = status.get("error", {})
        errors = errors if isinstance(errors, dict) else {}
        if raw_state == "query_failed":
            reason += " API " + api
            for field, label in (("winerror", "Win32"), ("errno", "errno")):
                if type(errors.get(field)) is int:
                    reason += " · " + label + " " + str(errors[field])
        readable = not stale and raw_state not in reasons
        rows = []
        precision = prefs.get("precision", "auto")
        digits = int(precision) if precision in ("0", "1", "2") else 1
        for index, sample in enumerate(values[:1024]):
            value = sample if readable else None
            row_reason = reason or (translate("本次逻辑处理器读数无效。", language) if value is None else "")
            text = f"{value:.{digits}f}" if value is not None else "—"
            if precision == "auto" and value is not None:
                text = text.rstrip("0").rstrip(".") if "." in text else text
            rows.append(dict(index=index, label="CPU " + str(index), available=value is not None,
                             numeric_value=value, fraction=value / 100 if value is not None else None,
                             value=text + " %" if value is not None else "—", reason=row_reason,
                             source=source, timestamp=timestamp if numeric(timestamp) else None))
        available_count = sum(value is not None for value in values) if readable else 0
        if readable and values:
            state = "available" if available_count == observed else "partial" if available_count else "unavailable"
            if available_count != observed:
                reason = translate("部分逻辑处理器本次没有有效读数。", language)
        else:
            state = "stale" if stale and values else raw_state if raw_state in ("warming_up", "not_requested") else "unavailable"

        def count(value):
            return value if type(value) is int and 0 < value <= sensors.MAX_LOGICAL_PROCESSORS else None

        related = []
        for metric in ("cpu_frequency", "cpu_temp", "cpu_power", "cpu_fan_rpm"):
            value, unit = formatted({} if frame_stale else data, metric, prefs)
            related.append(dict(metric=metric, **metric_names(metric, language),
                                value=value + (" " + unit if value != "—" and unit else ""),
                                available=value != "—", source=reading_source(data, metric, prefs),
                                reason=translate("读数已过期", language) if frame_stale else translate(
                                    unavailable_reason(data, metric, prefs), language) if value == "—" else ""))
        return dict(hardware_name=str(data.get("cpu_name") or ""),
                    physical_cores=count(data.get("cpu_cores")),
                    logical_processors=observed or count(data.get("cpu_threads")),
                    source=source, api=api, state=state, reason=reason,
                    available=available_count > 0, available_count=available_count,
                    timestamp=timestamp if numeric(timestamp) else None,
                    logical_rows=rows, displayed_count=len(rows), truncated=observed > len(rows),
                    related_rows=related)

    def _remember_minute(self, frame):
        # Detail panels share trend frames, keeping only one reference per second.
        stamp, history = frame.get("time"), self._minute_history
        if type(stamp) not in (int, float) or not math.isfinite(stamp):
            history.clear()
            return
        if history and not 0 <= stamp - history[-1]["time"] <= 12:
            history.clear()
        while history and stamp - history[0]["time"] > 60:
            history.popleft()
        if history and int(history[-1]["time"]) == int(stamp):
            history.pop()
        history.append(frame)

    def _history_reader(self, scope, prefs):
        """Read widget or bar samples using a single resolved device and display units."""
        data = self._data
        # A dynamic selector names the current device, not a different
        # device in every historical frame. Freeze its resolved identity
        # for both channels; an absent device remains a real gap.
        alias = {"networks": ("network_target", "auto", "network_active"),
                 "volumes": ("volume_target", "system", "volume_system")}.get(scope)
        dynamic_history = alias and (prefs.get(alias[0]) or alias[1]) == alias[1]
        history_identity = data.get(alias[2]) if dynamic_history else None

        def history_value(sample, key):
            if dynamic_history:
                if isinstance(history_identity, str) and history_identity:
                    if scope in sample:
                        raw = sample[scope].get(history_identity, {}).get(key)
                        # Read the exact table entry even if a device is
                        # literally named 'auto' or 'system'. The selector
                        # tokens must not re-resolve in this older frame.
                        return display_value({key: raw}, key, prefs)[0]
                    # Legacy flat frames are usable only with the same
                    # recorded identity; never fill a missing table entry.
                    return (display_value(sample, key, prefs)[0]
                            if sample.get(alias[2]) == history_identity else None)
                if scope in data or alias[2] in data or scope in sample or alias[2] in sample:
                    return None
            return display_value(sample, key, prefs)[0]

        return history_value

    def _top_bar_rows(self, config, *, detail_id=None, include_related=True,
                      include_groups=True, force_history=False):
        data = self._data
        stale = bool(data) and not 0 <= time.time() - data.get("time", 0) < 35
        result = []
        language = config["language"]
        minute = (detail_id is not None or force_history) and bool(self._minute_history)
        samples = list(self._minute_history if minute else self._history)
        sample_times = [sample.get('time') for sample in samples]

        for item in config["top_bar"]["items"]:
            if detail_id is not None and item["id"] != detail_id:
                continue
            metric, prefs = item["metric"], item["prefs"]
            meta = metric_info(metric, prefs)
            value, unit = formatted({} if stale else data, metric, prefs)
            number, _display_unit, digits = display_value({} if stale else data, metric, prefs)
            binding = sensor_binding(metric, prefs)
            scope = meta.get("scope")
            target = prefs.get(SCOPE_FIELDS.get(scope)) or (
                {
                    "gpus": "0",
                    "storages": "0",
                    "networks": data.get("network_active", ""),
                    "disks": "all",
                    "volumes": "system",
                }.get(scope)
            )
            if scope == "networks" and target == "auto":
                target = data.get("network_active", "auto")
            if scope == "volumes" and target == "system":
                target = data.get("volume_system", "system")
            history_value = self._history_reader(scope, prefs)
            device = data.get(scope, {}).get(target, {})
            hardware_name = (
                binding["hardware_name"]
                if binding
                else device.get("label", str(target or ""))
                if scope
                else ""
            )
            if not binding and meta['source'] == 'cpu' and data.get('cpu_name'):
                hardware_name = str(data['cpu_name'])
            if not binding and scope == 'gpus' and target in ('0', 0, None) and not device.get('label'):
                hardware_name = str(data.get('gpu_name') or hardware_name)
            if scope == "disks" and target == "all":
                hardware_name = translate("所有物理磁盘", language)
            source = reading_source(data, metric, prefs)
            display_stale = False
            last_value_age = None
            provider_name = {
                "cpu": "asus", "cooling": "asus", "gpu": "nvml", "battery": "battery",
                "network": "network", "disk": "disk", "volumes": "volumes",
            }.get(meta.get("source"))
            provider_state = data.get("provider_status", {}).get(provider_name, {}).get("state")
            retry_state = data.get("cpu_power_state") if metric == "cpu_power" else provider_state
            if (not stale and value == "—"
                    and retry_state in ("retrying", "waiting_retry", "warming_up", "query_failed")):
                for previous in reversed(samples):
                    candidate = history_value(previous, metric)
                    if not numeric(candidate):
                        continue
                    observed = previous.get("metric_timestamps", {}).get(metric)
                    observed = observed if numeric(observed) else previous.get("time")
                    if not numeric(observed):
                        continue
                    age = max(0.0, time.time() - observed)
                    if age > 15:
                        break
                    number = candidate
                    value = f"{candidate:.{digits}f}"
                    display_stale = True
                    last_value_age = age
                    source = reading_source(previous, metric, prefs)
                    break
            reason = (
                translate("读数已过期", language)
                if stale
                else (f"Temporary retry; showing the last reading from {last_value_age:.0f} s ago."
                      if language == "en" else f"临时重试，显示 {last_value_age:.0f} 秒前的上次读数。")
                if display_stale
                else unavailable_reason(data, metric, prefs)
                if value == "—"
                else ""
            )
            related = []
            family, group_label, related_metrics = detail_profile(metric)
            for other in related_metrics if detail_id is not None and include_related else ():
                val, other_unit = formatted({} if stale else data, other, prefs)
                related.append(
                    dict(
                        metric=other,
                        **metric_names(other, language, prefs, other_unit),
                        value=val + (" " + other_unit if val != "—" and other_unit else ""),
                        available=val != "—",
                        source=reading_source(data, other, prefs),
                        reason=translate("读数已过期", language)
                        if stale
                        else unavailable_reason(data, other, prefs)
                        if val == "—"
                        else "",
                    )
                )
            if family == 'cooling' and detail_id is not None and include_related:
                related.extend(cooling_noise_rows(dict(data, external_sensors=self._external_rows), stale=stale))
            channels = paired_channels(metric)
            icon_effect = prefs.get('icon_effect', 'off')
            effect_intensity = prefs.get('effect_intensity', 0.5)
            effect_speed = prefs.get('effect_speed', 1.0)
            def effect_for(key):
                if icon_effect == 'off' or stale:
                    return None
                canonical = dict(prefs, temperature_unit='C', network_unit='MBps')
                activity, activity_unit, _ = display_value(data, key, canonical)
                if numeric(activity) and activity < 0:
                    if activity_unit == '°C':
                        return 0.0
                    signed = activity_unit in ('V', 'A') or key == 'battery_watts'
                    signed = signed or (key in EXTERNAL_SLOTS and activity_unit == 'W')
                    if not signed:
                        return None
                return effect_strength(activity, metric_info(key, prefs).get('maximum'))
            paired = []
            for other, direction in channels:
                val, other_unit = formatted({} if stale else data, other, prefs)
                channel = dict(metric=other, direction=direction,
                    **metric_names(other, language, prefs, other_unit), number_text=val,
                    unit_text=other_unit if val != '—' else '',
                    unit=other_unit,
                    value=val + (' ' + other_unit if val != '—' and other_unit else ''),
                    available=val != '—', numeric_value=display_value({} if stale else data, other, prefs)[0],
                    source=reading_source(data, other, prefs),
                    reason=translate('读数已过期', language) if stale else unavailable_reason(data, other, prefs) if val == '—' else '',
                    history=[history_value(sample, other) for sample in samples]
                        if detail_id is not None and include_related else [],
                    history_times=sample_times if detail_id is not None and include_related else [])
                channel.update(icon_effect=icon_effect, effect_level=effect_for(other),
                               effect_intensity=effect_intensity, effect_speed=effect_speed,
                               hardware_state=hardware_feedback(data, other, prefs, stale=stale))
                paired.append(present_metric(channel, detail=minute))
            paired = align_pair_trends(paired)
            capacity_summary = {}
            capacity_fields = {
                'memory': ('ram_used_gb', 'ram_total_gb'),
                'gpu': ('vram_gb', 'vram_total_gb'),
                'volume': ('disk_used_gb', 'disk_total_gb'),
            }.get(family)
            if capacity_fields and detail_id is not None and include_related:
                used_key, total_key = capacity_fields
                used, _, _ = display_value({} if stale else data, used_key, prefs)
                total, _, _ = display_value({} if stale else data, total_key, prefs)
                if numeric(used) and numeric(total) and 0 <= used <= total and total > 0:
                    used_text, used_unit = formatted(data, used_key, prefs)
                    total_text, total_unit = formatted(data, total_key, prefs)
                    capacity_summary = dict(label=display_label(used_key, language, prefs),
                        used_text=used_text+' '+used_unit, total_text=total_text+' '+total_unit,
                        fraction=used/total)
            include_history = force_history or detail_id is not None or prefs.get('style') in ('trend_value', 'graph')
            names = metric_names(metric, language, prefs, unit)
            result.append(
                dict(
                    id=item["id"],
                    metric=metric,
                    **names,
                    bar_label=label_options(metric, names["label"], language)[-1],
                    value=value + (" " + unit if value != "—" and unit else ""),
                    number_text=value,
                    unit_text=unit if value != "—" else "",
                    number_reserve=("100" + ("." + "0" * digits if digits else "")
                                    if unit == "%" else "999.9"),
                    unit=unit,
                    available=value != "—",
                    current_available=not stale and not display_stale and value != "—",
                    display_stale=display_stale,
                    last_value_age_seconds=last_value_age,
                    numeric_value=number,
                    icon_effect=icon_effect,
                    effect_level=effect_for(metric),
                    effect_intensity=effect_intensity,
                    effect_speed=effect_speed,
                    hardware_state=hardware_feedback(data, metric, prefs, stale=stale),
                    source=source,
                    reason=reason,
                    hardware_name=hardware_name,
                    family=family,
                    group_label=translate(group_label, language),
                    gauge_supported=can_gauge(meta),
                    pair_supported=bool(channels),
                    history_recordable=(metric in DEFAULT_METRICS or meta.get("scope") in ("gpus", "networks", "storages")
                                        or (meta.get("scope") == "disks" and prefs.get("disk_target", "all") != "all")),
                    paired_rows=paired,
                    history_samples=len(samples),
                    history_times=sample_times if include_history else [],
                    capacity_summary=capacity_summary,
                    related=related,
                    history=[
                        history_value(sample, metric)
                        for sample in (samples if include_history else ())
                    ],
                )
            )
            if family == 'cpu' and detail_id is not None and include_related:
                result[-1]['cpu_context'] = self._cpu_detail_context(data, prefs, language, stale)
        preferences = {item["id"]: item["prefs"] for item in config["top_bar"]["items"]}
        rows = [present_metric(row, preferences[row['id']], detail=minute) for row in result]
        # Never overwrite the chosen effect, intensity or tempo when temporarily muted.
        mode = config["top_bar"].get("motion_mode", "custom")
        for row in rows:
            paused = preferences[row["id"]].get("paused_icons", ())
            if mode != "custom" or paused:
                row["motion_paused"] = (row["metric"] in paused or mode == "static"
                                        or mode == "fan" and row.get("icon") != "fan")
                for channel in row["paired_rows"]:
                    channel["motion_paused"] = mode != "custom" or channel["metric"] in paused
        if not include_groups:
            return rows
        group_options = {}
        for row in rows:
            prefs = preferences[row['id']]
            if prefs.get("width_dip"):
                row["width_dip"] = prefs["width_dip"]
            selected = prefs.get('metrics', [row['metric']])
            candidates = group_channels(row['metric'])
            if candidates not in group_options:
                group_options[candidates] = [dict(metric=metric, **metric_names(metric, language, prefs))
                                             for metric in candidates]
            row.update(
                grouped=len(selected) > 1,
                group_supported=bool(candidates),
                group_metrics=list(selected),
                group_options=group_options[candidates],
                group_rows=[],
            )
            if len(selected) > 1:
                child_prefs = {key: value for key, value in prefs.items() if key != 'metrics'}
                child_items = [dict(id=row['id'] + '_group_' + str(index), metric=metric,
                                    prefs=child_prefs)
                               for index, metric in enumerate(selected)]
                child_config = dict(config, top_bar=dict(config['top_bar'], items=child_items))
                children = self._top_bar_rows(
                    child_config, include_related=False, include_groups=False,
                    force_history=detail_id is not None,
                )
                row['group_rows'] = children
                row['group_value'] = ' · '.join(child['value'] for child in children)
                row['group_available'] = any(child['available'] for child in children)
        return rows

    @Slot(result="QVariantList")
    def topBarRows(self):
        return self._top_bar_rows(self._saved)

    @Slot(result="QVariantList")
    def topBarDraftRows(self):
        return self._top_bar_rows(self._draft)

    @Slot(str, result="QVariantMap")
    def topBarStylePreviewRow(self, identifier):
        """Only the selected draft item's real history, without related rows.

        Style candidates may show trends before the user chooses that style;
        the normal bar row list retains its cheap, on-demand history contract.
        """
        if type(identifier) is not str or not identifier:
            return {}
        rows = self._top_bar_rows(self._draft, detail_id=identifier, include_related=False)
        return rows[0] if rows else {}

    @Slot(str, result="QVariantMap")
    def topBarDetailRow(self, identifier):
        rows = self._top_bar_rows(self._saved, detail_id=identifier)
        return rows[0] if rows else {}

    processUsageRevision = Property(int, lambda self: self._process_usage_revision,
                                    notify=processUsageChanged)

    def _sync_process_requests(self):
        targets = {key: value for key, value in self._process_requests.items()
                   if self._process_sampling_enabled and not self._memory_pressure.is_set()
                   and value['kind'] in process_usage.KINDS}
        if targets and self._process_monitor is None:
            self._process_monitor = process_usage.ProcessUsageMonitor(self._processUsageReady.emit)
        if self._process_monitor is not None:
            self._process_generation = self._process_monitor.set_targets(targets)
        self._process_usage_revision += 1
        self.processUsageChanged.emit()

    @Slot(str, str, result=str)
    def beginProcessUsage(self, metric, hardware_name):
        if self.stop.is_set() or len(self._process_requests) >= 16:
            return ''
        token = uuid.uuid4().hex
        self._process_requests[token] = dict(kind=process_usage.resource_kind(metric),
                                             metric=metric, hardware_name=hardware_name)
        self._sync_process_requests()
        return token

    @Slot(str, str, str)
    def updateProcessUsage(self, token, metric, hardware_name):
        if token not in self._process_requests or self.stop.is_set():
            return
        target = dict(kind=process_usage.resource_kind(metric), metric=metric, hardware_name=hardware_name)
        if target != self._process_requests[token]:
            self._process_requests[token] = target
            self._process_results.pop(token, None)
            self._sync_process_requests()

    @Slot(str)
    def endProcessUsage(self, token):
        if token in self._process_requests:
            self._process_requests.pop(token)
            self._process_results.pop(token, None)
            self._sync_process_requests()

    @Slot(int, object)
    def _receive_process_usage(self, generation, results):
        if self.stop.is_set() or generation != self._process_generation:
            return
        self._process_results = {key: value for key, value in results.items()
                                 if key in self._process_requests
                                 and value.get('kind') == self._process_requests[key]['kind']}
        self._process_usage_revision += 1
        self.processUsageChanged.emit()

    @Slot(str, result='QVariantMap')
    def processUsage(self, token):
        if token not in self._process_requests or self.stop.is_set():
            return {}
        target = self._process_requests[token]
        kind, metric = target['kind'], target['metric']
        raw = self._process_results.get(token, process_usage.empty_report(kind))
        state, rows = raw['state'], raw.get('rows', [])
        reason_code, reason = raw.get('reason_code', ''), ''
        captions = {'cpu': 'CPU 使用率', 'memory': '内存工作集', 'gpu': 'GPU 使用率', 'vram': '专用显存'}
        if self._memory_pressure.is_set():
            state, reason_code, rows = 'closed', 'low_memory', []
        elif not kind:
            state, reason_code, rows = 'unavailable', 'not_attributable', []
            reason = ('当前未启用按软件统计网速的网络事件跟踪。' if metric.startswith('net_') else
                      '进程 I/O 包含网络等设备，不能可靠归因到所选物理磁盘。' if metric.startswith(('disk_', 'storage_')) else
                      '此指标没有可按软件拆分的使用率。')
        elif state not in ('warming_up', 'unavailable', 'closed') and (
                not numeric(raw.get('timestamp')) or not 0 <= time.time()-raw['timestamp'] < 8):
            state, reason_code, rows = 'stale', 'stale', []
        reasons = {'warming_up': '正在采样软件占用…', 'idle': '本轮未观察到明显的软件占用。',
                   'stale': '软件占用读数已过期，正在重新采样。', 'closed': '软件占用采集已停止。'}
        reason = reason or reasons.get(state, '')
        if reason_code == 'adapter_identity':
            reason = '无法将所选显卡与 Windows 适配器唯一对应，不会使用另一块显卡的数据。'
        elif reason_code == 'query_failed':
            reason = 'Windows 未返回可用的软件占用读数。'
        denied = raw.get('denied_count', 0)
        coverage = []
        if denied:
            coverage.append(self.tr('部分受保护进程不可读')+f' · {denied}')
        unidentified = raw.get('unidentified_count', 0)
        if unidentified:
            coverage.append(self.tr('部分进程未返回可识别名称')+f' · {unidentified}')
        note = ('按整机 CPU 使用率排序；不代表软件的温度或功耗占比。' if kind == 'cpu' else
                '工作集包含共享内存，同名进程合并后可能重复计入共享页。' if kind == 'memory' else
                '同一软件按最忙的 GPU 引擎排序；不同引擎的占比不相加。' if kind == 'gpu' else
                '专用显存包含进程间共享分配，不能将各软件数值相加作为显卡总量。' if kind == 'vram' else '')
        language = self._saved['language']
        projected = []
        for row in rows[:5]:
            value = row.get('value')
            if not numeric(value) or value <= 0:
                continue
            if kind in ('memory', 'vram'):
                size, unit = (value/2**30, 'GiB') if value >= 2**30 else (value/2**20, 'MiB')
                value_text = (f'{size:.1f}'.rstrip('0').rstrip('.'))+' '+unit
            else:
                value_text = f'{value:.1f}'.rstrip('0').rstrip('.')+' %'
            projected.append(dict(row, value_text=value_text))
        error = raw.get('error', {})
        technical = ' · '.join(str(error[field]) for field in ('api', 'code', 'winerror', 'errno')
                                if error.get(field) is not None)
        return dict(raw, state=state, reason_code=reason_code, rows=projected,
                    title=translate('占用最多的软件', language),
                    caption=translate(captions.get(kind, '软件占用'), language),
                    reason=translate(reason, language), note=translate(note, language),
                    technical=technical,
                    coverage=' · '.join(coverage))

    @Slot()
    def _emit_reading(self):
        self._reading_notify_timer.stop()
        self._reading_notify_at = time.monotonic()
        self.dataChanged.emit()

    def _notify_reading(self):
        """Keep every sample/history entry; paint the latest at most ~30 Hz.

        Sampling at 10 ms is useful for recording, but rebuilding QVariant maps
        and QML bindings at 100 Hz competes with pointer/animation events.
        Ordinary slower sampling and the first/recovery sample remain immediate.
        """
        elapsed = time.monotonic() - self._reading_notify_at
        if elapsed < 0 or elapsed >= .033 or QCoreApplication.instance() is None:
            self._emit_reading()
        elif not self._reading_notify_timer.isActive():
            self._reading_notify_timer.start(max(1, math.ceil((.033 - elapsed) * 1000)))

    screenChoices = Property(
        "QVariantList",
        lambda self: (
            [dict(id="", label=self.tr("主显示器"))]
            + [dict(id=s["id"], label=s.get("label", s["id"])) for s in self._preview_screens]
        ),
        notify=previewChanged,
    )
    topBarScreenChoices = Property(
        "QVariantList", lambda self: self._top_bar_screens(), notify=previewChanged
    )

    @Slot(str, result="QVariantList")
    def widgetDisplays(self, key):
        prefs = self._draft["widgets"].get(key)
        if not prefs:
            return []
        screens = distinguish_screens([s for s in self._preview_screens if "id" in s])
        target = prefs.get("screen_target")
        rows = []
        for index, screen in enumerate(screens, 1):
            identifier = screen["id"]
            if not identifier:
                continue
            number = self.tr("显示器 %1").replace("%1", str(index))
            label = screen.get("label") or number
            primary = bool(screen.get("primary"))
            # Resolve the same aliases as the placement planner, including
            # an older name saved before a second identical display arrived.
            matches = target and target in (identifier, screen.get("native_id"), screen.get("legacy_id"))
            rows.append(dict(
                id=identifier, target=screen.get("native_id") or identifier,
                label=number, modelName=label, primary=primary,
                portrait=screen.get("width", 1) < screen.get("height", 1),
                selected=bool(matches), disconnected=False,
            ))
        if target:
            chosen = next((r for r in rows if r["id"] == target), None)
            if chosen is None:
                chosen = next((r for r in rows if r["selected"]), None)
            if chosen is None:
                rows.append(dict(
                    id=target, label=self.tr("未连接显示器"), modelName=target,
                    primary=False, portrait=False, selected=True, disconnected=True,
                ))
            else:
                for row in rows:
                    row["selected"] = row is chosen
        return rows

    @Slot(str, str, str, result=bool)
    def setWidgetDisplay(self, key, mode, target):
        if key not in self._draft["widgets"] or mode not in ("auto", "primary", "selected", "all"):
            return False
        if mode == "selected":
            # A single connected display may have the very same model
            # name as a second one that will be reconnected later.
            row = next(
                (r for r in self.widgetDisplays(key) if r["id"] == target and not r["disconnected"]),
                None,
            )
            if row is None:
                return False
            target = row["target"]
        elif target:
            return False
        candidate = copy.deepcopy(self._draft)
        candidate["widgets"][key].update(screen_mode=mode, screen_target=target)
        return self.edit(candidate)

    def _top_bar_screens(self):
        rows = [
            dict(id=s["native_id"], label=s.get("label", s["native_id"]),
                 primary=bool(s.get("primary")), disconnected=False)
            for s in self._preview_screens
            if s.get("native_id")
        ]
        labels = [row["label"] for row in rows]
        for row in rows:
            if labels.count(row["label"]) > 1:
                row["label"] += " · " + row["id"]
        present = {row["id"] for row in rows}
        rows.extend(
            dict(id=identifier, label=identifier + " · " + self.tr("未连接"),
                 primary=False, disconnected=True)
            for identifier in dict.fromkeys([*self._draft["top_bar"]["screens"],
                                             *self._draft["top_bar"].get("screen_layouts", {})])
            if identifier not in present
        )
        return rows

    def preview_windows(self):
        specs = windows(self._draft)
        if self._preview_screens:
            try:
                specs, _ = desktop_plan(self._draft, self._preview_screens, self._preview_positions)
            except (LayoutCapacityError, ResponsiveLayoutError):
                pass
        elif self._preview_area:
            try:
                specs, _ = grid_plan(
                    specs,
                    *self._preview_area,
                    self._draft["layout"],
                    gap=self._draft["magnet_gap"] if self._draft["magnet_enabled"] else 10,
                )
            except LayoutCapacityError:
                pass  # Keep a readable editable preview; applying is blocked below.
        return specs

    def layout_error(self, config, rearrange=False):
        if (not self._preview_area and not self._preview_screens) or not config["visible"]:
            return ""
        try:
            if self._preview_screens:
                desktop_plan(config, self._preview_screens, self._preview_positions, rearrange)
            else:
                grid_plan(
                    windows(config),
                    *self._preview_area,
                    config["layout"],
                    gap=config["magnet_gap"] if config["magnet_enabled"] else 10,
                )
        except (LayoutCapacityError, ResponsiveLayoutError):
            return "桌面空间不足，请减少显示的组件或调整布局。"
        return ""

    previewWindows = Property("QVariantList", preview_windows, notify=previewChanged)

    def set_preview_area(self, width, height):
        area = (width, height)
        if area != self._preview_area:
            self._preview_area = area
            self.previewChanged.emit()

    def set_screen_inventory(self, screens, positions=None):
        if screens != self._preview_screens or positions != self._preview_positions:
            self._preview_screens = copy.deepcopy(screens)
            self._preview_positions = copy.deepcopy(positions or {})
            self.previewChanged.emit()

    def update_preview_position(self, key, x, y):
        # Planning must see a just-dragged window immediately. Notification and
        # disk persistence can remain debounced without delaying this snapshot.
        self._preview_positions[key] = [x, y]

    def set_window_materials(self, value):
        if self._window_materials != value:
            self._window_materials = copy.deepcopy(value)
            self.previewChanged.emit()

    @Slot(str, result="QVariantMap")
    def previewState(self, key):
        for spec in self.preview_windows():
            cell = next((cell for cell in spec["cells"] if cell["key"] == key), None)
            if cell is None:
                continue
            policy = render_policy(self._draft, spec)
            report = self._window_materials.get(spec["id"], {})
            skin = effective_skin(self._draft, key)
            frosted = policy["backdrop"] and (
                report.get("material") == "desktop-acrylic"
                or (report.get("material") == "system-blur" and report.get("blur_configured") is True)
            )
            coating = skin in GLASS_SKINS and self._coating_allowed(report)
            return {
                "width": cell["width"],
                "height": cell["height"],
                "cell_x": cell["x"],
                "cell_y": cell["y"],
                "panel_width": spec["width"],
                "panel_height": spec["height"],
                "panel_skin": policy["panel_skin"],
                "panel_options": policy["panel_options"],
                "card_surfaces": policy["card_surfaces"],
                "skin": skin,
                "frosted": frosted,
                "coating_translucent": coating,
                "blur_configured": bool(report.get("blur_configured", frosted)),
                "status": "无底色"
                if skin == "minimal"
                else (
                    "系统模糊尚未确认。"
                    if coating and frosted
                    else "透明背景，未启用系统模糊。"
                    if coating
                    else "实色底色"
                    if skin in GLASS_SKINS
                    else ""
                ),
                "note": "",
                "compositing_verified": bool(report.get("compositing_verified", False)),
                "layout_warning": self.layout_error(self._draft),
            }
        # Disabled widgets still have an editable preview, without an active HWND.
        prefs = self._draft["widgets"].get(key)
        if not prefs:
            return {}
        config = copy.deepcopy(self._draft)
        config["widgets"][key]["enabled"] = True
        config["widget_order"] = [key]
        config["mode"] = "separate"
        cell = windows(config)[0]["cells"][0]
        skin = effective_skin(config, key)
        return dict(
            width=cell["width"],
            height=cell["height"],
            cell_x=0,
            cell_y=0,
            panel_width=cell["width"],
            panel_height=cell["height"],
            panel_skin=None,
            card_surfaces=True,
            skin=skin,
            frosted=False,
            coating_translucent=skin in GLASS_SKINS and self._coating_allowed(),
            blur_configured=False,
            status="无底色"
            if skin == "minimal"
            else "透明背景，未启用系统模糊。"
            if skin in GLASS_SKINS and self._coating_allowed()
            else "实色底色"
            if skin in GLASS_SKINS
            else "",
            note="",
            compositing_verified=False,
        )

    def _coating_allowed(self, report=None):
        """Alpha coating capability is independent of an Acrylic API result.

        An un-applied/disabled widget still has an editable style specimen.
        Explicit accessibility reports override that default for all specimens.
        """
        if report and "coating_allowed" in report:
            return report["coating_allowed"] is True
        return all(
            material.get("coating_allowed", True) is True
            for material in self._window_materials.values()
        )

    coatingAllowed = Property(bool, lambda self: self._coating_allowed(), notify=previewChanged)

    def _catalog_fingerprint(self):
        return (
            self._draft["language"],
            tuple(
                (
                    key,
                    prefs["kind"],
                    prefs["template"],
                    prefs["title"],
                    prefs["enabled"],
                    tuple(prefs.get("content") or ()),
                    tuple(
                        (slot, tuple(sorted(binding.items())))
                        for slot, binding in sorted(prefs.get("sensor_bindings", {}).items())
                    ),
                )
                for key in self._draft["widget_order"]
                for prefs in [self._draft["widgets"][key]]
            ),
        )

    @Slot()
    def _update_catalog(self):
        state = self._catalog_fingerprint()
        if state != self._catalog_state:
            self._catalog_state = state
            self._catalog_value = None
            self.catalogChanged.emit()

    @Slot()
    def _update_language(self):
        language = self._draft["language"]
        if language != self._notified_language:
            self._notified_language = language
            self.languageChanged.emit()
            self.historyOptionsChanged.emit()
            self.sensorsChanged.emit()

    @Slot()
    def _update_theme(self):
        theme = self._draft["theme"]
        if theme != self._notified_theme:
            self._notified_theme = theme
            self.themeChanged.emit()

    def get_catalog(self):
        if self._catalog_value is None:
            self._catalog_value = self._build_catalog()
        return self._catalog_value

    def _build_catalog(self):
        def tr(value):
            return translate(value, self.language)

        return {
            "categories": choices({k: tr(v) for k, v in CATEGORIES.items()}),
            "templates": [
                dict(
                    id=key,
                    kind=meta["kind"],
                    label=tr(meta["label"]),
                    description=tr(meta["description"]),
                    category=meta.get("category", MODULES[meta["kind"]]["category"]),
                    color=MODULES[meta["kind"]]["color"],
                    content=meta["content"],
                    search=" ".join(
                        (
                            key,
                            meta["label"],
                            tr(meta["label"]),
                            meta["description"],
                            tr(meta["description"]),
                            " ".join(metric_names(item, self.language)["search"]
                                     for item in meta["content"]),
                        )
                    ),
                )
                for key, meta in TEMPLATES.items()
            ],
            "instances": [
                dict(
                    id=key,
                    kind=prefs["kind"],
                    enabled=prefs["enabled"],
                    label=prefs["title"] or tr(TEMPLATES[prefs["template"]]["label"]),
                    subtitle=" · ".join(
                        self.metric_label(item, prefs) for item in (prefs["content"] or [])
                    ),
                    color=MODULES[prefs["kind"]]["color"],
                )
                for key in self._draft["widget_order"]
                for prefs in [self._draft["widgets"][key]]
            ],
            "modules": [
                dict(
                    id=key,
                    label=tr(meta["label"]),
                    subtitle=tr(meta["subtitle"]),
                    color=meta["color"],
                    primary=choices({k: tr(v) for k, v in meta["primary"].items()}),
                    secondary=choices({k: tr(v) for k, v in meta["secondary"].items()}),
                )
                for key, meta in MODULES.items()
            ],
            "metrics": [
                dict(
                    id=key,
                    **metric_names(key, self.language),
                    icon=metric_icon(key),
                    category=meta["category"],
                    unit=meta["unit"],
                    scope=meta["scope"],
                )
                for key, meta in METRICS.items()
                if key not in EXTERNAL_SLOTS
            ],
            "skins": choices({key: tr(value) for key, value in SKINS.items()}),
            "languages": choices(LANGUAGES),
            "presets": [
                dict(id=key, label=tr(meta["label"]), description=tr(meta["description"]))
                for key, meta in CATALOG_INFO.items()
            ],
        }

    catalog = Property("QVariantMap", get_catalog, notify=catalogChanged)

    commitError = Property(str, lambda self: translate(self._commit_error, self.language), notify=statusChanged)

    def set_status(self, value, *, error=False):
        self._status = value
        self._commit_error = value if error else ""
        self.statusChanged.emit()

    def set_material(self, value):
        self._material = value
        self.materialChanged.emit()

    @Slot(str, result=str)
    def tr(self, value):
        return translate(value, self.language)

    def _clear_draft_history(self):
        self._undo_drafts.clear()
        self._redo_drafts.clear()
        self._last_edit_key = None
        self.draftHistoryChanged.emit()

    def _rebase_bar_history(self, *, enabled_only=False):
        """A bar-only save must not erase other editors' undo/redo work."""
        def project(value):
            value = copy.deepcopy(value)
            if enabled_only:
                value["top_bar"]["enabled"] = self._saved["top_bar"]["enabled"]
            else:
                value["top_bar"] = copy.deepcopy(self._saved["top_bar"])
            return value

        def rebase(stack):
            # Both stacks pop from the end. Collapse no-op states introduced by
            # the saved branch, preserving the order of all unrelated edits.
            result, previous = [], self._draft
            for snapshot in reversed(stack):
                candidate = project(snapshot)
                if candidate != previous:
                    result.append(candidate)
                    previous = candidate
            return list(reversed(result))

        self._undo_drafts = rebase(self._undo_drafts)
        self._redo_drafts = rebase(self._redo_drafts)
        self._last_edit_key = None
        self._last_edit_time = 0
        self.draftHistoryChanged.emit()

    def _rebase_scope_history(self, scope):
        def rebase(stack):
            result, previous = [], self._draft
            for snapshot in reversed(stack):
                candidate = merge_scope(snapshot, self._saved, scope)
                if candidate != previous:
                    result.append(candidate)
                    previous = candidate
            return list(reversed(result))
        self._undo_drafts = rebase(self._undo_drafts)
        self._redo_drafts = rebase(self._redo_drafts)
        self._last_edit_key = None
        self._last_edit_time = 0
        self.draftHistoryChanged.emit()

    def _revert_scope(self, scope):
        if self._replacement_backup is not None:
            self.set_status("请应用或取消全部设置预览")
            return False
        if not scope_dirty(self._saved, self._draft, scope):
            return False
        if not self.edit(merge_scope(self._draft, self._saved, scope), record_history=False):
            return False
        self._rebase_scope_history(scope)
        return True

    @Slot(result=bool)
    def revertDesktopDraft(self):
        return self._revert_scope("desktop")

    @Slot(result=bool)
    def revertPreferencesDraft(self):
        return self._revert_scope("preferences")

    def _stage_replacement(self, value):
        previous_backup = self._replacement_backup
        if previous_backup is None:
            self._replacement_backup = dict(
                saved=copy.deepcopy(self._saved), draft=copy.deepcopy(self._draft),
                undo=copy.deepcopy(self._undo_drafts), redo=copy.deepcopy(self._redo_drafts),
                edit_key=self._last_edit_key, edit_time=self._last_edit_time,
            )
        if self.edit(value):
            return True
        self._replacement_backup = previous_backup
        self.draftChanged.emit()
        return False

    @Slot(result=bool)
    def cancelReplacement(self):
        backup = self._replacement_backup
        if backup is None:
            return False
        def rebase(value):
            return rebase_saved_changes(value, backup["saved"], self._saved)
        restored = rebase(backup["draft"])
        self._replacement_backup = None
        if not self.edit(restored, record_history=False):
            self._replacement_backup = backup
            self.draftChanged.emit()
            return False
        self._undo_drafts = [rebase(value) for value in backup["undo"]]
        self._redo_drafts = [rebase(value) for value in backup["redo"]]
        self._last_edit_key = backup["edit_key"]
        self._last_edit_time = backup["edit_time"]
        self.draftHistoryChanged.emit()
        return True

    @Slot(result=bool)
    def undoDraft(self):
        if not self._undo_drafts:
            return False
        target = self._undo_drafts[-1]
        current = copy.deepcopy(self._draft)
        if not self.edit(target, record_history=False):
            return False
        self._undo_drafts.pop()
        self._redo_drafts.append(current)
        self._last_edit_key = None
        self.draftHistoryChanged.emit()
        return True

    @Slot(result=bool)
    def redoDraft(self):
        if not self._redo_drafts:
            return False
        target = self._redo_drafts[-1]
        current = copy.deepcopy(self._draft)
        if not self.edit(target, record_history=False):
            return False
        self._redo_drafts.pop()
        self._undo_drafts.append(current)
        self._last_edit_key = None
        self.draftHistoryChanged.emit()
        return True

    def edit(self, value, *, merge_key=None, record_history=True):
        try:
            # Content mutations in manual mode re-seed the complete layout in
            # one transaction; never leave a new metric overlapping saved cells.
            candidates = value.get("widgets", {}) if isinstance(value, dict) else {}
            for key, prefs in candidates.items() if isinstance(candidates, dict) else ():
                if isinstance(prefs, dict) and prefs.get("layout_mode") == "manual":
                    content = self._content_for(prefs)
                    if set(prefs.get("metric_positions", {})) != set(content):
                        self._seed_manual(value, key)
            value = validate(value)
            windows(value)  # Validate effective readable dimensions before QML.
        except (ValueError, KeyError, TypeError) as error:
            self.set_status(str(error))
            return False
        if record_history and value != self._draft:
            now = time.monotonic()
            merged = (
                merge_key is not None
                and merge_key == self._last_edit_key
                and now - self._last_edit_time < 0.8
                and self._undo_drafts
            )
            if not merged:
                self._undo_drafts.append(copy.deepcopy(self._draft))
                del self._undo_drafts[:-50]
            elif value == self._undo_drafts[-1]:
                self._undo_drafts.pop()
            self._redo_drafts.clear()
            self._last_edit_key, self._last_edit_time = merge_key, now
            self.draftHistoryChanged.emit()
        self._draft = value
        self._refresh_external_values()
        self.draftChanged.emit()
        self.dataChanged.emit()
        self.set_status("设置尚未应用" if self._draft != self._saved else "设置已同步")
        return True

    @Slot(str, "QVariant")
    def change(self, field, value):
        draft = copy.deepcopy(self._draft)
        if field not in draft or field in ("widgets", "version", "widget_order"):
            return
        if (
            field in (
                "size", "opacity", "group_columns", "refresh", "magnet_gap",
                "panel_grain", "panel_transmission",
            )
            and isinstance(value, float)
            and value.is_integer()
        ):
            value = int(value)
        draft[field] = value
        self.edit(draft, merge_key=("global", field))

    @Slot(str, str, "QVariant")
    def changeWidget(self, key, field, value):
        if (
            key not in self._draft["widgets"]
            or field not in self._draft["widgets"][key]
            or field in ("kind", "template")
        ):
            return
        if field == "size" and isinstance(value, float) and value.is_integer():
            value = int(value)
        draft = copy.deepcopy(self._draft)
        draft["widgets"][key][field] = value
        if field == "screen_target":
            draft["widgets"][key]["screen_mode"] = "selected" if value else "auto"
        if field == "screen_mode" and value != "selected":
            draft["widgets"][key]["screen_target"] = ""
        if field == "layout_mode" and value == "manual":
            self._seed_manual(draft, key)
        if field == "content":
            draft["widgets"][key]["sensor_bindings"] = {
                slot: binding
                for slot, binding in draft["widgets"][key]["sensor_bindings"].items()
                if slot in (value or [])
            }
        if (
            field == "content"
            and isinstance(value, list)
            and value
            and isinstance(value[0], str)
            and value[0] in METRICS
            and metric_info(value[0], draft["widgets"][key])["unit"] != "%"
            and draft["widgets"][key]["presentation"] in ("ring", "bar")
        ):
            draft["widgets"][key]["presentation"] = "auto"
        if field == "enabled" and value and key not in draft["widget_order"]:
            draft["widget_order"].append(key)
        self.edit(
            draft,
            merge_key=(key, field)
            if field in ("title", "size", "glass_transparency", "glass_curvature", "glass_opacity")
            else None,
        )

    @staticmethod
    def _content_for(prefs):
        from native_card import primary_metric

        if prefs.get("content"):
            return list(prefs["content"])
        if prefs["kind"] == "power" and prefs["primary"] == "watts":
            return ["battery_charge_watts", "battery_discharge_watts"]
        return [primary_metric(prefs["kind"], prefs)]

    def _seed_manual(self, config, key):
        prefs = config["widgets"][key]
        prefs["content"] = self._content_for(prefs)
        prefs["metric_positions"] = {
            metric: rect
            for metric, rect in prefs.get("metric_positions", {}).items()
            if metric in prefs["content"]
        }
        if set(prefs.get("metric_positions", {})) == set(prefs["content"]):
            return
        previous = self._draft["widgets"].get(key, {})
        existing = prefs["metric_positions"]
        added = [metric for metric in prefs["content"] if metric not in existing]
        if previous.get("layout_mode") == "manual" and existing and added:
            width, height, body, _ = self._layout_context(key)
            result = append_layout(existing, body, added)
            if not result["valid"]:
                raise ValueError(self._assist_message(result["reason"]))
            body_height = math.ceil(result["body"]["height"])
            scale_y = result["body"]["height"] / body_height
            positions = {
                metric: dict(rect, y=rect["y"] * scale_y, height=rect["height"] * scale_y)
                for metric, rect in result["positions"].items()
            }
            prefs.update(
                metric_positions=positions,
                width=width,
                height=round(height + body_height - body["height"]),
            )
            return
        candidate = copy.deepcopy(config)
        source_mode = previous.get("layout_mode", "auto")
        snapshot = (
            is_responsive(previous)
            and source_mode != "manual"
            and self._content_for(previous) == prefs["content"]
        )
        candidate["widgets"][key].update(
            layout_mode=source_mode if snapshot else "grid", metric_positions={}
        )
        width, height = dimensions(candidate, key)
        layout = responsive_plan(width, height, prefs["content"], candidate["widgets"][key])
        body = layout.body
        prefs["metric_positions"] = {
            row["id"]: dict(
                x=(row["x"] - body.x) / body.width,
                y=(row["y"] - body.y) / body.height,
                width=row["width"] / body.width,
                height=row["height"] / body.height,
            )
            for row in metric_rects(layout, prefs["content"])
        }
        prefs.update(width=width, height=height)

    @Slot(str, float, float, result=bool)
    def setWidgetDimensions(self, key, width, height):
        if key not in self._draft["widgets"] or not numeric(width) or not numeric(height):
            return False
        if not 80 <= width <= 4096 or not STRIP_MIN_HEIGHT <= height <= 2160:
            return False
        value = copy.deepcopy(self._draft)
        prefs = value["widgets"][key]
        prefs.update(width=round(width), height=round(height))
        if prefs["form"] in ("square", "wide"):
            prefs["form"] = "free"
        try:
            actual_width, actual_height = dimensions(value, key)
            prefs.update(width=actual_width, height=actual_height)
            return self.edit(value)
        except ValueError as error:
            self.set_status(str(error))
            return False

    @Slot(str, str, result=bool)
    def setWidgetShape(self, key, form):
        if key not in self._draft["widgets"] or form not in ("square", "wide", "free", "bar"):
            return False
        value = copy.deepcopy(self._draft)
        prefs = value["widgets"][key]
        width, height = dimensions(value, key)
        prefs["form"] = form
        if form == "bar":
            prefs.update(
                width=900,
                height=STRIP_HEIGHT,
                layout_mode="auto",
                show_title=False,
                chart=False,
                metric_positions={},
                dock="top",
            )
        elif form == "free":
            prefs.update(width=width, height=height)
        else:
            prefs.update(
                width=None, height=None, layout_mode="auto", metric_positions={}, dock="free"
            )
        return self.edit(value)

    @Slot(result=str)
    def createStatusBar(self):
        return self.addWidget("status_bar")

    @Slot(str, result="QVariantMap")
    def widgetDimensions(self, key):
        if key not in self._draft["widgets"]:
            return {}
        width, height = dimensions(self._draft, key)
        minw, minh = minimum_dimensions(self._draft["widgets"][key], width)
        return dict(
            width=width,
            height=height,
            min_width=minw,
            min_height=minh,
            max_width=4096,
            max_height=2160,
        )

    @Slot(str, int, int, result=bool)
    def reorderMetric(self, key, source, destination):
        if key not in self._draft["widgets"]:
            return False
        content = list(self._draft["widgets"][key].get("content") or [])
        if not 0 <= source < len(content) or not 0 <= destination < len(content):
            return False
        previous = list(content)
        content.insert(destination, content.pop(source))
        value = copy.deepcopy(self._draft)
        prefs = value["widgets"][key]
        prefs["content"] = content
        if prefs.get("layout_mode") == "manual":
            original = copy.deepcopy(prefs["metric_positions"])
            prefs["metric_positions"] = {
                metric: original[previous[index]] for index, metric in enumerate(content)
            }
        return self.edit(value)

    @Slot(str, float, float, result="QVariantMap")
    def widgetContentLayout(self, key, width, height):
        if key not in self._draft["widgets"] or not numeric(width) or not numeric(height):
            return {}
        config = copy.deepcopy(self._draft)
        prefs = config["widgets"][key]
        current_width, current_height = dimensions(config, key)
        if is_responsive(prefs) or (round(width), round(height)) != (current_width, current_height):
            prefs.update(width=round(width), height=round(height))
            if prefs["form"] in ("square", "wide"):
                prefs["form"] = "free"
        try:
            width, height = dimensions(config, key)
            metrics = self._content_for(prefs)
            layout = responsive_plan(width, height, metrics, prefs)
            row_counts = {}
            if prefs["layout_mode"] != "manual":
                for reading in layout.readings:
                    y = round(reading.box.y, 3)
                    row_counts[y] = row_counts.get(y, 0) + 1
            return dict(
                width=width,
                height=height,
                strip=any(reading.mode == "strip" for reading in layout.readings),
                rows=len(row_counts),
                columns=max(row_counts.values(), default=0),
                body=asdict(layout.body),
                readings=metric_rects(layout, metrics),
            )
        except ValueError:
            return {}

    @Slot(str, result="QVariantList")
    def widgetContentIds(self, key):
        prefs = self._draft["widgets"].get(key)
        return self._content_for(prefs) if prefs else []

    def _layout_context(self, key):
        prefs = self._draft["widgets"][key]
        width, height = dimensions(self._draft, key)
        content = self._content_for(prefs)
        plan = responsive_plan(width, height, content, prefs)
        body = asdict(plan.body)
        positions = {
            r["id"]: dict(
                x=(r["x"] - body["x"]) / body["width"],
                y=(r["y"] - body["y"]) / body["height"],
                width=r["width"] / body["width"],
                height=r["height"] / body["height"],
            )
            for r in metric_rects(plan, content)
        }
        return width, height, body, positions

    def _assist_message(self, reason):
        return (
            self.tr(
                {
                    "outside_content": "指标不能超出组件边界。",
                    "minimum_size": "指标区域太小，请扩大后再调整。",
                    "overlap": "指标重叠，可拖到另一项中央交换位置。",
                    "need_selection": "请先选择指标。",
                    "need_three": "请至少选择三项指标。",
                    "insufficient_space": "空间不足，无法保持间距。",
                }.get(reason, reason)
            )
            if reason
            else ""
        )

    @Slot(str, str, "QVariantMap", str, bool, bool, result="QVariantMap")
    def previewMetricPlacement(self, key, metric, proposal, operation, snap_enabled, bypass):
        try:
            _, _, body, positions = self._layout_context(key)
            result = assist_rect(
                positions,
                metric,
                proposal,
                body,
                operation=operation,
                enabled=snap_enabled,
                bypass=bypass,
            )
            result["reason_code"] = result["reason"]
            result["reason"] = self._assist_message(result["reason"])
            return result
        except (ValueError, TypeError, KeyError):
            return dict(
                valid=False,
                rect=proposal,
                guides=[],
                collisions=[],
                reason=self.tr("位置未更改，请重试。"),
            )

    @Slot(str, str, "QVariantList", result="QVariantMap")
    def previewLayoutOperation(self, key, operation, selection):
        try:
            _, _, body, positions = self._layout_context(key)
            if operation.startswith("distribute_"):
                result = distribute_layout(
                    positions, body, selection, operation.removeprefix("distribute_")
                )
            elif operation == "swap" and len(selection) == 2:
                result = swap_layout(positions, body, *selection)
            else:
                result = align_layout(positions, body, selection, operation)
            result["reason_code"] = result["reason"]
            result["reason"] = self._assist_message(result["reason"])
            return result
        except (ValueError, TypeError, KeyError):
            return dict(valid=False, positions={}, reason=self.tr("位置未更改，请重试。"))

    @Slot(str, "QVariantMap", result=bool)
    def commitMetricPositions(self, key, positions):
        try:
            width, height, _, _ = self._layout_context(key)
            candidate = copy.deepcopy(self._draft)
            prefs = candidate["widgets"][key]
            content = self._content_for(prefs)
            if set(positions) != set(content):
                return False
            prefs.update(
                content=content,
                layout_mode="manual",
                metric_positions=copy.deepcopy(positions),
                width=width,
                height=height,
            )
            if prefs["form"] in ("square", "wide"):
                prefs["form"] = "free"
            validated = validate(candidate)
            actual_width, actual_height = dimensions(validated, key)
            if actual_width > width + 1 or actual_height > height + 1:
                self.set_status("指标区域太小，请扩大后再调整。")
                return False
            return self.edit(validated)
        except (ValueError, TypeError, KeyError):
            self.set_status("位置未更改，请重试。")
            return False

    @Slot(str, str, result=bool)
    def applyLayoutPreset(self, key, preset):
        if key not in self._draft["widgets"] or preset not in (
            "card",
            "horizontal",
            "vertical",
            "auto",
        ):
            return False
        candidate = copy.deepcopy(self._draft)
        prefs = candidate["widgets"][key]
        prefs["content"] = self._content_for(prefs)
        prefs.update(layout_mode="auto", metric_positions={})
        if preset == "horizontal":
            # Shape and screen placement are independent. Compact rendering
            # hides the title and chart only while the widget is thin.
            prefs.update(form="bar", width=140 * len(prefs["content"]), height=STRIP_HEIGHT)
        elif preset == "vertical":
            prefs.update(
                form="free",
                width=200,
                height=max(122, len(prefs["content"]) * 38 + 8),
                dock="free",
                layout_mode="vertical",
            )
        elif preset == "card":
            prefs.update(form="free", width=360, height=180, dock="free", columns=2)
        else:
            width, height = dimensions(self._draft, key)
            prefs.update(form="free", width=width, height=height)
            prefs["width"], prefs["height"] = dimensions(candidate, key)
        return self.edit(candidate)

    @Slot(str, str, float, float, float, float, result=bool)
    def setMetricPosition(self, key, metric, x, y, width, height):
        if key not in self._draft["widgets"]:
            return False
        prefs = self._draft["widgets"][key]
        if prefs.get("layout_mode") != "manual" or metric not in (prefs.get("content") or []):
            return False
        positions = copy.deepcopy(prefs["metric_positions"])
        positions[metric] = dict(x=x, y=y, width=width, height=height)
        return self.commitMetricPositions(key, positions)

    @Slot(str, int, float, float)
    def openDetails(self, key, index, x, y):
        if key in self._saved["widgets"]:
            self.detailsRequested.emit(key, index, x, y)

    @Slot(str, int, result="QVariantMap")
    def detailState(self, key, index):
        prefs = self._saved["widgets"].get(key)
        if not prefs:
            return {}
        content = self._content_for(prefs)
        rows = {row["id"]: row for row in self.sensor_rows(prefs, discovered=False)}
        selected = content[max(0, min(len(content) - 1, index))]
        item = rows[selected]
        return dict(
            title=prefs["title"] or self.tr(TEMPLATES[prefs["template"]]["label"]),
            selected=item,
            items=[rows[metric] for metric in content],
            updated_at=self._data.get("time"),
        )

    @Slot(str, str)
    def contentMode(self, key, mode):
        if key not in self._draft["widgets"]:
            return
        content = self._draft["widgets"][key]["content"]
        if mode == "custom" and not content:
            from native_card import primary_metric

            self.changeWidget(
                key,
                "content",
                [primary_metric(self._draft["widgets"][key]["kind"], self._draft["widgets"][key])],
            )
        elif mode == "preset":
            self.changeWidget(key, "content", None)

    @Slot(str, str)
    def addMetric(self, key, metric):
        if key not in self._draft["widgets"]:
            return
        prefs = self._draft["widgets"][key]
        content = list(prefs["content"] or [])
        if len(content) >= 6:
            return
        if metric in self._discovered_ids:
            row = self._external_rows.get(self._discovered_ids[metric])
            if row is None or any(
                b["sensor_id"] == row["id"] for b in prefs["sensor_bindings"].values()
            ):
                return
            slot = next((slot for slot in EXTERNAL_SLOTS if slot not in content), None)
            if slot is None:
                return
            value = copy.deepcopy(self._draft)
            target = value["widgets"][key]
            target["sensor_bindings"][slot] = self._binding_for(row)
            target["content"] = content + [slot]
            if not content and row["unit"] != "%" and target["presentation"] in ("ring", "bar"):
                target["presentation"] = "auto"
            self.edit(value)
        elif metric in METRICS and metric not in EXTERNAL_SLOTS and metric not in content:
            self.changeWidget(key, "content", content + [metric])

    @Slot(str, "QVariantList", result=bool)
    def addMetrics(self, key, metrics):
        """Confirm a picker selection atomically; cancel never edits preferences."""
        if key not in self._draft["widgets"] or not isinstance(metrics, list) or not metrics:
            return False
        candidate = copy.deepcopy(self._draft)
        prefs = candidate["widgets"][key]
        content = self._content_for(prefs)
        for metric in metrics:
            if not isinstance(metric, str) or len(content) >= 6:
                self.set_status("自由内容请选择 1–6 项指标")
                return False
            if metric in self._discovered_ids:
                channel = self._external_rows.get(self._discovered_ids[metric])
                if channel is None:
                    self.set_status("所选传感器未连接")
                    return False
                if any(
                    binding["sensor_id"] == channel["id"]
                    for binding in prefs["sensor_bindings"].values()
                ):
                    return False
                slot = next((slot for slot in EXTERNAL_SLOTS if slot not in content), None)
                if slot is None:
                    return False
                prefs["sensor_bindings"][slot] = self._binding_for(channel)
                content.append(slot)
            elif metric in METRICS and metric not in EXTERNAL_SLOTS and metric not in content:
                content.append(metric)
            else:
                return False
        prefs["content"] = content
        if metric_info(content[0], prefs)["unit"] != "%" and prefs["presentation"] in (
            "ring",
            "bar",
        ):
            prefs["presentation"] = "auto"
        return self.edit(candidate)

    @Slot(str, int, int)
    def moveMetric(self, key, index, delta):
        if key not in self._draft["widgets"]:
            return
        content = list(self._draft["widgets"][key]["content"] or [])
        destination = index + delta
        if 0 <= index < len(content) and 0 <= destination < len(content):
            self.reorderMetric(key, index, destination)

    @Slot(str, int)
    def removeMetric(self, key, index):
        if key not in self._draft["widgets"]:
            return
        content = list(self._draft["widgets"][key]["content"] or [])
        if len(content) > 1 and 0 <= index < len(content):
            removed = content.pop(index)
            value = copy.deepcopy(self._draft)
            value["widgets"][key]["content"] = content
            value["widgets"][key]["sensor_bindings"].pop(removed, None)
            self.edit(value)

    @Slot(str, result=str)
    def addWidget(self, template):
        if template not in TEMPLATES or len(self._draft["widget_order"]) >= MAX_WIDGETS:
            self.set_status("最多添加 24 个小组件")
            return ""
        key = "w_" + uuid.uuid4().hex[:12]
        draft = copy.deepcopy(self._draft)
        draft["widgets"][key] = from_template(template)
        draft["widget_order"].append(key)
        return key if self.edit(draft) else ""

    @Slot(str, result=str)
    def duplicateWidget(self, key):
        if (
            key not in self._draft["widget_order"]
            or len(self._draft["widget_order"]) >= MAX_WIDGETS
        ):
            return ""
        new_key = "w_" + uuid.uuid4().hex[:12]
        draft = copy.deepcopy(self._draft)
        draft["widgets"][new_key] = copy.deepcopy(draft["widgets"][key])
        draft["widget_order"].insert(draft["widget_order"].index(key) + 1, new_key)
        return new_key if self.edit(draft) else ""

    @Slot(str)
    def removeWidget(self, key):
        if key not in self._draft["widgets"]:
            return
        draft = copy.deepcopy(self._draft)
        draft["widgets"].pop(key)
        draft["widget_order"] = [item for item in draft["widget_order"] if item != key]
        self.edit(draft)

    @Slot(str, int)
    def moveWidget(self, key, delta):
        order = list(self._draft["widget_order"])
        if key not in order:
            return
        index = order.index(key)
        target = index + delta
        if 0 <= target < len(order):
            order[index], order[target] = order[target], order[index]
            draft = copy.deepcopy(self._draft)
            draft["widget_order"] = order
            self.edit(draft)

    @Slot(str, result="QVariantMap")
    def templatePreview(self, template):
        if template not in TEMPLATES:
            return {}
        prefs = from_template(template)
        if prefs["presentation"] != "cores":
            prefs["content"] = prefs["content"][:1]
            prefs["presentation"] = "auto"
        return dict(self._draft, widgets={"gallery": prefs})

    @Slot(str, str, result="QVariantMap")
    def skinPreview(self, key, skin):
        prefs = copy.deepcopy(self._draft["widgets"].get(key))
        if not prefs:
            first = self._draft["widget_order"][:1]
            prefs = (
                copy.deepcopy(self._draft["widgets"][first[0]]) if first else from_template("cpu")
            )
        # A skin changes the surface, never the user's content or geometry.
        prefs["skin"] = skin if skin in SKINS else None
        return dict(self._draft, widgets={"preview": prefs})

    @Slot(str, result="QVariantMap")
    def widgetHealth(self, key):
        """Availability of this widget's selected channels, not the whole sampler."""
        prefs = self._draft["widgets"].get(key)
        if not prefs:
            return dict(
                total=0, available=0, fresh=False, age_seconds=None, state="empty", missing=[]
            )
        content = prefs.get("content")
        if not content:
            from native_card import primary_metric

            content = [primary_metric(prefs["kind"], prefs)]
            if prefs["kind"] == "power" and prefs["primary"] == "watts":
                content = ["battery_charge_watts", "battery_discharge_watts"]
        stamp = self._data.get("time")
        age = time.time() - stamp if numeric(stamp) else None
        fresh = age is not None and 0 <= age < 35
        rows = {row["id"]: row for row in self.sensor_rows(prefs, discovered=False)}
        missing = []
        available = 0
        for metric in content:
            row = rows[metric]
            if fresh and row["available"]:
                available += 1
            else:
                missing.append(
                    dict(
                        id=metric,
                        label=row["label"],
                        reason=self.tr("读数已过期")
                        if age is not None and not fresh
                        else row["reason"] or self.tr("等待读数"),
                    )
                )
        return dict(
            total=len(content),
            available=available,
            fresh=fresh,
            age_seconds=round(age, 2) if age is not None else None,
            state="stale"
            if age is not None and not fresh
            else "waiting"
            if not fresh
            else "ready"
            if available == len(content)
            else "partial"
            if available
            else "unavailable",
            missing=missing,
        )

    @Slot(str)
    def closeWindow(self, key):
        self.windowCloseRequested.emit(key)

    def hideWindow(self, key):
        """One atomic close of an individual widget or the whole combined panel."""
        spec = next((spec for spec in windows(self._saved) if spec["id"] == key), None)
        if spec is None:
            return False
        value, pending = copy.deepcopy(self._saved), copy.deepcopy(self._draft)
        for cell in spec["cells"]:
            item = cell["key"]
            value["widgets"][item]["enabled"] = False
            if item in pending["widgets"]:
                pending["widgets"][item]["enabled"] = False
        try:
            value, pending = validate(value), validate(pending)
            save(value)
        except (OSError, ValueError):
            self.set_status("操作未完成，请重试")
            return False
        self._saved, self._draft = value, pending
        self._clear_draft_history()
        self.savedChanged.emit()
        self.draftChanged.emit()
        self.applyRequested.emit(False)
        self.set_status("设置尚未应用" if value != pending else "已应用到桌面")
        return True

    @Slot()
    def useGlobalSkin(self):
        value = copy.deepcopy(self._draft)
        for prefs in value["widgets"].values():
            prefs["skin"] = None
        self.edit(value)

    @Slot(str, result="QVariantList")
    def metricRowsFor(self, key):
        prefs = self._draft["widgets"].get(key, {})
        return [
            dict(row, selected=row["id"] in self._content_for(prefs))
            for row in self.sensor_rows(prefs)
        ]

    @Slot(str, str, result="QVariantMap")
    def metricInfoFor(self, key, metric):
        prefs = self._draft["widgets"].get(key, {})
        if metric not in METRICS:
            return {}
        meta = dict(metric_info(metric, prefs))
        meta["icon"] = metric_icon(metric, prefs)
        meta.update(metric_names(metric, self.language, prefs))
        binding = sensor_binding(metric, prefs)
        meta["hardware_name"] = binding["hardware_name"] if binding else ""
        return meta

    def metric_label(self, key, prefs=None):
        return display_label(key, self.language, prefs)

    @Slot(str, str, result=str)
    def unitFor(self, key, metric):
        return display_value(self._data, metric, self._draft["widgets"].get(key, {}))[1]

    @Slot(str, str, result=str)
    def readingFor(self, key, metric):
        value, unit = formatted(self._data, metric, self._draft["widgets"].get(key, {}))
        return value + (" " + unit if value != "—" and unit else "")

    @Slot(str, str, result="QVariantMap")
    def widgetTrendFor(self, key, metric):
        """Project only the selected draft reading from the existing 40-sample buffer."""
        prefs = self._draft["widgets"].get(key)
        if not prefs or metric not in METRICS or metric not in self._content_for(prefs):
            return dict(points=[], count=0, low="—", high="—")
        read = self._history_reader(metric_info(metric, prefs)["scope"], prefs)
        points = []
        for sample in self._history:
            value = read(sample, metric)
            points.append(float(value) if numeric(value) else None)
        valid = [value for value in points if value is not None]
        if not valid:
            return dict(points=points, count=0, low="—", high="—")
        _, unit, digits = display_value({}, metric, prefs)
        suffix = " " + unit if unit else ""
        return dict(points=points, count=len(valid),
                    low=f"{min(valid):.{digits}f}{suffix}",
                    high=f"{max(valid):.{digits}f}{suffix}")

    @Slot(str, str, result="QVariantList")
    def deviceChoices(self, key, scope):
        field, special, label = {
            "networks": ("network_target", "auto", "自动选择活跃网卡"),
            "disks": ("disk_target", "all", "所有物理磁盘"),
            "volumes": ("volume_target", "system", "系统分区"),
            "gpus": ("gpu_target", "0", "GPU 0"),
            "storages": ("storage_target", "0", "PhysicalDrive0"),
        }[scope]
        result = [dict(id=special, label=self.tr(label))]
        result.extend(
            dict(id=device, label=values.get("label", device))
            for device, values in self._devices.get(scope, {}).items()
            if device != special
        )
        selected = self._draft["widgets"].get(key, {}).get(field, special)
        if selected not in [item["id"] for item in result]:
            result.append(dict(id=selected, label=selected + " · " + self.tr("未连接")))
        return result

    @Slot(str, float)
    @Slot(str, float, float)
    def resizeWidget(self, key, width, base_width=0):
        """Commit a completed desktop drag without discarding unrelated editor drafts."""
        if self._saved["locked"] or not numeric(width):
            return
        before = self._saved
        spec = next((item for item in windows(before) if item["id"] == key), None)
        if not spec:
            return
        ratio = width / (base_width if numeric(base_width) and base_width > 0 else spec["width"])
        value = copy.deepcopy(before)
        pending = copy.deepcopy(self._draft)
        for cell in spec["cells"]:
            widget = cell["key"]
            size = max(
                minimum_size(before, widget),
                min(180, round(effective_size(before, widget) * ratio)),
            )
            value["widgets"][widget]["size"] = size
            # A desktop resize wins only for size; all other pending edits remain.
            if widget in pending["widgets"]:
                pending["widgets"][widget]["size"] = size
        try:
            capacity = self.layout_error(value, value["reflow_on_resize"])
            if capacity:
                self.set_status(capacity, error=True)
                self.applyRequested.emit(False)
                return
            save(value)
            self._saved, self._draft = value, pending
            self._clear_draft_history()
            self.savedChanged.emit()
            self.draftChanged.emit()
            self.applyRequested.emit(value["reflow_on_resize"])
            self.set_status("尺寸已保存并重新排列" if value["reflow_on_resize"] else "尺寸已保存")
        except OSError:
            self.set_status("未能保存，请重试", error=True)
            self.applyRequested.emit(False)

    @Slot(str, result="QVariantMap")
    @Slot(str, float, result="QVariantMap")
    @Slot(str, float, float, result="QVariantMap")
    def resizeLimits(self, key, candidate_width=0, candidate_height=0):
        key = logical_widget_id(key)
        if not numeric(candidate_width) or not numeric(candidate_height):
            return {}
        spec = next((item for item in windows(self._saved) if item["id"] == key), None)
        if not spec:
            return {}
        sizes = [effective_size(self._saved, cell["key"]) for cell in spec["cells"]]
        floors = [minimum_size(self._saved, cell["key"]) for cell in spec["cells"]]
        minimum_ratio = max(floor / size for floor, size in zip(floors, sizes))
        frame_width = frame_height = 0
        if len(spec["cells"]) == 1:
            cell = spec["cells"][0]
            # A one-widget group has an outer frame. The layout engine
            # and desktop renderer both work in the inner card's units.
            frame_width = spec["width"] - cell["width"]
            frame_height = spec["height"] - cell["height"]
            prefs = copy.deepcopy(self._saved["widgets"][cell["key"]])
            if prefs["form"] in ("square", "wide"):
                prefs["form"] = "free"
            width = max(80, min(4096, round(candidate_width or spec["width"]) - frame_width))
            height = max(STRIP_MIN_HEIGHT, round(candidate_height) - frame_height) if candidate_height else 0
            prefs.update(width=width, height=height or cell["height"])
            min_width, min_height = resize_minimum(prefs, width, height)
            min_width += frame_width
            min_height += frame_height
        else:
            min_width = max(80, spec["width"] * minimum_ratio)
            min_height = max(32, spec["height"] * minimum_ratio)
        return dict(
            minimum=spec["width"] * minimum_ratio,
            maximum=spec["width"] * min(180 / size for size in sizes),
            minimum_ratio=minimum_ratio,
            maximum_ratio=min(180 / size for size in sizes),
            min_width=min_width,
            min_height=min_height,
            max_width=max(4096 + frame_width, min_width),
            max_height=max(2160 + frame_height, min_height),
        )

    @Slot(str, float, float, result=bool)
    def resizeWindow(self, key, width, height):
        key = logical_widget_id(key)
        if self._saved["locked"] or not numeric(width) or not numeric(height):
            return False
        spec = next((item for item in windows(self._saved) if item["id"] == key), None)
        if spec is None:
            return False
        value, pending = copy.deepcopy(self._saved), copy.deepcopy(self._draft)
        columns = min(value["group_columns"], len(spec["cells"]))
        rows = math.ceil(len(spec["cells"]) / columns)
        sx = (
            (width - 24 - (columns - 1) * 8) / max(1, spec["width"] - 24 - (columns - 1) * 8)
            if key == "group"
            else width / spec["width"]
        )
        sy = (
            (height - 24 - (rows - 1) * 8) / max(1, spec["height"] - 24 - (rows - 1) * 8)
            if key == "group"
            else height / spec["height"]
        )
        try:
            for cell in spec["cells"]:
                prefs = value["widgets"][cell["key"]]
                prefs.update(
                    width=max(80, min(4096, round(cell["width"] * sx))),
                    height=max(STRIP_MIN_HEIGHT, min(2160, round(cell["height"] * sy))),
                )
                if prefs["form"] in ("square", "wide"):
                    prefs["form"] = "free"
                prefs["width"], prefs["height"] = dimensions(value, cell["key"])
                if cell["key"] in pending["widgets"]:
                    pending["widgets"][cell["key"]].update(
                        {field: prefs[field] for field in ("width", "height", "form")}
                    )
            value, pending = validate(value), validate(pending)
            capacity = self.layout_error(value, value["reflow_on_resize"])
            if capacity:
                self.set_status(capacity, error=True)
                self.applyRequested.emit(False)
                return False
            save(value)
        except (OSError, ValueError):
            self.set_status("未能保存，请重试", error=True)
            self.applyRequested.emit(False)
            return False
        self._saved, self._draft = value, pending
        self._clear_draft_history()
        self.savedChanged.emit()
        self.draftChanged.emit()
        self.applyRequested.emit(value["reflow_on_resize"])
        self.set_status("尺寸已保存并重新排列" if value["reflow_on_resize"] else "尺寸已保存")
        return True

    @Slot(str)
    def preset(self, key):
        presets = catalogue()
        if key not in presets:
            return
        value = presets[key]["config"]
        value["language"] = self.language
        value["autostart"] = self._draft["autostart"]
        for widget in value["widgets"].values():
            if widget["title"] == "系统状态":
                widget["title"] = translate("系统状态", self.language)
        self.edit(merge_scope(self._draft, value, "desktop"))

    @Slot()
    def reset(self):
        value = copy.deepcopy(DEFAULT)
        value.update(language=self.language, skin="glass", autostart=self._draft["autostart"])
        self._stage_replacement(value)

    @Slot()
    def revert(self):
        if self._replacement_backup is not None:
            self.cancelReplacement()
        else:
            self.edit(copy.deepcopy(self._saved))

    def _commit(self, force_rearrange=False, *, scope=None):
        if scope is not None and self._replacement_backup is not None:
            self.set_status("请应用或取消全部设置预览")
            return False
        before = self._saved
        try:
            value = validate(merge_scope(self._saved, self._draft, scope) if scope else self._draft)
            rearrange = any(
                before[k] != value[k] for k in ("mode", "layout", "size", "group_columns")
            )
            rearrange = (
                rearrange
                or before["widget_order"] != value["widget_order"]
                or any(
                    before["widgets"].get(key, {}).get(field) != prefs[field]
                    for key, prefs in value["widgets"].items()
                    for field in ("size", "form", "enabled", "grouped")
                )
            )
            rearrange = rearrange or force_rearrange
            capacity = self.layout_error(value, rearrange)
            if capacity:
                self.set_status(capacity, error=True)
                return False
            if value["autostart"] != before["autostart"]:
                set_autostart(value["autostart"])
            try:
                save(value)
            except Exception:
                if value["autostart"] != before["autostart"]:
                    set_autostart(before["autostart"])
                raise
            self._saved = value
            if scope:
                self._draft = merge_scope(self._draft, value, scope)
                self._rebase_scope_history(scope)
            else:
                self._replacement_backup = None
                self._clear_draft_history()
                self._draft = copy.deepcopy(value)
            self.savedChanged.emit()
            self.draftChanged.emit()
            self.applyRequested.emit(rearrange)
            self._applied_status("已应用到桌面")
            return True
        except Exception:
            logging.exception("Native settings commit failed")
            self.set_status("未能保存，请重试", error=True)
            return False

    @Slot()
    def apply(self):
        self._commit()

    @Slot(result=bool)
    def applyDesktop(self):
        return self._commit(scope="desktop")

    @Slot(result=bool)
    def applyPreferences(self):
        return self._commit(scope="preferences")

    @Slot(result=bool)
    def applyReplacement(self):
        return self._commit() if self._replacement_backup is not None else False

    @Slot(result=bool)
    def rearrangeDesktop(self):
        return self._commit(force_rearrange=True, scope="desktop")

    @Slot()
    def rearrange(self):
        self._commit(force_rearrange=True)

    @Slot(str)
    def quick(self, field):
        if field not in ("visible", "locked"):
            return
        value = copy.deepcopy(self._saved)
        value[field] = not value[field]
        if field == "visible" and value[field]:
            capacity = self.layout_error(value)
            if capacity:
                self.set_status(capacity, error=True)
                return
        try:
            save(value)
            self._saved = value
            self._clear_draft_history()
            self._draft[field] = value[field]
            self.savedChanged.emit()
            self.draftChanged.emit()
            self.applyRequested.emit(False)
        except OSError:
            logging.exception("Native quick action failed")
            self.set_status("操作未完成，请重试")

    @Slot(str, str, "QVariant", result=bool)
    def quickWidget(self, key, field, selected):
        """Apply one desktop action while retaining every unrelated editor draft."""
        if key not in self._saved["widgets"] or field not in (
            "skin",
            "show_title",
            "size",
            "form",
            "presentation",
            "chart",
            "enabled",
            "grouped",
            "dock",
            "layer",
        ):
            return False
        value, pending = copy.deepcopy(self._saved), copy.deepcopy(self._draft)
        if field == "size" and isinstance(selected, float) and selected.is_integer():
            selected = int(selected)
        prefs = value["widgets"][key]
        prefs[field] = selected
        changed_fields = [field]
        if field == "form":
            changed_fields += ["width", "height", "layout_mode", "metric_positions", "dock"]
            if selected == "bar":
                prefs.update(
                    width=900,
                    height=STRIP_HEIGHT,
                    layout_mode="auto",
                    metric_positions={},
                    dock="top",
                    show_title=False,
                    chart=False,
                )
                changed_fields += ["show_title", "chart"]
            elif selected == "free":
                prefs["width"], prefs["height"] = dimensions(self._saved, key)
            else:
                prefs.update(
                    width=None, height=None, layout_mode="auto", metric_positions={}, dock="free"
                )
        rearrange = field in ("form", "grouped") or (field == "size" and value["reflow_on_resize"])
        if field == "enabled" and selected and key not in value["widget_order"]:
            value["widget_order"].append(key)
        try:
            value = validate(value)
            capacity = self.layout_error(value, rearrange)
            if capacity:
                self.set_status(capacity, error=True)
                return False
            if key in pending["widgets"]:
                pending["widgets"][key].update(
                    {name: copy.deepcopy(value["widgets"][key][name]) for name in changed_fields}
                )
                if field == "enabled" and selected and key not in pending["widget_order"]:
                    pending["widget_order"].append(key)
            pending = validate(pending)
            save(value)
        except (OSError, ValueError):
            self.set_status("操作未完成，请重试")
            return False
        self._saved, self._draft = value, pending
        self._clear_draft_history()
        self.savedChanged.emit()
        self.draftChanged.emit()
        self.applyRequested.emit(rearrange)
        self.set_status("设置尚未应用" if pending != value else "已应用到桌面")
        return True

    # A layout file carries the bar editor only. Never change live integrations
    # (e.g. Codex), desktop cards, history, or whether a bar is running.
    _BAR_LOCAL = ("enabled", "power_summary", "ai_status")

    def bar_layout(self):
        bar = self._draft["top_bar"]
        return {"format": "DesktopStats.topbar.1", "layout": {
            key: copy.deepcopy(value) for key, value in bar.items() if key not in self._BAR_LOCAL}}

    def stage_bar_layout(self, document):
        if (type(document) is not dict or set(document) != {"format", "layout"}
                or document["format"] != "DesktopStats.topbar.1"
                or type(document["layout"]) is not dict or "items" not in document["layout"]
                or any(key in document["layout"] for key in self._BAR_LOCAL)):
            raise ValueError("顶部栏布局文件不正确")
        value = copy.deepcopy(self._draft)
        local = {key: value["top_bar"][key] for key in self._BAR_LOCAL}
        value["top_bar"] = {**copy.deepcopy(document["layout"]), **local}
        return self.edit(validate(value))

    @Slot(result=str)
    def importBarLayout(self):
        en = self.language == "en"
        path, _ = QFileDialog.getOpenFileName(None, "Import bar layout" if en else "导入顶部栏布局",
                                               "", "JSON (*.json)")
        if not path:
            return ""
        try:
            with Path(path).open("rb") as src:
                content = src.read(1024 * 1024 + 1)
            if len(content) > 1024 * 1024 or not self.stage_bar_layout(json.loads(content.decode("utf-8-sig"))):
                raise ValueError()
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return "Cannot read bar layout" if en else "无法读取顶部栏布局，请检查文件"
        return "Review and apply to save" if en else "已载入预览，应用顶部栏后保存"

    @Slot(result=str)
    def exportBarLayout(self):
        from PySide6.QtCore import QIODevice, QSaveFile
        en = self.language == "en"
        path, _ = QFileDialog.getSaveFileName(None, "Export bar layout" if en else "导出顶部栏布局",
                                               "DesktopStats-TopBar.json", "JSON (*.json)")
        if not path:
            return ""
        content = json.dumps(self.bar_layout(), ensure_ascii=False, indent=2).encode("utf-8")
        file = QSaveFile(path)
        if not file.open(QIODevice.WriteOnly) or file.write(content) != len(content) or not file.commit():
            return "Could not save layout" if en else "未能保存顶部栏布局"
        return "Layout saved" if en else "已导出当前顶部栏布局"

    def import_path(self, path):
        path = Path(path)
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("设置文件过大")
        self._stage_replacement(validate(json.loads(path.read_text(encoding="utf-8-sig"))))

    @Slot()
    def importSettings(self):
        path, _ = QFileDialog.getOpenFileName(None, self.tr("导入设置"), "", "JSON (*.json)")
        if path:
            try:
                self.import_path(path)
            except (OSError, ValueError) as error:
                self.set_status(str(error) if isinstance(error, ValueError) else "无法读取设置文件")

    @Slot()
    def exportSettings(self):
        path, _ = QFileDialog.getSaveFileName(
            None, self.tr("导出设置"), "DesktopStats.json", "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(
                    json.dumps(validate(self._draft), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                self.set_status("设置已导出")
            except OSError:
                self.set_status("未能保存，请重试", error=True)

    @Slot(str)
    def openSettings(self, key=""):
        self.settingsRequested.emit(key)

    @Slot(str, int, int)
    def moved(self, key, x, y):
        self.positionChanged.emit(key, x, y)

    @Slot(str)
    def beginMove(self, key):
        self.moveStarted.emit(key)

    @Slot(str)
    def endMove(self, key):
        self.moveFinished.emit(key)

    @Slot(str)
    def widgetMenu(self, key):
        self.menuRequested.emit(key)

    @Slot()
    def quit(self):
        self.quitRequested.emit()

    @Slot()
    def inspect(self):
        sensors.INSPECT_UNTIL = time.monotonic() + 8

    @Slot()
    def rescanExternal(self):
        self.inspect()
        sensors.EXTERNAL_RESCAN += 1

    @staticmethod
    def _binding_for(row):
        return dict(
            provider=PROVIDER,
            sensor_id=row["id"],
            sensor_type=row["type"],
            name=row["name"],
            hardware_name=row["hardware_name"],
        )

    def _refresh_external_values(self):
        selected = {
            b["sensor_id"]
            for config in (self._saved, self._draft)
            for prefs in config["widgets"].values()
            for b in prefs.get("sensor_bindings", {}).values()
        }
        selected.update(
            b["sensor_id"]
            for config in (self._saved, self._draft)
            for item in config["top_bar"]["items"]
            for b in item["prefs"].get("sensor_bindings", {}).values()
        )
        self._data["external_sensors"] = {
            key: self._external_rows[key] for key in selected if key in self._external_rows
        }

    def expire_readings(self, now=None):
        """Invalidate one expired sample without discarding known sensor identities.

        Discovery and its bound subset share a freshness boundary. Keeping valid
        values in the discovery cache would allow an unrelated draft edit to
        repopulate the expired bound readings via _refresh_external_values().
        """
        data = self._data
        if not data or data.get("sample_status", {}).get("state") == "stale":
            return False
        now = time.time() if now is None else now
        if not numeric(now):
            return False
        timestamp = data.get("time")
        if numeric(timestamp) and 0 <= now - timestamp < 35:
            return False
        # Copy instead of mutating rows owned by the collector/transport cache.
        self._external_rows = {
            identifier: dict(channel, value=None, min=None, max=None, available=False)
            for identifier, channel in self._external_rows.items()
        }
        external_status = copy.deepcopy(data.get("external_status", {}))
        previous_state, previous_detail = (
            external_status.get("state"),
            external_status.get("detail"),
        )
        if previous_state not in ("ready", "empty") and (previous_state or previous_detail):
            external_status["last_state"] = str(previous_state or "unknown")[:64]
            external_status["last_detail"] = str(previous_detail or "")[:700]
        external_status.update(state="stale", detail="读数已过期", available_count=0)
        external_status.setdefault("sensor_count", len(self._external_rows))
        external_status.setdefault(
            "hardware_count", len({row.get("hardware_id") for row in self._external_rows.values()})
        )
        expired = dict(
            time=timestamp if numeric(timestamp) else 0,
            sample_status=dict(
                state="stale",
                detail="读数已过期",
                last_sample_time=timestamp if numeric(timestamp) else None,
                invalidated_at=now,
            ),
            external_status=external_status,
        )
        # Preserve observed errors and source labels for diagnosis, not readings.
        for field in (
            "provider_status",
            "cpu_power_state",
            "cpu_power_error",
            "cpu_temp_source",
            "cpu_power_source",
            "battery_status",
            "storage_status",
        ):
            if field in data:
                expired[field] = copy.deepcopy(data[field])
        for scope in ("gpus", "storages"):
            if scope in data:
                expired[scope] = {
                    identifier: {
                        key: copy.deepcopy(value)
                        for key, value in device.items()
                        if key
                        in (
                            "label",
                            "gpu_source",
                            "channel_status",
                            "channel_reasons",
                            "winerror",
                            "state",
                            "reason",
                            "api",
                            "status_code",
                            "status_text",
                        )
                    }
                    for identifier, device in data[scope].items()
                }
        self._data = expired
        self._refresh_external_values()
        self._history.clear()
        self._minute_history.clear()
        self._reading_notify_timer.stop()
        self._reading_notify_at = float("-inf")
        self._sensor_revision += 1
        # The first recovery sample must notify even at the same provider revision.
        self._sensor_notify_at = time.monotonic() - 1
        self.dataChanged.emit()
        self.sensorsChanged.emit()
        return True

    @Slot(object)
    def receive(self, data):
        reduced = data.get("runtime_status", {}).get("state") == "low_memory"
        if reduced != self._memory_pressure.is_set():
            # A queued Qt signal can outlive the operating mode it came from.
            return
        inventory_changes = {}
        for scope in ("gpus", "networks", "disks", "volumes", "storages"):
            if scope in data:
                labels = {
                    key: dict(label=value.get("label", key)) for key, value in data[scope].items()
                }
                if labels != self._devices.get(scope):
                    inventory_changes[scope] = labels
        if inventory_changes:
            # Live values change far more often than device labels. Retain the
            # unchanged scopes instead of recursively copying the whole tree.
            self._devices = {**self._devices, **inventory_changes}
            self.devicesChanged.emit()
        # Keep the full discovery tree out of every 100 Hz QML paint/history
        # conversion. Only bound readings go to desktop cards; the virtualized
        # browser obtains the complete inventory at the independent sensor pace.
        catalog = data.get("external_catalog", data.get("external_sensors", {}))
        if catalog is not self._external_rows:
            self._external_rows = catalog
            self._discovered_ids = {
                "lhm:" + hashlib.sha256(key.encode("utf-8")).hexdigest(): key for key in catalog
            }
        self._data = {key: value for key, value in data.items() if key != "external_catalog"}
        self._refresh_external_values()
        if not reduced:
            frame = trend_frame(self._data)
            self._history.append(frame)
            self._remember_minute(frame)
            self._workspace_sample_received(data)
            if self.thread is not None and not self.stop.is_set() and not getattr(self, "_headless", False):
                self.insights.update(self._saved, self._data)
        self._notify_reading()
        now = time.monotonic()
        revision = data.get("external_revision")
        if revision != self._external_revision or now - self._sensor_notify_at >= 0.5:
            self._external_revision = revision
            self._sensor_notify_at = now
            self._sensor_revision += 1
            self.sensorsChanged.emit()

    def sensor_rows(self, prefs=None, *, discovered=True):
        data = self._data
        rows = []
        # Only the source browser links to history. Match its live reading to
        # an existing series by exact device identity, never by display label.
        history = {}
        if prefs is None:
            if not self._history_choices:
                self.historyMetricChoices
            history = {series: identifier for identifier, series in self._history_choices.items()}
        targets = {"gpus": "0", "storages": "0", "networks": data.get("network_active")}
        for key in METRICS:
            if key in EXTERNAL_SLOTS and sensor_binding(key, prefs) is None:
                continue
            meta = metric_info(key, prefs)
            value, unit = formatted(data, key, prefs)
            source = reading_source(data, key, prefs)
            reason = ""
            history_id = ""
            if value == "—":
                reason = self.tr(unavailable_reason(data, key, prefs))
            elif history:
                scope = meta["scope"] or ""
                if not scope:
                    history_id = history.get((key, "", ""), "")
                elif target := targets.get(scope):
                    device = data.get(scope, {}).get(target, {})
                    if numeric(device.get(key)) and device[key] == data.get(key):
                        history_id = history.get((key, scope, target), "")
            rows.append(
                dict(
                    id=key,
                    history=history_id,
                    **metric_names(key, self.language, prefs, unit),
                    icon=metric_icon(key, prefs),
                    value=value + (" " + unit if value != "—" else ""),
                    source=source,
                    available=value != "—",
                    category=meta["category"],
                    scope=meta["scope"],
                    unit=unit,
                    note=self.tr(meta["note"]),
                    reason=reason,
                    hardware_name=(sensor_binding(key, prefs) or {}).get("hardware_name", "")
                    or (
                        data.get("storages", {})
                        .get((prefs or {}).get("storage_target", "0"), {})
                        .get("label", "")
                        if meta.get("scope") == "storages"
                        else ""
                    ),
                )
            )
        bound = {b["sensor_id"] for b in (prefs or {}).get("sensor_bindings", {}).values()}
        for row_id, identifier in self._discovered_ids.items() if discovered else ():
            if identifier in bound:
                continue
            channel = self._external_rows[identifier]
            value, unit = inventory_display(identifier, channel, prefs)
            rows.append(
                dict(
                    id=row_id,
                    label=channel["name"],
                    technical_label="",
                    hardware_name=channel["hardware_name"],
                    sensor_type=channel["type"],
                    provider=PROVIDER,
                    unit=unit,
                    value=value + (" " + unit if value != "—" and unit else ""),
                    source=PROVIDER,
                    available=value != "—",
                    category="advanced",
                    scope=None,
                    note=channel["hardware_name"],
                    reason=""
                    if value != "—"
                    else self.tr("读数已过期")
                    if data.get("sample_status", {}).get("state") == "stale"
                    else "已识别传感器，但采集库本轮返回空值；尚不能确定硬件原因。",
                    search=" ".join(
                        (
                            channel["name"],
                            channel["hardware_name"],
                            channel["hardware_type"],
                            channel["type"],
                            unit,
                            PROVIDER,
                        )
                    ),
                )
            )
        return rows

    sensorRows = Property("QVariantList", lambda self: self.sensor_rows(), notify=sensorsChanged)
    sourceDiagnostics = Property(
        "QVariantList",
        lambda self: [dict(row, detail=self.tr(row["detail"])) for row in source_rows(self._data)],
        notify=sensorsChanged,
    )

    def _commit_reading(self):
        if self._guard_reading is None:
            return sensors.read_memory()
        now, memory = self._guard_reading
        return memory if 0 <= time.monotonic() - now <= 3 else None

    def start(self):
        def collect():
            sampler = retiring = None
            policy = SamplingPolicy()
            previous_plan = None
            export_retry_at = float("-inf")
            export_failed = False
            try:
                due = time.monotonic()
                while not self.stop.is_set():
                    reduced = self._memory_pressure.is_set()
                    data = None
                    try:
                        if reduced and sampler is not None:
                            retiring, sampler = sampler, None
                        # A busy driver may defer cleanup. Do not start a second
                        # hardware owner while the first still holds its handles.
                        if retiring is not None and retiring.close() is not False:
                            retiring = None
                        if reduced:
                            data = sensors.memory_only_sample()
                            self.sampleReady.emit(data)
                        elif retiring is None:
                            if sampler is None:
                                sampler = sensors.Sampler()
                                sampler.config_provider = lambda: self._saved
                                sampler.commit_provider = self._commit_reading
                                sampler._continuous_swap = sensors.SwapReader()
                                sampler.export_interval = 2.9
                            sampler.alert_sources = (self._alert_sources | {"gpu"} if self._experiment_enabled
                                                     else self._alert_sources)
                            data = sampler.sample()
                            if not self._memory_pressure.is_set():
                                self.sampleReady.emit(data)
                                self._record_history(data)
                    except Exception:
                        logging.exception("Sensor sampling failed")
                    else:
                        # Diagnostic files are optional. A locked/full profile
                        # must not discard healthy readings or their history.
                        if (sampler is not None and not self._memory_pressure.is_set()
                                and time.monotonic() >= export_retry_at):
                            try:
                                sampler.write(data)
                            except Exception:
                                if not export_failed:
                                    logging.exception("Sensor diagnostic export failed; will retry")
                                export_failed = True
                                export_retry_at = time.monotonic() + 1.0
                            else:
                                if export_failed:
                                    logging.info("Sensor diagnostic export recovered")
                                export_failed = False
                    now = time.monotonic()
                    if sampler is not None and self._memory_pressure.is_set():
                        # Release the hardware owner immediately after an in-flight sample.
                        due = now
                        continue
                    mode, interval = plan = policy.select(
                        data, now, self._saved["refresh"],
                        enabled=self.adaptiveEnabled,
                        experiment=self._experiment_busy,
                        interactive=self.sampling_interactive or now < sensors.INSPECT_UNTIL,
                        reduced=sampler is None,
                    )
                    if plan != previous_plan:
                        self.set_sampling_state(mode, interval)
                        self._adaptiveMotionChanged.emit(mode in ("idle", "busy"))
                        if sampler is not None:
                            sampler.export_interval = 6.0 if mode in ("idle", "busy") else 2.9
                        previous_plan = plan
                    due = sensors.next_sample_at(due, interval, now)
                    self.stop.wait(max(0, due - now))
            finally:
                try:
                    if sampler is not None:
                        sampler.close()
                    if retiring is not None:
                        retiring.close()
                finally:
                    self.close_history_backend()

        self.thread = threading.Thread(target=collect, name="hardware-readings", daemon=True)
        self.thread.start()
        self._process_sampling_enabled = True
        self._sync_process_requests()

    def close(self):
        self.insights.close()
        if self._experiments is not None:
            self._experiments.close()
        if self._health is not None:
            self._health.close()
        self._reading_notify_timer.stop()
        self._diagnostic_timer.stop()
        self.stop.set()
        self._process_sampling_enabled = False
        self._process_requests.clear()
        self._process_results.clear()
        if self._process_monitor is not None:
            self._process_monitor.close()
        if self.thread:
            self.thread.join(timeout=4)
        if not self.thread or not self.thread.is_alive():
            self.close_workspace_tools()
