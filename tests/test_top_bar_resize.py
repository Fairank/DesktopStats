"""No live devices. Exercise width persistence, actual QML grip gestures and alert overflow."""
import copy
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import native_controller as controls
from stats_config import DEFAULT
from tests import test_top_bar_runtime as bars
from top_bar_config import screen_defaults, screen_rows, validate_top_bar
from top_bar_layout import MetricItem, PixelRect, highlight_rows, load_level, plan_top_bar


class WidthTransactions(unittest.TestCase):
    def setUp(self):
        config = copy.deepcopy(DEFAULT)
        config["top_bar"]["screen_layouts"] = {"other": screen_defaults(config)}
        with patch.object(controls, "load", return_value=config):
            self.ui = controls.Controller()
        self.key = config["top_bar"]["items"][0]["id"]

    def test_live_width_keeps_unrelated_drafts_and_withholds_dirty_bar(self):
        self.ui.change("refresh", .25)
        previous = self.ui._saved["refresh"]
        with patch.object(controls, "save") as save:
            self.assertTrue(self.ui.resizeLiveTopBarMetric(self.key, 180))
            self.assertEqual(self.ui._saved["refresh"], previous)
            self.assertEqual(self.ui._draft["refresh"], .25)
            self.assertEqual(self.ui.topBarRows()[0]["width_dip"], 180)
            self.assertTrue(self.ui.setTopBarWidth(self.key, 128))
            self.assertFalse(self.ui.resizeLiveTopBarMetric(self.key, 80))
            self.assertEqual(self.ui._draft["top_bar"]["items"][0]["prefs"]["width_dip"], 128)
            self.assertEqual(self.ui.topBarRows()[0]["width_dip"], 180)
            self.assertEqual(save.call_count, 1)

    def test_screen_override_reset_and_invalid_targets(self):
        with patch.object(controls, "save") as save:
            resize = self.ui.resizeLiveTopBarMetric
            self.assertTrue(resize(self.key, 160))
            self.assertFalse(resize("missing", 200))
            self.assertFalse(resize(self.key, 200, "unknown"))
            self.assertTrue(resize(self.key, 200, "other"))
            layout = self.ui._saved["top_bar"]["screen_layouts"]["other"]
            self.assertEqual(screen_rows(self.ui.topBarRows(), layout)[0]["width_dip"], 200)
            self.assertTrue(resize(self.key, 0, "other"))
            layout = self.ui._saved["top_bar"]["screen_layouts"]["other"]
            self.assertEqual(screen_rows(self.ui.topBarRows(), layout)[0]["width_dip"], 0)
            self.assertEqual(self.ui.topBarRows()[0]["width_dip"], 160)
            self.assertTrue(resize(self.key, 0))
            self.assertNotIn("width_dip", self.ui.topBarRows()[0])
            self.assertEqual(save.call_count, 4)

    def test_malformed_widths_rejected_for_screen_and_global(self):
        for width in (True, False, 39, -1, 1025, "70", 80.5, float("nan")):
            for local in (False, True):
                bar = copy.deepcopy(self.ui._saved["top_bar"])
                target = (bar["screen_layouts"]["other"]["entries"][0] if local
                          else bar["items"][0]["prefs"])
                target["width_dip"] = width
                with self.assertRaises(ValueError):
                    validate_top_bar(bar)


class AlertLayout(unittest.TestCase):
    def test_alerts_only_replace_visible_items_on_overflow(self):
        items = [MetricItem(str(i), 52, "left" if i % 2 else "right", i in (4, 5)) for i in range(6)]
        for dpi in (96, 120, 144, 192):
            def plan(width):
                return plan_top_bar(PixelRect(-int(width * dpi / 96), -120, 0, 100), dpi=dpi, items=items)
            self.assertEqual([item.id for item in plan(660).items], list("012345"))
            narrow = plan(355)
            self.assertEqual([item.id for item in narrow.items], list("045"))
            self.assertEqual(narrow.overflow_ids, tuple("123"))
            rects = sorted([narrow.menu_hit, narrow.overflow_hit] + [v.rect for v in narrow.items],
                           key=lambda box: box.left)
            self.assertTrue(all(a.right <= b.left for a, b in zip(rects, rects[1:])))
            self.assertEqual([item.id for item in items], list("012345"))

    def test_oversize_alarm_does_not_hide_fitting_alarm(self):
        items = [MetricItem("huge", 900, priority=True), MetricItem("small", 55, priority=True)]
        plan = plan_top_bar(PixelRect(0, 0, 210, 120), dpi=96, items=items)
        self.assertEqual([item.id for item in plan.items], ["small"])
        self.assertEqual(plan.overflow_ids, ("huge",))

    def test_health_rules_groups_device_isolation_and_stale_samples(self):
        health = dict(active=["gpu"], limits={"gpu": 75, "cpu": 80}, enabled=True)
        hot = dict(metric="gpu_temp", unit="°F", available=True, numeric_value=167)
        cool = dict(metric="cpu_temp", unit="°C", available=True, numeric_value=50)
        self.assertEqual(load_level(hot, health), 2)
        self.assertEqual(load_level(hot, health, primary_gpu=False), 1)
        self.assertEqual(load_level(dict(hot, numeric_value=90), health, primary_gpu=False), 0)
        self.assertEqual(load_level(hot, dict(health, enabled=False)), 0)
        self.assertEqual(load_level(hot, dict(health, enabledRules={"gpu": False})), 0)
        self.assertEqual(load_level(dict(hot, display_stale=True), health), 0)
        self.assertEqual(load_level(dict(cool, numeric_value=77), health), 1)
        rows = [dict(id="group", grouped=True, group_rows=[hot, cool])]
        marked = highlight_rows(rows, {}, health, [])
        self.assertEqual(marked[0]["load_level"], 2)
        self.assertNotIn("load_level", marked[0]["group_rows"][1])
        self.assertNotIn("load_level", hot)
        self.assertNotIn("load_level", rows[0])

    def test_load_hysteresis_and_independent_memory_protection(self):
        row = dict(available=True, metric="cpu_usage", numeric_value=90)
        self.assertEqual(load_level(row, {}), 1)
        self.assertEqual(load_level(dict(row, numeric_value=82), {}, previous=1), 1)
        self.assertEqual(load_level(dict(row, numeric_value=74), {}, previous=1), 0)
        health = dict(enabled=False, protected=True, readings=dict(ram=1.1, commit=12))
        self.assertEqual(load_level(dict(row, metric="ram_percent"), health), 2)
        self.assertEqual(load_level(dict(row, metric="commit_free_gb"), health), 0)


class WidthRuntime(unittest.TestCase):
    setUpClass = classmethod(bars.TopBarRuntimeTests.setUpClass.__func__)
    setUp = bars.TopBarRuntimeTests.setUp

    def test_guard_ticks_schedule_no_extra_projection_until_alarm_changes(self):
        self.controller.healthState = dict(active=[], limits={"cpu": 92}, readings={"cpu": 52})
        self.manager.apply(bars.config())
        calls = self.controller.calls
        self.controller.healthState["readings"]["cpu"] = 72
        self.manager._health_changed()
        self.assertFalse(self.manager._rows_timer.isActive())
        self.controller.healthState["active"].append("cpu")
        self.manager._health_changed()
        self.assertTrue(self.manager._rows_timer.isActive())
        self.assertEqual(self.controller.calls, calls)

    def test_two_screens_use_distinct_logical_widths_and_same_readings(self):
        config = bars.config(mode="all")
        self.controller.rows[0]["width_dip"] = 160
        config["top_bar"]["screen_layouts"] = {
            "DISPLAY2": dict(height=32, spacing=12, glass_transparency=45,
                             entries=[dict(id="b_0", placement="left", visible=True, width_dip=213)])}
        self.manager.apply(config)
        self.assertEqual(self.manager.hosts["DISPLAY1"].state.rows[0]["width"], 160)
        second = self.manager.hosts["DISPLAY2"]
        self.assertAlmostEqual(second.state.rows[0]["width"], 213, delta=.7)
        with patch.object(self.controller, "resizeLiveTopBarMetric", create=True, return_value=True) as resize:
            self.assertTrue(second.state.resizeMetric("b_0", 192))
            resize.assert_called_once_with("b_0", 192, screen="DISPLAY2")

    def test_layout_updates_on_confirmed_alarm_and_reverts_in_saved_order(self):
        config = bars.config()
        for row in self.controller.rows:
            row["width_dip"] = 350
        self.controller.rows[-1].update(metric="cpu_temp", unit="°C", numeric_value=90)
        self.controller.healthState = dict(active=[], limits={"cpu": 88})
        self.manager.apply(config)
        host = self.manager.hosts["DISPLAY1"]
        original = [r["id"] for r in host.state.rows]
        self.assertIn("b_5", host.overflow_ids)
        self.controller.healthState["active"] = ["cpu"]
        self.manager.update_rows()
        self.assertNotIn("b_5", host.overflow_ids)
        self.assertEqual(host.state.rows[-1]["load_level"], 2)
        self.controller.healthState["active"] = []
        self.manager.update_rows()
        self.assertEqual([r["id"] for r in host.state.rows], original)


class ResizeGesture(unittest.TestCase):
    setUpClass = classmethod(bars.QmlTopBarTests.setUpClass.__func__)
    setUp = bars.QmlTopBarTests.setUp
    tearDown = bars.QmlTopBarTests.tearDown
    visual = staticmethod(bars.QmlTopBarTests.visual)
    metric = bars.QmlTopBarTests.metric

    def test_left_group_resizes_in_the_opposite_direction(self):
        config = bars.config()
        for item in config["top_bar"]["items"][:2]:
            item["prefs"]["placement"] = "left"
        self.manager.apply(config)
        window, metric = self.host.window, self.metric()
        width, left, peer = metric.width(), metric.x(), self.metric("b_1").x()
        point = QPoint(round(metric.x()+width-2), 16)
        end = point + QPoint(24, 0)
        with patch.object(self.manager, "resize_metric", return_value=True) as resize:
            QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, point)
            QTest.mouseMove(window, end, 15)
            self.assertAlmostEqual(metric.width(), width+24, delta=1)
            self.assertEqual(metric.x(), left)
            self.assertAlmostEqual(self.metric("b_1").x(), peer+24, delta=1)
            QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
            resize.assert_called_once_with("b_0", round(width+24), None)

    def test_alert_color_and_accessible_hint_change_without_recreating_delegate(self):
        target = self.metric()
        self.controller.rows[0].update(metric="cpu_temp", numeric_value=87, unit="°C", value="87°C")
        self.controller.healthState = dict(active=[], limits={"cpu": 90})
        self.manager.update_rows()
        self.assertEqual(target.property("loadHint"), "High load")
        def color():
            pending = list(target.childItems())
            while pending:
                item = pending.pop()
                if item.objectName() == "topBarContentValue" and item.isVisible():
                    return item.property("color").name()
                pending.extend(item.childItems())
            self.fail("Missing value text")
        self.assertEqual(color(), "#965100")
        self.controller.healthState["active"] = ["cpu"]
        self.manager.update_rows()
        self.assertIs(self.metric(), target)
        self.assertEqual(target.property("loadHint"), "Active resource alert")
        self.assertEqual(color(), "#ba2435")
        self.controller.rows[0]["display_stale"] = True
        self.manager.update_rows()
        self.assertEqual(target.property("loadHint"), "")
        self.assertNotEqual(color(), "#ba2435")

    def test_resize_holds_outer_edge_and_commits_once_on_release(self):
        window, metric = self.host.window, self.metric("b_1")
        point = QPoint(round(metric.x()+2), 16)
        end = point - QPoint(38, 0)
        width, right, peer = metric.width(), metric.x()+metric.width(), self.metric().x()
        with patch.object(self.manager, "resize_metric", return_value=True) as resize:
            QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, point)
            QTest.mouseMove(window, end, 15)
            self.assertTrue(window.property("resizing"))
            self.assertFalse(window.property("dragging"))
            self.assertAlmostEqual(metric.width(), width+38, delta=1)
            self.assertAlmostEqual(metric.x()+metric.width(), right, delta=1)
            self.assertAlmostEqual(self.metric().x(), peer-38, delta=1)
            resize.assert_not_called()
            QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
            resize.assert_called_once_with("b_1", round(width+38), None)
            self.assertFalse(window.property("dragHeld"))

    def test_double_click_resets_and_right_click_cancels(self):
        window = self.host.window
        point = QPoint(round(self.metric().x()+2), 16)
        with patch.object(self.manager, "resize_metric", return_value=True) as resize:
            QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
            resize.assert_called_once_with("b_0", 0, None)
            resize.reset_mock()
            QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, point)
            end = point - QPoint(20, 0)
            QTest.mouseMove(window, end, 15)
            QTest.mousePress(window, Qt.RightButton, Qt.NoModifier, end)
            QTest.mouseRelease(window, Qt.RightButton, Qt.NoModifier, end)
            QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
            resize.assert_not_called()
            self.assertFalse(window.property("dragHeld"))
