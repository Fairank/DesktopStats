"""Native editor layout contracts on a private Qt offscreen window."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QRectF
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class EditorAlignmentTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def box(self, name):
        item = self.item(name)
        self.assertTrue(item.isVisible(), name)
        return item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))

    def test_titles_tabs_and_preview_edges_stay_aligned_across_the_two_editors(self):
        for width, height, style, language in (
            (1280, 640, "minimal", "zh-CN"),
            (1040, 680, "glass", "en"),
            (720, 600, "studio", "en"),
        ):
            with self.subTest(width=width, style=style):
                self.ui.change("panel_style", style)
                self.ui.change("language", language)
                self.window.setProperty("page", 0)
                self.resize(width, height)
                title = self.box("widgetTitle")
                tabs = self.box("widgetWorkspaceTabs")
                self.assertFalse(title.intersects(tabs))
                self.assertFalse(self.box("widgetVisibilityToggle").intersects(tabs))
                if width >= 1040:
                    preview = self.box("widgetPreviewStage")
                    panel = self.box("widgetControlsSurface")
                    self.assertAlmostEqual(preview.top(), panel.top(), delta=1)
                    self.assertAlmostEqual(preview.bottom(), panel.bottom(), delta=1)
                    self.assertAlmostEqual(panel.left() - preview.right(), 16, delta=1)
                    self.assertAlmostEqual(panel.width(), preview.width(), delta=1)
                    self.assertAlmostEqual(self.box("widgetEditLayout").center().y(),
                                           self.box("metricSourcesButton").center().y(), delta=1)
                else:
                    self.assertLessEqual(self.box("widgetPreviewStage").bottom(), height-60)
                    self.assertFalse(self.box("widgetLayoutPresets").intersects(self.box("expandCanvasButton")))
                self.window.setProperty("page", 3)
                QTest.qWait(120)
                bar_tabs = self.box("barWorkspaceTabs")
                self.assertAlmostEqual(self.box("topBarTitle").left(), title.left(), delta=1)
                self.assertAlmostEqual(tabs.left(), bar_tabs.left(), delta=1)
                self.assertAlmostEqual(tabs.top(), bar_tabs.top(), delta=1)
                self.assertAlmostEqual(tabs.right(), bar_tabs.right(), delta=1)
                self.assertFalse(self.box("topBarLiveState").intersects(bar_tabs))
                if width >= 1040:
                    strip = self.box("topBarPreviewStage")
                    self.assertAlmostEqual(preview.top(), strip.top(), delta=1)
                    self.assertAlmostEqual(preview.left(), strip.left(), delta=1)
                    self.assertAlmostEqual(panel.right(), strip.right(), delta=1)
                self.assertFalse(self.ui.scopeDirty["desktop"])
                self.assertFalse(self.ui.scopeDirty["topbar"])

    def test_bar_readings_and_inspector_share_heading_and_control_alignment(self):
        self.window.setProperty("page", 3)
        self.resize(1280, 640)
        readings = self.box("topBarReadingsSurface")
        inspector = self.box("topBarSelectedInspector")
        self.assertAlmostEqual(readings.bottom(), inspector.bottom(), delta=1)
        self.assertAlmostEqual(readings.top(), inspector.top(), delta=1)
        self.assertAlmostEqual(self.box("topBarItem_b_cpu_usage").top(),
                               self.box("topBarCurrentStyleSurface").top(), delta=1)
        style = self.box("topBarStyleChooser")
        for name in ("topBarPrecision", "topBarIconEffect", "topBarPlacement"):
            control = self.box(name)
            self.assertAlmostEqual(control.left(), style.left(), delta=1)
            self.assertAlmostEqual(control.right(), style.right(), delta=1)
        self.click("topBarOptionsToggle")
        monitor = self.box("topBarMonitorChoice")
        for name in ("topBarHeightChoice", "topBarSpacing"):
            self.assertAlmostEqual(self.box(name).center().y(), monitor.center().y(), delta=1)
        self.assertFalse(self.ui.dirty)


if __name__ == "__main__":
    unittest.main()
