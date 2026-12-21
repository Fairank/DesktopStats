"""Widget panel layout and interaction checks on an isolated offscreen window."""

import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class FrostWidgetTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize
    wheel = fixture.IntegratedWorkspaceTests.wheel
    settle_scroll = fixture.IntegratedWorkspaceTests.settle_scroll

    def box(self, name):
        item = self.item(name)
        self.assertTrue(item.isVisible(), name)
        return item.mapRectToScene(item.boundingRect())

    def open_widgets(self):
        self.ui.change("panel_style", "glass")
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 0)
        self.resize(1280, 640)

    def test_aligned_split_panels_and_form_controls_on_each_tab(self):
        self.open_widgets()
        for tab in ("widgetContentsTab", "widgetLookTab", "widgetMoreTab"):
            self.click(tab)
            left = self.box("widgetPreviewStage")
            right = self.box("widgetControlsSurface")
            self.assertEqual((left.top(), left.bottom()), (right.top(), right.bottom()))
            self.assertEqual(left.top(), 78)
            self.assertEqual(right.left() - left.right(), 16)
            self.assertAlmostEqual(left.width(), right.width(), delta=1)
            self.assertLessEqual(right.bottom(), self.box("widgetWorkspaceScroll").bottom() - 16)
            if tab == "widgetContentsTab":
                self.assertEqual(self.box("metricListRow_cpu_temp").height(), 44)
                self.assertEqual(self.box("metricSourcesButton").center().y(),
                                 self.box("widgetEditLayout").center().y())
            elif tab == "widgetLookTab":
                self.assertTrue(right.contains(self.box("widgetPresentation")))
                self.assertTrue(right.contains(self.box("showChartToggle")))
        precision = self.box("widgetPrecision")
        for name in ("widgetTemperatureUnit", "widgetDock", "widgetLayer"):
            choice = self.box(name)
            self.assertEqual((choice.left(), choice.right()), (precision.left(), precision.right()))
            self.assertEqual(choice.height(), 34)
        self.assertEqual(precision.right(), right.right() - 16)
        self.assertGreaterEqual(right.bottom() - self.box("desktopDefaultsToggle").bottom(), 12)
        self.assertFalse(self.ui.scopeDirty["desktop"])

    def test_defaults_scroll_separately_and_keyboard_focus_follows_narrow_reflow(self):
        self.open_widgets()
        self.click("widgetMoreTab")
        preview = self.box("widgetPreviewStage")
        inner = self.item("widgetInspectorScroll").property("contentItem")
        outer = self.item("widgetWorkspaceScroll").property("contentItem")
        self.click("desktopDefaultsToggle")
        QTest.qWait(100)
        self.assertGreater(inner.property("contentY"), 0)
        self.assertTrue(self.box("widgetControlsSurface").contains(self.box("globalSkinPicker")))
        self.wheel(self.item("widgetInspectorScroll"))
        self.settle_scroll(inner)
        self.assertEqual(outer.property("contentY"), 0)
        self.assertEqual(self.box("widgetPreviewStage"), preview)
        self.item("widgetPrecision").forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(70)
        self.assertTrue(self.box("widgetInspectorScroll").contains(self.box("widgetPrecision")))
        self.ui.change("language", "en")
        self.resize(720, 600)
        self.assertFalse(self.item("widgetPreviewStage").isVisible())
        self.assertEqual(inner.property("contentY"), 0)
        self.item("rearrangeButton").forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(70)
        self.assertGreater(outer.property("contentY"), 0)
        self.assertTrue(self.box("widgetWorkspaceScroll").contains(self.box("rearrangeButton")))
        self.click("widgetContentsTab")
        self.assertEqual(outer.property("contentY"), 0)
        self.assertTrue(self.item("widgetPreviewStage").isVisible())
        self.assertFalse(self.ui.scopeDirty["desktop"])
        self.save.assert_not_called()

    def test_long_network_units_fit_and_overflow_has_a_persistent_scrollbar(self):
        self.open_widgets()
        self.ui._data.update(cpu_power=29.4, net_download=0., gpu_power=21.1,
                             gpus={"0": dict(gpu_usage=36, gpu_temp=65, gpu_power=21.1)})
        self.ui.changeWidget("power", "content", ["cpu_power", "gpu_power", "net_download"])
        self.click("widgetRow_power")
        value = self.item("metricListValue_net_download")
        self.assertIn("MB/s", value.property("text"))
        self.assertFalse(value.property("truncated"))
        self.click("widgetMoreTab")
        panel = self.box("widgetControlsSurface")
        self.assertLessEqual(self.box("desktopDefaultsToggle").bottom(), panel.bottom()-8)
        self.resize(1280, 600)
        self.assertTrue(self.item("widgetInspectorScrollBar").isVisible())
        viewport = self.item("widgetInspectorScroll").property("contentItem")
        self.wheel(self.item("widgetInspectorScroll"))
        self.settle_scroll(viewport)
        self.assertGreater(viewport.property("contentY"), 0)
        self.assertTrue(self.box("widgetControlsSurface").contains(self.box("desktopDefaultsToggle")))
        self.click("widgetContentsTab")
        self.assertFalse(self.item("widgetInspectorScrollBar").isVisible())

    def test_power_readings_can_be_inspected_without_changing_the_widget(self):
        self.open_widgets()
        self.click("widgetRow_power")
        self.click("widgetMoreTab")
        self.assertTrue(self.box("widgetControlsSurface").contains(self.box("widgetDock")))
        self.assertTrue(self.item("widgetHealthDisclosure").isEnabled())
        canvas = self.item("contentLayoutEditor")
        metric = canvas.property("selectedMetric")
        self.click("widgetSourceMetric")
        QTest.keyClick(self.window, Qt.Key_Down)
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(40)
        self.assertNotEqual(canvas.property("selectedMetric"), metric)
        self.click("widgetHealthDisclosure")
        self.assertTrue(self.item("widgetMissingReason_0").property("text"))
        self.click("widgetHealthDisclosure")
        self.click("inlineDataSettings")
        self.assertFalse(self.item("widgetPrecision").isVisible())
        self.click("widgetContentsTab")
        self.click("metricSourcesButton")
        self.assertTrue(self.item("widgetPrecision").isVisible())
        self.assertFalse(self.ui.scopeDirty["desktop"])
        self.save.assert_not_called()
