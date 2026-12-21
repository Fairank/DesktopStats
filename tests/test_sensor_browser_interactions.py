"""Exercise sensor search and history navigation in the native settings window."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class SensorBrowserTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    sources = fixture.IntegratedWorkspaceTests.sources

    def key(self, key, modifiers=Qt.NoModifier):
        QTest.keyClick(self.window, key, modifiers)
        QTest.qWait(20)

    def test_shortcut_clear_and_recover_empty_filters_in_compact_view(self):
        self.window.resize(720, 600)
        self.ui.change("language", "en")
        self.ui.change("theme", "dark")
        QTest.qWait(170)
        self.sources()
        browser = self.item("sensorBrowser")
        search = self.item("sensorSearch")
        results = self.item("sensorResultsList")
        total = results.property("count")
        self.click("availableSensors")
        self.key(Qt.Key_F, Qt.ControlModifier)
        self.assertTrue(search.hasActiveFocus())
        self.key(Qt.Key_C)
        self.key(Qt.Key_P)
        self.key(Qt.Key_U)
        self.assertEqual(browser.property("query"), "cpu")
        self.key(Qt.Key_Down)
        self.assertTrue(self.item("sensorRow_cpu_temp").hasActiveFocus())
        self.key(Qt.Key_Up)
        self.assertEqual(search.property("selectedText"), "cpu")
        self.key(Qt.Key_Escape)
        self.assertTrue(self.window.isVisible())
        self.assertEqual(browser.property("availability"), "yes")
        self.assertEqual(search.property("text"), "")
        self.key(Qt.Key_X)
        self.click("clearSensorSearch")
        self.assertTrue(search.hasActiveFocus())
        self.assertEqual(search.property("text"), "")
        browser.setProperty("category", "cpu")
        browser.setProperty("query", "no such device")
        QTest.qWait(40)
        self.assertEqual(results.property("count"), 0)
        self.click("resetSensorFilters")
        self.assertEqual(results.property("count"), total)
        self.assertEqual(browser.property("category"), "all")
        self.assertEqual(browser.property("availability"), "all")
        self.assertTrue(search.hasActiveFocus())

    def test_escape_closes_only_the_top_layer_before_clearing_search_and_going_back(self):
        self.sources()
        browser = self.item("sensorBrowser")
        browser.setProperty("query", "cpu")
        self.click("sourceDiagnosticsButton")
        popup = self.window.findChild(QObject, "sourceDiagnosticsPopup")
        self.assertTrue(popup.property("visible"))
        self.key(Qt.Key_Escape)
        self.assertFalse(popup.property("visible"))
        self.click("sensorCategoryChoice")
        self.key(Qt.Key_Escape)
        self.key(Qt.Key_K, Qt.ControlModifier)
        self.key(Qt.Key_F, Qt.ControlModifier)
        self.assertTrue(self.item("quickFindInput").hasActiveFocus())
        self.key(Qt.Key_Escape)
        self.assertFalse(self.item("quickFindInput").isVisible())
        self.assertEqual(browser.property("query"), "cpu")
        self.key(Qt.Key_Escape)
        self.assertEqual(browser.property("query"), "")
        self.assertEqual(self.window.property("page"), 2)
        self.key(Qt.Key_Escape)
        self.assertEqual(self.window.property("page"), 4)
        self.assertFalse(self.ui.dirty)

    def test_keyboard_and_click_route_only_recordable_rows(self):
        self.ui._data["cpu_threads"] = 16
        self.sources()
        self.click("sensorRow_cpu_threads")
        self.click("sensorRow_cpu_frequency")
        self.assertEqual(self.window.property("page"), 2)
        self.click("sensorRow_cpu_temp")
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.history.query.call_args.args, ("cpu_temp", "10m"))
        self.click("historySourcesButton")
        self.key(Qt.Key_F, Qt.ControlModifier)
        self.key(Qt.Key_Down)
        self.key(Qt.Key_Down)
        self.key(Qt.Key_Return)
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.history.query.call_args.args, ("cpu_usage", "10m"))
        self.assertFalse(self.ui.dirty)

    def test_multiword_search_uses_live_device_even_when_row_ids_stay_the_same(self):
        self.ui._devices["networks"] = {"a": {"label": "LAN"}, "b": {"label": "LAN"}}
        self.ui._data.update(network_active="a", net_download=0,
                             networks={"a": {"net_download": 0}, "b": {"net_download": 2}})
        self.ui.historyOptionsChanged.emit()
        self.sources()
        self.item("sensorBrowser").setProperty("query", "DOWNload   net_")
        self.key(Qt.Key_F, Qt.ControlModifier)
        self.assertEqual(self.item("sensorResultsList").property("count"), 1)
        self.assertTrue(self.item("sensorRow_net_download").property("hasHistory"))
        self.ui._data.update(network_active="b")
        self.ui.sensorsChanged.emit()
        self.assertFalse(self.item("sensorRow_net_download").property("hasHistory"))
        self.ui._data.update(net_download=2)
        self.ui.sensorsChanged.emit()
        self.key(Qt.Key_Return)
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.history.query.call_args.args, ("net_download", "10m"))
        self.assertEqual(self.history.query.call_args.kwargs["scope"], "networks")
        self.assertEqual(self.history.query.call_args.kwargs["device_id"], "b")


if __name__ == "__main__":
    unittest.main()
