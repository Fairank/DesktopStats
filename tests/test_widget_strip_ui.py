"""Thin widget previews, edited on the isolated QPA offscreen surface."""

import copy
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest

from tests import test_workspace_ui as fixture


class WidgetStripTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 0)
        self.resize(1280, 640)
        self.ui.changeWidget("power", "content", ["cpu_power", "gpu_power", "net_download", "cpu_temp"])
        self.ui.applyLayoutPreset("power", "auto")
        self.ui.changeWidget("power", "show_title", True)
        self.ui.changeWidget("power", "chart", True)
        self.ui.setWidgetDimensions("power", 200, 160)
        self.click("widgetRow_power")
        self.canvas = self.item("contentLayoutEditor")

    def drag(self, edge, x, y, *, cancel=False):
        grip = self.item("widgetCanvasResize" + edge)
        self.assertTrue(grip.isVisible() and grip.isEnabled(), edge)
        origin = grip.mapToScene(grip.boundingRect().center()).toPoint()
        self.assertTrue(self.window.contentItem().boundingRect().contains(origin))
        zoom = self.canvas.property("viewScale")
        signals = QSignalSpy(self.ui.draftChanged)
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, origin)
        self.assertTrue(self.canvas.property("widgetResizing"), edge)
        end = origin + QPoint(x, y)
        QTest.mouseMove(self.window, end)
        QTest.qWait(40)
        self.assertEqual(self.canvas.property("viewScale"), zoom)
        self.assertEqual(signals.count(), 0)
        if cancel:
            QTest.keyClick(self.window, Qt.Key_Escape)
            self.assertFalse(self.canvas.property("widgetResizing"))
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, end)
        QTest.qWait(70)
        self.assertEqual(signals.count(), 0 if cancel else 1)
        self.assertFalse(self.canvas.property("widgetResizing"))
        self.save.assert_not_called()

    def enter_height(self, number):
        self.click("widgetHeightInput")
        QTest.keyClick(self.window, Qt.Key_A, Qt.ControlModifier)
        for digit in str(number):
            QTest.keyClick(self.window, getattr(Qt, "Key_" + digit))
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(80)

    def test_square_to_minimum_strip_and_back_keeps_title_and_chart_settings(self):
        before = copy.deepcopy(self.ui._draft)
        self.drag("Bottom", 0, -180, cancel=True)
        self.assertEqual(self.ui._draft, before)
        self.drag("Bottom", 0, -180)
        self.assertTrue(self.canvas.property("strip"))
        self.assertEqual(self.ui.widgetDimensions("power")["height"], 16)
        self.assertEqual(self.item("widgetHeightInput").property("text"), "16")
        self.assertTrue(self.item("widgetStripTitleNote").isVisible())
        self.assertTrue(self.item("showTitleToggle").property("checked"))
        self.assertEqual(self.canvas.property("gridLabel"), "1 行 × 4 列")
        self.click("widgetLookTab")
        self.assertTrue(self.item("widgetStripDisplayNote").isVisible())
        self.assertTrue(self.item("showChartToggle").property("checked"))
        self.drag("Bottom", 0, 160)
        self.assertFalse(self.canvas.property("strip"))
        self.assertFalse(self.item("widgetStripDisplayNote").isVisible())
        self.click("widgetContentsTab")
        self.assertFalse(self.item("widgetStripTitleNote").isVisible())
        self.assertTrue(self.item("showTitleToggle").property("checked"))
        self.assertTrue(self.ui.undoDraft())
        self.assertTrue(self.ui.undoDraft())
        self.assertEqual(self.ui._draft, before)

    def test_height_input_zooms_a_short_strip_without_zooming_normal_widgets(self):
        self.ui.changeWidget("power", "content", ["cpu_power"])
        self.enter_height(16)
        self.assertEqual(self.canvas.property("designHeight"), 16)
        self.assertGreater(self.canvas.property("viewScale"), 1)
        self.assertLessEqual(self.canvas.property("viewScale"), 2)
        self.click("widgetPreviewReset")
        self.assertEqual(self.canvas.property("viewScale"), 1)
        self.click("widgetPreviewLarger")
        self.assertGreater(self.canvas.property("viewScale"), 1)
        self.enter_height(120)
        self.assertEqual(self.canvas.property("designHeight"), 120)
        self.assertEqual(self.canvas.property("viewScale"), 1)
        self.save.assert_not_called()

    def test_three_readings_fit_at_native_size_with_access_to_manual_layout(self):
        self.ui.changeWidget("power", "content", ["cpu_power", "gpu_power", "net_download"])
        self.click("layoutPreset_horizontal")
        self.assertEqual(self.item("widgetPreviewReset").property("text"), "100%")
        self.click("widgetEditLayout")
        self.click("manualLayoutToggle")
        self.assertFalse(self.canvas.property("strip"))
        self.assertTrue(self.canvas.property("manual"))
        self.assertGreater(self.canvas.property("designHeight"), 24)
        self.click("undoDraftButton")
        self.assertTrue(self.canvas.property("strip"))
        self.assertFalse(self.canvas.property("manual"))
        self.save.assert_not_called()

    def test_wide_strip_has_separate_edge_and_corner_targets_in_both_editors(self):
        self.resize(720, 600)
        self.click("layoutPreset_horizontal")
        self.enter_height(16)
        self.assertTrue(self.ui.setWidgetDimensions("power", 1250, 16))
        QTest.qWait(70)
        self.assertLess(self.item("workbenchArtboard").height(), 10)
        metric = self.item("layoutMetric_cpu_power")
        QTest.mouseMove(self.window, metric.mapToScene(metric.boundingRect().center()).toPoint())
        QTest.qWait(60)
        hint = self.item("widgetStripReadingHint")
        self.assertTrue(hint.isVisible())
        self.assertIn(self.ui.metricInfoFor("power", "cpu_power")["label"], hint.property("text"))
        self.assertIn(self.ui.readingFor("power", "cpu_power"), hint.property("text"))
        self.assertGreaterEqual(self.item("widgetCanvasResizeRight").height(), 16)
        self.drag("Right", -40, 12)
        narrow = self.ui.widgetDimensions("power")
        self.assertLess(narrow["width"], 1250)
        self.assertEqual(narrow["height"], 16)
        self.drag("Handle", 20, 30, cancel=True)
        self.assertEqual(self.ui.widgetDimensions("power"), narrow)
        self.click("expandCanvasButton")
        self.assertTrue(self.canvas.isEnabled())
        self.drag("Bottom", 15, 32)
        taller = self.ui.widgetDimensions("power")
        self.assertEqual(taller["width"], narrow["width"])
        self.assertGreater(taller["height"], 16)
        self.click("expandCanvasButton")
        self.assertFalse(self.canvas.isEnabled())
        self.drag("Bottom", 0, -75)
        self.assertEqual(self.ui.widgetDimensions("power")["height"], 16)

    def test_switching_to_a_column_leaves_strip_mode(self):
        self.click("layoutPreset_horizontal")
        self.enter_height(16)
        self.assertTrue(self.canvas.property("strip"))
        self.click("layoutPreset_vertical")
        self.assertFalse(self.canvas.property("strip"))
        self.assertGreater(self.canvas.property("designHeight"), 16)
        self.assertEqual(self.ui._draft["widgets"]["power"]["layout_mode"], "vertical")
        self.save.assert_not_called()
