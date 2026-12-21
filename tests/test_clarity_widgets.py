"""Exercise the widget inspector with the isolated, offscreen workspace."""

import unittest

from PySide6.QtCore import QRectF, Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class ClarityWidgetTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def open_editor(self):
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 0)
        self.resize(1280, 640)

    def box(self, name):
        item = self.item(name)
        self.assertTrue(item.isVisible(), name)
        return item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))

    def test_size_axes_fit_in_both_layouts_and_escape_discards_the_edit(self):
        self.open_editor()
        for width, language, axes in ((1280, "zh-CN", ("宽", "高")), (720, "en", ("W", "H"))):
            self.ui.change("language", language)
            self.resize(width, 640)
            bounds = self.box("widgetControlsSurface")
            for field, label in zip(("widgetWidthInput", "widgetHeightInput"), axes):
                self.assertTrue(bounds.contains(self.box(field)))
                self.assertTrue(self.box(field).contains(self.box(field + "Label")))
                self.assertEqual(self.item(field + "Label").property("text"), label)
            self.assertLess(self.box("widgetHeightInput").right(), self.box("showTitleToggle").left())
        size = self.item("widgetWidthInput")
        original = size.property("text")
        self.click("widgetWidthInput")
        QTest.keyClick(self.window, Qt.Key_A, Qt.ControlModifier)
        QTest.keyClick(self.window, Qt.Key_9)
        self.assertTrue(size.property("userEdited"))
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertEqual(size.property("text"), original)
        self.assertFalse(size.property("userEdited"))
        self.assertFalse(self.ui.scopeDirty["desktop"])
        self.save.assert_not_called()

    def test_background_and_display_options_collapse_independently(self):
        self.open_editor()
        self.click("widgetLookTab")
        self.click("widgetBackgroundToggle")
        self.assertFalse(self.item("widgetSkinPicker").isVisible())
        self.assertTrue(self.box("widgetControlsSurface").contains(self.box("widgetPresentation")))
        self.click("displayOptionsToggle")
        self.assertFalse(self.item("showChartToggle").isVisible())
        self.click("widgetBackgroundToggle")
        self.assertTrue(self.item("widgetSkinPicker").isVisible())
        self.assertFalse(self.item("widgetPresentation").isVisible())
        self.assertFalse(self.ui.scopeDirty["desktop"])
        self.save.assert_not_called()

    def test_single_reading_is_a_label_and_multiple_readings_restore_the_choice(self):
        self.open_editor()
        self.ui.changeWidget("power", "content", ["cpu_power"])
        self.click("widgetRow_power")
        self.click("widgetMoreTab")
        self.assertFalse(self.item("widgetSourceMetric").isVisible())
        self.assertTrue(self.box("widgetControlsSurface").contains(self.box("widgetSingleReading")))
        meta = self.ui.metricInfoFor("power", "cpu_power")
        self.assertEqual(self.item("widgetSingleReading").property("text"), meta["label"])
        self.ui.changeWidget("power", "content", ["cpu_power", "gpu_power"])
        QTest.qWait(70)
        self.assertTrue(self.item("widgetSourceMetric").isVisible())
        self.assertFalse(self.item("widgetSingleReading").isVisible())
        self.save.assert_not_called()
