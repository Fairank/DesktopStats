"""Run dashboard and bar controls with synthetic inputs and offscreen Qt."""
import copy
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture
from bar_insights import QuotaWindow
from top_bar_config import validate_top_bar


class OverviewTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item

    def test_cooling_compares_recorded_series_and_releases_page(self):
        self.ui._data.update(cpu_fan_rpm=3050, gpu_temp=61, cpu_threads=16,
                             runtime_status=dict(process_cpu_percent=16, process_rss_mb=128))
        self.assertIsNone(self.window.findChild(QObject, "dashboardTick"))
        self.click("nav_5")
        QTest.qWait(80)
        view = self.ui.dashboardSnapshot()
        self.assertEqual(view["process_cpu"], 1)
        self.assertEqual(view["cards"][5]["value"], 3050)
        self.assertTrue(self.window.findChild(QObject, "dashboardTick").property("running"))
        self.click("compareCooling")
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual([call.args[0] for call in self.history.query.call_args_list[-3:]],
                         ["cpu_fan_rpm", "cpu_temp", "gpu_temp"])
        self.assertIsNone(self.window.findChild(QObject, "dashboardTick"))
        self.click("nav_5")
        self.click("overviewMetric_2")
        self.assertEqual(self.history.query.call_args_list[-1].args[0], "ram_percent")
        self.assertFalse(self.ui.dirty)

    def test_compact_overview_retains_scale_and_cooling_actions(self):
        self.window.resize(720, 600)
        self.click("nav_5")
        QTest.qWait(195)
        for index, expected in enumerate([28, 28, 28, 15, 15, 900]):
            graph = self.item(f"overviewSpark_{index}")
            self.assertEqual(graph.property("spanFloor"), expected)
            self.assertGreater(graph.width(), 60)
        for name in ("compareCooling", "overviewMetric_5"):
            button = self.item(name)
            position = button.mapToScene(button.boundingRect().bottomRight())
            self.assertLess(position.y(), self.window.height() - 66)
            self.assertLessEqual(position.x(), self.window.width())
        self.click("compareCooling")
        self.assertEqual(self.window.property("page"), 4)
        self.assertFalse(self.ui.dirty)

    def test_widget_tabs_share_one_preview_and_leave_draft_intact(self):
        self.window.resize(720, 600)
        self.click("nav_0")
        QTest.qWait(195)
        canvas = self.item("contentLayoutEditor")
        self.assertTrue(self.item("widgetMetricList").isVisible())
        self.assertFalse(self.item("widgetSkinPicker").isVisible())
        self.assertLess(canvas.mapToScene(canvas.boundingRect().bottomRight()).y(), 534)
        self.click("widgetLookTab")
        self.assertTrue(canvas.isVisible())
        self.assertTrue(self.item("widgetSkinPicker").isVisible())
        self.assertFalse(self.item("widgetMetricList").isVisible())
        self.assertFalse(self.item("addReadingButton").isVisible())
        self.click("widgetContentsTab")
        self.click("metricSourcesButton")
        self.assertTrue(self.item("widgetPrecision").isVisible())
        self.assertTrue(self.item("inlinePositionSettings").isVisible())
        self.assertFalse(canvas.isVisible())
        self.click("widgetContentsTab")
        self.click("expandCanvasButton")
        self.assertTrue(canvas.isEnabled())
        self.click("widgetMoreTab")
        self.assertFalse(canvas.isEnabled())
        self.assertFalse(self.item("advancedLayoutFields").isVisible())
        self.click("widgetContentsTab")
        self.assertTrue(canvas.isVisible())
        self.assertFalse(self.ui.dirty)

    def test_widget_preview_reflows_without_resetting_the_draft(self):
        self.window.resize(1280, 640)
        self.click("nav_0")
        QTest.qWait(195)
        canvas = self.item("contentLayoutEditor")
        metrics = self.item("widgetMetricList")
        self.assertEqual(canvas.property("viewScale"), 1)
        self.assertEqual(canvas.property("previewLimit"), 1)
        self.assertTrue(self.item("widgetPreviewReset").isVisible())
        self.assertTrue(self.item("widgetSelectedTrend").isVisible())
        self.click("widgetPreviewSmaller")
        self.assertEqual(canvas.property("viewScale"), .75)
        self.click("widgetPreviewLarger")
        self.assertEqual(canvas.property("viewScale"), 1)
        self.assertLess(canvas.mapToScene(canvas.boundingRect().topRight()).x(),
                        metrics.mapToScene(metrics.boundingRect().topLeft()).x())
        self.click("widgetLookTab")
        self.assertFalse(metrics.isVisible())
        self.assertTrue(self.item("widgetSkinPicker").isVisible())
        self.assertTrue(canvas.isVisible())
        self.click("widgetContentsTab")
        self.click("widgetEditLayout")
        self.assertTrue(canvas.isEnabled())
        self.click("expandCanvasButton")
        self.assertFalse(canvas.isEnabled())
        for width, height, side_by_side in ((720, 600, False), (1280, 640, True)):
            self.window.resize(width, height)
            QTest.qWait(195)
            self.assertTrue(metrics.isVisible())
            self.assertTrue(canvas.isVisible())
            self.assertEqual(self.item("widgetEditLayout").isVisible(), side_by_side)
            self.assertEqual(self.item("expandCanvasButton").isVisible(), not side_by_side)
        self.assertFalse(self.ui.dirty)

    def test_theme_choices_and_sensor_availability_filters(self):
        self.window.resize(1280, 640)
        self.click("nav_1")
        QTest.qWait(195)
        initial = self.ui._draft["theme"]
        for theme in ("dark" if initial == "light" else "light", initial):
            self.click("scheme_" + theme)
            self.assertEqual(self.ui._draft["theme"], theme)
        self.click("nav_2")
        QTest.qWait(195)
        results = self.item("sensorResultsList")
        total = results.property("count")
        self.assertGreater(total, 0)
        available = sum(bool(row["available"]) for row in self.ui.sensorRows)
        for name, count in (("availableSensors", available), ("unavailableSensors", total - available),
                            ("allSensors", total)):
            self.click(name)
            self.assertEqual(results.property("count"), count)
        self.assertFalse(self.ui.dirty)

    def test_history_summary_fits_and_sensor_table_returns_to_origin(self):
        for width, height in ((1280, 640), (720, 600)):
            self.window.resize(width, height)
            self.click("nav_4")
            QTest.qWait(195)
            for name in ("historySummaryStats", "historySampleCount"):
                row = self.item(name)
                self.assertTrue(row.isVisible())
                self.assertLess(row.mapToScene(row.boundingRect().bottomRight()).y(), height)
            self.assertFalse(self.item("saveStateText").isVisible())
            self.click("historySourcesButton")
            self.assertTrue(self.item("sensorTable").isVisible())
            self.assertFalse(self.item("applyButton").isVisible())
            self.click("sensorBackButton")
            self.assertEqual(self.window.property("page"), 4)
        self.assertFalse(self.ui.dirty)

    def test_compact_preferences_links_and_sensor_return(self):
        self.window.resize(720, 600)
        self.click("nav_1")
        QTest.qWait(195)
        for name in ("nav_2", "preferenceScenesButton", "backupReview"):
            button = self.item(name)
            self.assertTrue(button.isVisible())
            self.assertGreaterEqual(button.width(), 140)
            self.assertLess(button.mapToScene(button.boundingRect().bottomRight()).y(), 534)
        self.click("nav_2")
        self.assertEqual(self.window.property("page"), 2)
        self.click("sensorBackButton")
        self.assertEqual(self.window.property("page"), 1)
        self.assertFalse(self.ui.dirty)

    def test_stale_missing_and_stopped_are_distinct(self):
        self.ui._data.update(cpu_fan_rpm=0, gpu_fan_rpm=2100)
        self.assertEqual(self.ui.dashboardSnapshot()["cards"][5]["value"], 0)
        self.ui._data.pop("cpu_fan_rpm")
        self.assertEqual(self.ui.dashboardSnapshot()["cards"][5]["metric"], "gpu_fan_rpm")
        self.ui._data["time"] = time.time() - 100
        view = self.ui.dashboardSnapshot()
        self.assertTrue(all(row["value"] is None and not row["points"] for row in view["cards"]))
        self.assertIsNone(view["sample_time"])

    def test_default_bar_inspector_clears_the_footer(self):
        self.window.resize(1280, 640)
        self.click("nav_3")
        QTest.qWait(195)
        inspector = self.item("topBarSelectedInspector")
        self.assertTrue(inspector.isVisible())
        self.assertTrue(self.item("topBarPlacement").isVisible())
        self.assertLess(inspector.mapToScene(inspector.boundingRect().bottomRight()).y(), 580)
        self.assertFalse(self.ui.dirty)

    def test_bar_modes_and_individual_controls_round_trip(self):
        ui = self.ui
        key = "b_cpu_usage"
        ui.changeTopBarItem(key, "style", "icon_value")
        ui.changeTopBarItem(key, "icon_effect", "auto")
        self.assertTrue(ui.setTopBarGroupMetrics(key, ["cpu_usage", "cpu_temp"]))
        self.assertTrue(ui.setIconMotion(key, "cpu_temp", False))
        self.assertFalse(ui.setIconMotion(key, "gpu_temp", False))
        ui.addTopBarMetric("cpu_fan_rpm")
        rows = ui.topBarDraftRows()
        group = next(r for r in rows if r["id"] == key)["group_rows"]
        self.assertEqual([r["motion_paused"] for r in group], [False, True])
        before = copy.deepcopy(ui._draft)
        ui.changeTopBar("motion_mode", "fan")
        ui.changeTopBar("game_mode", True)
        rows = ui.topBarDraftRows()
        self.assertTrue(all(row["motion_paused"] == (row["icon"] != "fan") for row in rows))
        ui.changeTopBar("motion_mode", "static")
        self.assertTrue(all(row["motion_paused"] for row in ui.topBarDraftRows()))
        ui.changeTopBar("motion_mode", "custom")
        ui.changeTopBar("game_mode", False)
        self.assertEqual(ui._draft, before)
        self.assertTrue(ui.setTopBarGroupMetrics(key, ["cpu_usage"]))
        self.assertNotIn("paused_icons", ui._draft["top_bar"]["items"][0]["prefs"])

    def test_layout_import_preserves_live_flags_and_other_edits(self):
        ui = self.ui
        ui.changeTopBar("game_mode", True)
        doc = ui.bar_layout()
        self.assertTrue(all(k not in doc["layout"] for k in ui._BAR_LOCAL))
        ui.changeTopBar("game_mode", False)
        ui.changeTopBar("ai_status", True)
        saved = copy.deepcopy(ui._saved)
        before = copy.deepcopy(ui._draft)
        self.assertTrue(ui.stage_bar_layout(doc))
        self.assertTrue(ui._draft["top_bar"]["game_mode"])
        self.assertTrue(ui._draft["top_bar"]["ai_status"])
        self.assertEqual(ui._saved, saved)
        ui.undoDraft()
        self.assertEqual(before, ui._draft)
        doc["layout"]["ai_status"] = True
        with self.assertRaises(ValueError):
            ui.stage_bar_layout(doc)
        self.assertEqual(before, ui._draft)

    def test_codex_page_receives_profiles_switches_and_unloads(self):
        from codex_activity import project
        now = time.time()
        rows = [
            dict(email="test1@example.org", ok=True, weekly=64, count=0),
            dict(email="test2@example.org", ok=True, weekly=21, five=70, count=0),
        ]
        self.ui._saved["top_bar"]["ai_status"] = True
        self.click("nav_5")
        self.click("overviewCodex")
        svc = self.ui.codexService
        self.assertIs(svc, self.ui.insights)
        self.assertTrue(svc.panel_active)
        self.assertIsNone(svc._stop)
        svc._value = dict(ai=dict(project(rows, now), enabled=True))
        svc.changed.emit()
        QTest.qWait(80)
        self.assertEqual(self.window.property("page"), 6)
        self.assertEqual(self.window.property("codexPanelProfiles"), 2)
        self.window.resize(720, 600)
        QTest.qWait(195)
        first, second = self.item("codexProfile_0"), self.item("codexProfile_1")
        self.assertEqual(first.y(), second.y())
        self.assertLessEqual(first.x() + first.width(), second.x())
        self.click("codexProfile_1")
        self.assertEqual(self.item("codexWorkspace").property("accountIndex"), 1)
        self.click("codexBackToOverview")
        self.assertEqual(self.window.property("codexPanelProfiles"), 0)
        self.assertFalse(svc.panel_active)
        self.assertFalse(self.ui._saved["top_bar"]["enabled"])

    def test_disabled_codex_requires_one_page_read_without_enabling_bar(self):
        self.click("nav_6")
        svc = self.ui.codexService
        self.assertFalse(svc.panel_active)
        self.click("enableCodexPage")
        self.assertTrue(svc.panel_active)
        self.assertFalse(self.ui.dirty)
        self.assertFalse(self.ui._saved["top_bar"]["ai_status"])
        self.window.hide()
        QTest.qWait(80)
        self.assertFalse(svc.panel_active)
        self.assertEqual(self.window.property("codexPanelProfiles"), 0)

    def test_invalid_modes_rejected(self):
        for value in [{"game_mode":1}, {"motion_mode":None}, {"motion_mode":"always"}]:
            with self.assertRaises(ValueError):
                validate_top_bar(value)


class QuotaTests(unittest.TestCase):
    def test_projection_needs_evidence_and_gaps_reset_the_window(self):
        history = QuotaWindow()
        now = time.time()
        def observe(stamp, weekly, reset):
            history.observe(dict(weekly=weekly, checked=stamp, weekly_reset=reset))
            return history.summary(stamp)["forecast"]
        reset = now + 86400
        self.assertFalse(observe(now-3600, 54, reset))
        self.assertFalse(observe(now-1800, 52, reset))
        self.assertTrue(observe(now, 50, reset))
        self.assertFalse(observe(now+7200, 47, reset))
        self.assertFalse(observe(now+9000, 100, reset + 7*86400))
        self.assertFalse(observe(now+10800, 99, reset + 7*86400))
        history.observe(dict(weekly=50, checked=now+12600, weekly_reset=reset, stale=True))
        self.assertEqual(len(history.points), 6)
        self.assertEqual(len(history.summary(now + 10800)["days"]), 7)
