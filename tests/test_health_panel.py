"""Exercise the lazy protection and incident popup with synthetic, private offscreen data."""

import copy
import os
import unittest
from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class HealthPanelTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        self.health = dict(
            enabled=True, adaptive=True, notify=True, processes=True,
            supervised=True, protected=False, watchdog=True, level="normal",
            mode="busy", interval=2, active=["vram"],
            readings=dict(ram=8.93, commit=10.52, vram=96, cpu=74, gpu=69),
            limits=dict(ram=3., commit=4., vram=95, cpu=95, gpu=87),
            enabledRules=dict.fromkeys(("ram", "commit", "cpu", "gpu", "vram"), True),
        )
        self.events = [
            dict(id=str(idx), kind=kind, keys=keys, time=1703763562-idx*185)
            for idx, (kind, keys) in enumerate((
                ("alert", ["vram"]), ("recovered", []), ("restarted", []),
                ("crash", []), ("pressure", ["ram", "commit"]),
            ))
        ]
        self.detail = dict(
            points=[dict(offset=t, ram=round(5.8-0.08*t, 2), commit=round(3.6-0.05*t, 2),
                         vram=96-abs(t), cpu=82, gpu=None if t == -2 else 72)
                    for t in range(-15, 17)],
            processes=[dict(name=name, mb=used) for name, used in
                       (("worker.exe", 8440), ("renderer.exe", 1620), ("editor.exe", 824))],
            code=None,
        )
        self.monitor = Mock()
        self.monitor.state.side_effect = lambda *_: copy.deepcopy(self.health)
        self.monitor.options = self.health
        self.monitor.events.side_effect = lambda: self.events
        self.monitor.detail.side_effect = lambda uid: ({"code": 7, "points": [], "processes": []}
                                                     if uid == "3" else self.detail)
        self.monitor.set_option.side_effect = self.change
        self.ui._health = self.monitor

    def change(self, field, value):
        key, _, metric = field.partition(".")
        if metric:
            self.health["limits" if key == "limit" else "enabledRules"][metric] = value
        else:
            self.health[key] = value
        return True

    def test_lazy_alert_controls_and_escape_preserve_drafts(self):
        self.resize(720, 600)
        self.ui.change("refresh", 0.5)
        initial = copy.deepcopy(self.ui._draft)
        self.click("nav_5")
        self.assertFalse(self.item("healthLoader").property("active"))
        self.click("overviewHealth")
        self.assertTrue(self.item("healthLoader").property("active"))
        self.monitor.events.assert_not_called()
        self.assertEqual(self.item("healthValue_commit").property("text"), "10.52 GiB")
        self.click("healthPlus_ram")
        self.assertEqual(self.health["limits"]["ram"], 3.5)
        self.click("healthMinus_commit")
        self.assertEqual(self.health["limits"]["commit"], 3.5)
        self.click("healthSwitch_rule.gpu")
        self.assertFalse(self.item("healthPlus_gpu").isEnabled())
        self.click("healthSwitch_adaptive")
        self.assertFalse(self.ui.adaptiveEnabled)
        self.click("healthSwitch_enabled")
        self.assertFalse(self.item("healthMinus_cpu").isEnabled())
        self.monitor.set_option.side_effect = lambda *_: False
        self.click("healthSwitch_notify")
        self.assertTrue(self.item("healthSwitch_notify").property("checked"))
        self.assertIn("未能保存", self.item("healthHint").property("text"))
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(65)
        self.assertTrue(self.window.isVisible())
        self.assertFalse(self.item("healthLoader").property("active"))
        self.assertEqual(self.ui._draft, initial)
        self.save.assert_not_called()

    def test_preferences_shortcut_opens_over_a_dark_compact_page(self):
        self.resize(720, 600)
        self.ui.change("theme", "dark")
        self.click("nav_1")
        self.assertIn("显存占用", self.item("preferencesHealth").property("status"))
        self.click("preferencesHealth")
        self.assertEqual(self.item("healthStatus_0").property("text"), "正在预警")
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(65)
        self.assertEqual(self.window.property("page"), 1)
        self.assertFalse(self.item("healthLoader").property("active"))
        self.save.assert_not_called()

    def test_pressure_causes_and_disk_failure_are_visible_without_reopening(self):
        self.window.openHealth()
        QTest.qWait(100)
        self.assertEqual(self.item("healthStatus_0").property("text"), "正在预警")
        self.health.update(protected=True, level="critical", writeError=True)
        self.health["readings"].update(ram=3, commit=0.5)
        self.ui.healthChanged.emit()
        self.assertEqual(self.item("healthStatus_0").property("text"), "提交余量低")
        self.assertIn("无法保存事件", self.item("healthHint").property("text"))
        self.health["readings"].update(ram=5, commit=5)
        self.ui.healthChanged.emit()
        self.assertEqual(self.item("healthStatus_0").property("text"), "等待恢复")
        self.window.hide()
        QTest.qWait(60)
        self.assertFalse(self.item("healthLoader").property("active"))

    def test_direct_replay_missing_samples_and_no_events(self):
        self.resize(720, 600)
        self.ui.change("language", "en")
        self.ui.change("theme", "dark")
        self.window.openIncidents()
        QTest.qWait(100)
        self.assertEqual(self.window.property("page"), 5)
        self.assertEqual(self.item("healthSampleList").property("count"), 32)
        self.assertEqual(self.item("healthProcess_0").property("text"), "worker.exe")
        self.click("healthEvent_3")
        self.assertEqual(self.item("healthSampleList").property("count"), 0)
        self.assertEqual(self.item("healthEventTitle").property("text"), "Unexpected exit")
        self.click("healthEvent_0")
        self.click("refreshEvent")
        self.assertEqual(self.monitor.detail.call_args.args[0], "0")
        self.click("healthAlertsTab")
        for key in ("ram", "commit", "vram", "cpu", "gpu"):
            value = self.item("healthValue_" + key)
            self.assertTrue(value.isVisible())
            self.assertFalse(value.property("truncated"))
        self.events.clear()
        self.ui.incidentsChanged.emit()
        self.click("healthEventsTab")
        self.assertTrue(self.item("healthEmpty").isVisible())
        self.click("closeHealth")
        self.assertFalse(self.item("healthLoader").property("active"))
        self.save.assert_not_called()

    def open_runtime(self):
        self.ui._data.update(cpu_threads=8, runtime_status=dict(
            process_cpu_percent=5, process_rss_mb=106.75, uptime_seconds=39154, sample_ms=24))
        self.window.openHealth()
        QTest.qWait(70)
        self.monitor.events.assert_not_called()
        self.click("healthRuntimeTab")
        self.assertTrue(self.item("healthRuntimePage").isVisible())

    def preview(self, name):
        if os.getenv("DESKTOP_STATS_HEALTH_PREVIEW") == "1":
            folder = fixture.ROOT / "qa-private" / "health-preview"
            folder.mkdir(parents=True, exist_ok=True)
            QTest.qWait(150)
            self.assertTrue(self.window.grabWindow().save(str(folder / (name + ".png"))))

    def test_runtime_reads_app_share_and_selects_latest_recovery_only(self):
        # A more recent unrelated alert is not a recovery. Order is not required.
        self.events.reverse()
        self.click("nav_5")
        self.open_runtime()
        self.assertEqual(self.item("healthApp_cpu").property("text"), "0.63")
        self.assertEqual(self.item("healthApp_memory").property("text"), "106.8")
        self.assertEqual(self.item("healthApp_sample").property("text"), "24.0")
        self.assertEqual(self.item("healthApp_uptime").property("text"), "10:52:34")
        self.assertEqual(self.item("healthGuard_supervisor").property("text"), "运行中")
        self.assertEqual(self.item("healthGuard_recovery").property("text"), "闪退和无响应")
        self.assertEqual(self.item("healthGuard_memory").property("text"), "就绪")
        self.assertIn("内存恢复", self.item("healthRecoveryTime").property("text"))
        self.monitor.detail.assert_not_called()
        self.preview("health-zh")
        self.click("healthLastRecovery")
        self.assertEqual(self.item("healthEventTitle").property("text"), "内存恢复")
        self.assertEqual(self.monitor.detail.call_args.args[0], "1")
        self.click("healthAlertsTab")
        self.assertTrue(self.item("healthValue_cpu").isVisible())
        self.save.assert_not_called()

    def test_runtime_compact_dark_guard_modes_missing_readings_and_empty_history(self):
        self.resize(720, 600)
        self.ui.change("language", "en")
        self.ui.change("theme", "dark")
        self.health.update(protected=True, level="low", watchdog=False)
        self.health["readings"].update(ram=1.2)
        self.events = [row for row in self.events if row["kind"] != "recovered"]
        self.open_runtime()
        self.assertEqual(self.item("healthGuard_recovery").property("text"), "Crash only")
        self.assertEqual(self.item("healthGuard_memory").property("text"), "Protecting")
        self.assertIn("Restarted", self.item("healthRecoveryTime").property("text"))
        for key in ("supervisor", "recovery", "memory"):
            for field in ("healthExplain_", "healthGuard_"):
                self.assertFalse(self.item(field+key).property("truncated"), field+key)
        self.preview("health-dark-en")
        self.events = [row for row in self.events if row["kind"] == "alert"]
        self.ui.incidentsChanged.emit()
        self.assertFalse(self.item("healthLastRecovery").isEnabled())
        self.assertEqual(self.item("healthRecoveryTime").property("text"), "No recovery recorded")
        self.health.update(supervised=False, protected=False, watchdog=True, level="unknown")
        self.ui.healthChanged.emit()
        for key in ("supervisor", "recovery", "memory"):
            self.assertEqual(self.item("healthGuard_"+key).property("text"), "Inactive")
        self.ui._data["time"] = self.now-40
        self.click("healthAlertsTab")
        self.click("healthRuntimeTab")
        for key in ("cpu", "memory", "sample", "uptime"):
            self.assertEqual(self.item("healthApp_"+key).property("text"), "—")
        self.assertEqual(self.item("healthAppSample").property("text"), "Waiting for a sample")
        self.monitor.detail.assert_not_called()
        self.save.assert_not_called()
