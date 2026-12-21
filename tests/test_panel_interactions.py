"""Offscreen checks for panel previews, alignment and button motion."""

import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class PanelInteractionTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    resize = fixture.IntegratedWorkspaceTests.resize

    def test_preview_across_pages_save_and_restore(self):
        self.ui.changeTopBar("game_mode", True)
        self.click("nav_1")
        self.click("panelStyle_studio")
        self.assertTrue(self.item("panelStyle_studio").property("chosen"))
        self.assertEqual(self.ui.theme, "light")
        self.click("nav_5")
        self.assertEqual(self.window.property("panelPresentation"), "studio")
        self.click("nav_1")
        self.click("revertButton")
        self.assertEqual(self.window.property("panelPresentation"), "minimal")
        self.save.assert_not_called()
        self.click("panelStyle_glass")
        self.click("applyButton")
        self.assertEqual(self.ui.saved["panel_style"], "glass")
        self.assertEqual(self.ui.scopeDirty, dict(preferences=False, desktop=False, topbar=True))

    def test_styles_and_metrics_use_equal_columns_at_both_sizes(self):
        for size in [(1280, 760), (720, 600)]:
            self.resize(*size)
            self.click("nav_1")
            options = [self.item("panelStyle_" + key) for key in ("minimal", "studio", "glass")]
            for item in options:
                self.assertTrue(item.isVisible())
                self.assertAlmostEqual(item.width(), options[0].width(), delta=1)
                self.assertEqual(item.y(), options[0].y())
            self.click("nav_5")
            for n in range(3):
                load = self.item(f"overviewMetric_{n}")
                cooling = self.item(f"overviewMetric_{n + 3}")
                self.assertEqual(load.width(), cooling.width())
                self.assertAlmostEqual(load.mapToScene(load.boundingRect().center()).x(),
                                       cooling.mapToScene(cooling.boundingRect().center()).x(), delta=1)

    def test_resize_immediately_after_discarding_the_last_draft(self):
        self.click("nav_1")
        self.resize(720, 600)
        self.ui.change("refresh", .5)
        QTest.qWait(240)
        self.assertTrue(self.ui.dirty)
        self.ui.revertPreferencesDraft()
        self.resize(1280, 760)
        self.assertFalse(self.ui.dirty)
        self.assertGreater(self.item("panelStyle_studio").height(), 100)

    def test_press_animates_only_paint_and_respects_reduced_motion(self):
        self.click("nav_1")
        button = self.item("panelStyle_minimal")
        layer = button.property("contentItem")
        center = button.mapToScene(button.boundingRect().center()).toPoint()
        scales = []
        layer.scaleChanged.connect(lambda: scales.append(layer.scale()))
        for motion in [True, False]:
            scales.clear()
            self.ui.set_motion_enabled(motion)
            QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, center)
            QTest.qWait(125)
            self.assertTrue(button.property("down"))
            self.assertEqual(button.scale(), 1)
            self.assertEqual(button.mapToScene(button.boundingRect().center()).toPoint(), center)
            if motion:
                self.assertLess(layer.scale(), 1)
                self.assertGreaterEqual(layer.scale(), .965)
            else:
                self.assertEqual(layer.scale(), 1)
            QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, center)
            QTest.qWait(410)
            self.assertAlmostEqual(layer.scale(), 1)
            if motion:
                self.assertGreater(max(scales), 1)
                self.assertLess(max(scales), 1.01)
            else:
                self.assertTrue(all(scale == 1 for scale in scales))
