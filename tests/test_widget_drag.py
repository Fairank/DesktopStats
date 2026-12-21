"""Direct widget resizing in the offscreen draft workspace."""

import copy
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest

from tests import test_workspace_ui as fixture


class WidgetDragTests(unittest.TestCase):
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
        self.ui.changeWidget("power", "show_title", False)
        self.ui.applyLayoutPreset("power", "vertical")
        self.click("widgetRow_power")
        self.canvas = self.item("contentLayoutEditor")

    def press(self, edge="Handle"):
        grip = self.item("widgetCanvasResize" + edge)
        self.assertTrue(grip.isVisible() and grip.isEnabled())
        self.origin = grip.mapToScene(grip.boundingRect().center()).toPoint()
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, self.origin)
        self.assertTrue(self.canvas.property("widgetResizing"))

    def move(self, x, y):
        self.point = self.origin + QPoint(x, y)
        QTest.mouseMove(self.window, self.point)
        QTest.qWait(30)

    def release(self):
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, self.point)
        QTest.qWait(50)
        self.assertFalse(self.canvas.property("widgetResizing"))
        self.save.assert_not_called()

    def test_corner_freezes_zoom_and_commits_once_then_undo_restores_the_draft(self):
        self.click("widgetPreviewSmaller")
        before = copy.deepcopy(self.ui._draft)
        changes = QSignalSpy(self.ui.draftChanged)
        viewport = self.item("workbenchCanvasViewport")
        view = viewport.mapRectToScene(viewport.boundingRect())
        self.assertFalse(self.canvas.isEnabled())
        self.press()
        self.move(30, 24)
        self.move(60, 45)
        self.assertEqual(self.canvas.property("viewScale"), .75)
        self.assertEqual(viewport.mapRectToScene(viewport.boundingRect()), view)
        self.assertIn("280 × 220 px", self.item("widgetSizeStatus").property("text"))
        self.assertEqual(changes.count(), 0)
        self.assertEqual(self.ui._draft, before)
        self.release()
        self.assertEqual(changes.count(), 1)
        prefs = self.ui._draft["widgets"]["power"]
        self.assertEqual((prefs["width"], prefs["height"], prefs["layout_mode"]), (280, 220, "vertical"))
        self.assertTrue(self.ui.undoDraft())
        self.assertEqual(self.ui._draft, before)

    def test_narrow_appearance_edges_cancel_return_to_origin_and_lock_axis(self):
        self.resize(720, 600)
        self.click("widgetLookTab")
        changes = QSignalSpy(self.ui.draftChanged)
        before = self.ui.widgetDimensions("power")
        self.press("Right")
        self.move(40, 22)
        self.assertEqual(self.canvas.property("designHeight"), before["height"])
        self.assertGreater(self.canvas.property("designWidth"), before["width"])
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertFalse(self.canvas.property("widgetResizing"))
        self.release()
        self.assertTrue(self.window.isVisible())
        self.press()
        self.move(55, 60)
        self.move(0, 0)
        self.release()
        self.assertEqual(changes.count(), 0)
        self.press("Bottom")
        self.move(20, 38)
        self.assertIn("200 × ", self.item("widgetCompactSizeStatus").property("text"))
        self.release()
        self.assertEqual(changes.count(), 1)
        after = self.ui.widgetDimensions("power")
        self.assertEqual(after["width"], before["width"])
        self.assertGreater(after["height"], before["height"])

    def test_auto_reflows_live_and_explicit_manual_positions_survive_resizing(self):
        self.click("layoutPreset_card")
        self.assertEqual(self.ui._draft["widgets"]["power"]["layout_mode"], "auto")
        self.assertEqual(self.canvas.property("gridLabel"), "2 行 × 2 列")
        self.press()
        self.move(280, -48)
        self.assertEqual(self.canvas.property("gridLabel"), "1 行 × 4 列")
        view = self.item("workbenchCanvasViewport")
        board = self.item("workbenchArtboard")
        self.assertTrue(view.mapRectToScene(view.boundingRect()).contains(board.mapRectToScene(board.boundingRect())))
        self.move(-40, 160)
        self.assertEqual(self.canvas.property("gridLabel"), "4 行 × 1 列")
        self.assertTrue(view.mapRectToScene(view.boundingRect()).contains(board.mapRectToScene(board.boundingRect())))
        self.assertEqual(self.canvas.property("viewScale"), 1)
        self.release()
        self.ui.changeWidget("power", "layout_mode", "manual")
        QTest.qWait(60)
        before = copy.deepcopy(self.ui._draft["widgets"]["power"]["metric_positions"])
        self.assertTrue(before)
        self.press()
        self.move(50, 20)
        self.release()
        prefs = self.ui._draft["widgets"]["power"]
        self.assertEqual(prefs["layout_mode"], "manual")
        self.assertEqual(prefs["metric_positions"], before)

    def test_expanded_editor_keeps_the_original_corner_handle(self):
        self.click("widgetEditLayout")
        self.assertTrue(self.canvas.isEnabled())
        self.assertFalse(self.item("widgetCanvasResizeRight").isVisible())
        self.press()
        self.move(38, 24)
        self.release()
        self.assertEqual(self.ui.widgetDimensions("power")["width"], 238)

    def test_explicit_row_keeps_its_layout_when_resized_in_the_narrow_editor(self):
        self.resize(720, 600)
        self.click("layoutPreset_horizontal")
        before = self.ui.widgetDimensions("power")
        self.press("Right")
        self.move(-30, 0)
        self.release()
        prefs = self.ui._draft["widgets"]["power"]
        self.assertEqual(prefs["form"], "bar")
        self.assertLess(self.ui.widgetDimensions("power")["width"], before["width"])
        self.assertEqual(self.item("widgetLayoutPresets").property("value"), "horizontal")
