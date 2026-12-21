"""Test the reader-facing names, layout and interactions on offscreen Qt windows."""
import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class EditorClarityTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 0)
        self.ui.changeWidget("power", "content", ["cpu_power", "gpu_power", "net_download"])
        self.resize(1280, 640)
        self.click("widgetRow_power")

    def test_names_and_actions_use_stable_columns_and_work_without_hover(self):
        item = self.item
        name = next(i["label"] for i in self.ui.catalog["instances"] if i["id"] == "power")
        self.assertEqual(item("widgetTitle").property("placeholderText"), name)
        self.assertEqual(item("metricListLabel_cpu_power").property("text"), "处理器功耗")
        self.assertIn("CPU 封装功率", item("metricListRow_cpu_power").property("detail"))
        arrow = item("metricListUp_gpu_power")
        value = item("metricListValue_gpu_power")
        QTest.mouseMove(self.window, self.window.contentItem().boundingRect().topLeft().toPoint())
        QTest.qWait(60)
        self.assertFalse(arrow.isVisible())
        left = value.mapRectToScene(value.boundingRect()).left()
        item("metricListSelect_gpu_power").forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(60)
        self.assertTrue(arrow.isVisible())
        self.assertEqual(left, value.mapRectToScene(value.boundingRect()).left())
        QTest.keyClick(self.window, Qt.Key_Space)
        QTest.qWait(60)
        self.assertEqual(item("contentLayoutEditor").property("selectedMetric"), "gpu_power")
        self.click("metricListUp_gpu_power")
        self.assertEqual(self.ui.widgetContentIds("power")[0], "gpu_power")
        self.ui.change("language", "en")
        self.resize(720, 600)
        for key in self.ui.widgetContentIds("power"):
            self.assertFalse(item("metricListLabel_" + key).property("truncated"))
            self.assertFalse(item("metricListValue_" + key).property("truncated"))
        self.save.assert_not_called()

    def test_preview_zoom_is_local_and_the_graph_follows_the_selected_item(self):
        self.ui._data.update(cpu_power=23, gpu_power=17, net_download=2, cpu_temp=50)
        self.ui._history.extend([dict(cpu_power=20, net_download=1), dict(cpu_power=23, net_download=2)])
        self.ui.draftChanged.emit()
        self.ui.dataChanged.emit()
        self.ui.sensorsChanged.emit()
        QTest.qWait(150)
        before = self.ui.widgetDimensions("power")
        preview = self.item("widgetPreviewBackdrop")
        self.assertLess(preview.height(), self.item("widgetPreviewStage").height() / 2)
        self.assertEqual(self.item("widgetPreviewReset").property("text"), "100%")
        self.click("widgetPreviewSmaller")
        self.assertEqual(self.item("widgetPreviewReset").property("text"), "75%")
        self.click("widgetPreviewReset")
        self.assertEqual(self.ui.widgetDimensions("power"), before)
        self.click("metricListSelect_net_download")
        self.assertEqual(self.item("widgetTrendLabel").property("text"), "下载速度")
        self.assertTrue(self.item("widgetTrendChart").isVisible())
        self.assertEqual(self.item("widgetTrendChart").property("high"), 2.0)
        self.assertFalse(self.item("widgetInspectorScrollBar").isVisible())
        self.click("quickAdd_cpu_temp")
        self.assertIn("cpu_temp", self.ui.widgetContentIds("power"))
        self.assertEqual(self.item("widgetTrendLabel").property("text"), "处理器温度")
        self.ui.undoDraft()
        self.assertNotIn("cpu_temp", self.ui.widgetContentIds("power"))
        self.save.assert_not_called()

    def test_both_search_boxes_accept_the_technical_name(self):
        self.click("addReadingButton")
        for search, result in (("gallerySearch", "galleryResultsGrid"), ("quickFindInput", "quickFindResults")):
            if search == "quickFindInput":
                self.click("openQuickFind")
            field = self.item(search)
            self.assertTrue(field.hasActiveFocus())
            field.setProperty("text", "CPU 封装功率")
            field.textEdited.emit()
            QTest.qWait(100)
            self.assertEqual(self.item(result).property("count"), 1)
            if search == "gallerySearch":
                self.assertEqual(self.item("galleryLabel_cpu_power").property("text"), "处理器功耗")
            QTest.keyClick(self.window, Qt.Key_Escape)
            QTest.qWait(100)
        self.save.assert_not_called()

    def test_bar_groups_describe_each_number_and_keep_the_preview_interactive(self):
        self.ui.setTopBarGroupMetrics("b_cpu_usage", ["cpu_usage", "cpu_temp", "cpu_power"])
        self.window.setProperty("page", 3)
        QTest.qWait(200)
        sample = self.item("topBarPreviewMetric_b_cpu_usage")
        text = sample.property("description")
        for phrase in ("处理器使用率", "处理器温度", "处理器功耗", "CPU 封装功率"):
            self.assertIn(phrase, text)
        self.assertTrue(self.item("topBarLiveCaption").isVisible())
        self.click("topBarPreviewMetric_b_cpu_usage")
        self.assertEqual(self.item("topBarSettings").property("selectedItem"), "b_cpu_usage")
        self.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
