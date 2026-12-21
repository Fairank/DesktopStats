"""Grouped readings and hardware motion on a private offscreen settings window."""

import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class FrostBarTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize
    wheel = fixture.IntegratedWorkspaceTests.wheel

    def box(self, name):
        item = self.item(name)
        self.assertTrue(item.isVisible(), name)
        return item.mapRectToScene(item.boundingRect())

    def test_long_list_scrolls_independently_and_keyboard_reaches_last_reading(self):
        self.ui.change("language", "en")
        for metric in ("net_download", "net_upload", "cpu_fan_rpm", "cpu_power"):
            self.ui.addTopBarMetric(metric)
        self.window.setProperty("page", 3)
        self.resize(1040, 640)
        readings = self.item("barReadingsScroll")
        self.assertTrue(self.item("barReadingsScrollBar").isVisible())
        header = self.box("topBarMetricsHeading")
        last = self.ui.draft["top_bar"]["items"][-1]["id"]
        target = "topBarItem_" + last
        self.item(target).forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(80)
        self.assertGreater(readings.property("contentY"), 0)
        self.assertTrue(self.box("barReadingsScroll").contains(self.box(target)))
        self.assertEqual(self.item("barInspectorScroll").property("contentY"), 0)
        self.assertEqual(self.box("topBarMetricsHeading"), header)
        QTest.keyClick(self.window, Qt.Key_Space)
        QTest.qWait(80)
        self.assertEqual(self.item("topBarSettings").property("selectedItem"), last)
        self.click("topBarPreviewMetric_b_cpu_usage")
        self.assertEqual(readings.property("contentY"), 0)

    def test_grouped_hardware_motion_fits_above_footer_and_keeps_controls_reachable(self):
        self.ui.change("panel_style", "glass")
        self.ui.change("language", "zh-CN")
        self.ui.setTopBarEnabled(True)
        for key in ("b_cpu_temp", "b_gpu_power", "b_battery_percent"):
            self.ui.removeTopBarMetric(key)
        for metric in ("cpu_fan_rpm", "net_download"):
            self.ui.addTopBarMetric(metric)
        for key in ("cpu", "gpu"):
            self.ui.setTopBarGroupMetrics(f"b_{key}_usage", [f"{key}_usage", f"{key}_temp", f"{key}_power"])
        for entry in self.ui.draft["top_bar"]["items"]:
            style = "duplex" if entry["metric"] == "net_download" else "icon_value"
            self.ui.changeTopBarItem(entry["id"], "style", style)
            self.ui.changeTopBarItem(entry["id"], "icon_effect", "auto")
        self.ui._data.update(cpu_fan_rpm=3900, net_download=.27, net_upload=.01)
        self.ui.sensorsChanged.emit()
        self.ui.set_top_bar_status(dict(state="ready", hosts=[dict(visible=True)]))
        self.window.setProperty("page", 3)
        self.resize(1280, 640)
        self.assertTrue(self.item("topBarEnabled").property("checked"))
        self.assertEqual(len(self.ui.draft["top_bar"]["items"]), 5)
        self.assertTrue(self.item("iconMotion_cpu_power").isVisible())
        left, right = self.box("topBarReadingsSurface"), self.box("topBarSelectedInspector")
        self.assertEqual((left.top(), left.bottom()), (right.top(), right.bottom()))
        self.assertAlmostEqual(right.left() - left.right(), 16, delta=1)
        self.assertLessEqual(right.bottom(), self.box("topBarSettingsScroll").bottom() - 15)
        self.assertEqual(self.box("topBarAddMetric").center().y(), self.box("topBarItemRemove").center().y())
        self.assertEqual(self.box("topBarItem_b_cpu_usage").top(), self.box("topBarCurrentStyleSurface").top())
        inspector = self.item("barInspectorScroll")
        self.assertGreater(inspector.property("contentHeight"), inspector.height())
        self.assertTrue(self.item("barInspectorScrollBar").isVisible())
        self.wheel(inspector)
        self.assertGreater(inspector.property("contentY"), 0)
        self.assertEqual(self.item("barReadingsScroll").property("contentY"), 0)
        self.assertEqual(self.box("topBarSelectedInspector"), right)
        self.click("topBarItem_b_gpu_usage")
        self.assertEqual(inspector.property("contentY"), 0)
        source = "topBarInspectorSourceToggle"
        self.item(source).forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(80)
        self.assertTrue(self.box("barInspectorScroll").contains(self.box(source)))
        self.assertEqual(self.box("topBarReadingsSurface"), left)

        self.ui.change("language", "en")
        self.resize(720, 600)
        self.assertFalse(inspector.property("interactive"))
        self.assertEqual(inspector.property("contentY"), 0)
        self.assertGreater(self.box("topBarSelectedInspector").top(), self.box("topBarReadingsSurface").bottom())
        self.item("topBarGroupButton").forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(80)
        self.item(source).forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(80)
        self.assertTrue(self.box("topBarSettingsScroll").contains(self.box(source)))


if __name__ == "__main__":
    unittest.main()
