"""Exercise quick navigation and linked readings without touching a live profile."""
import copy
import time
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class NavigationTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    resize = fixture.IntegratedWorkspaceTests.resize

    def key(self, code, mod=Qt.NoModifier):
        QTest.keyClick(self.window, code, mod)
        QTest.qWait(30)

    def test_keyboard_navigation_does_not_apply_other_drafts(self):
        self.ui.change("refresh", .5)
        self.ui.changeTopBar("game_mode", True)
        before = copy.deepcopy(self.ui._draft)
        for n, page in enumerate([5, 6, 4, 0, 3, 1], 1):
            self.key(Qt.Key_0 + n, Qt.ControlModifier)
            self.assertEqual(self.window.property("page"), page)
            self.assertTrue(self.item("navPending_1").isVisible())
            self.assertTrue(self.item("navPending_3").isVisible())
            self.assertFalse(self.item("navPending_0").isVisible())
        self.key(Qt.Key_K, Qt.ControlModifier)
        self.assertTrue(self.item("quickFindInput").hasActiveFocus())
        self.key(Qt.Key_S, Qt.ControlModifier)
        self.key(Qt.Key_4, Qt.ControlModifier)
        self.key(Qt.Key_Escape)
        self.assertTrue(self.window.isVisible())
        self.assertEqual(self.window.property("page"), 1)
        self.assertEqual(self.ui._draft, before)
        self.save.assert_not_called()
        self.click("revertButton")
        self.assertFalse(self.item("navPending_1").isVisible())
        self.assertTrue(self.item("navPending_3").isVisible())

    def test_quick_find_reopens_clean_and_opens_metric_by_keyboard(self):
        self.resize(720, 600)
        self.ui.change("theme", "dark")
        self.click("openQuickFind")
        self.key(Qt.Key_X)
        self.key(Qt.Key_X)
        self.key(Qt.Key_X)
        self.assertTrue(self.item("quickFindEmpty").isVisible())
        self.key(Qt.Key_Return)
        self.assertTrue(self.item("quickFindInput").hasActiveFocus())
        self.key(Qt.Key_Escape)
        self.key(Qt.Key_K, Qt.ControlModifier)
        self.assertEqual(self.item("quickFindInput").property("text"), "")
        for key in (Qt.Key_C, Qt.Key_P, Qt.Key_U, Qt.Key_Space, Qt.Key_T, Qt.Key_E, Qt.Key_M):
            self.key(key)
        self.assertEqual(self.item("quickFindResults").property("count"), 1)
        self.history.query.assert_not_called()
        self.key(Qt.Key_Return)
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.history.query.call_args.args, ("cpu_temp", "10m"))
        self.save.assert_not_called()

    def test_find_sensors_from_widget_editor_and_return_focus(self):
        self.click("openQuickFind")
        self.key(Qt.Key_Up)
        results = self.item("quickFindResults")
        self.assertEqual(results.property("currentIndex"), results.property("count") - 1)
        self.key(Qt.Key_Down)
        self.assertEqual(results.property("currentIndex"), 0)
        self.click("quickResult_6")
        self.assertEqual(self.window.property("page"), 2)
        self.key(Qt.Key_F, Qt.ControlModifier)
        self.assertTrue(self.item("sensorSearch").hasActiveFocus())
        self.key(Qt.Key_Left, Qt.AltModifier)
        self.assertEqual(self.window.property("page"), 0)
        self.assertFalse(self.item("sensorSearch").hasActiveFocus())
        self.assertFalse(self.ui.dirty)

    def test_linked_cursor_handles_gaps_and_rollover_then_compares_usage(self):
        now = time.time()
        for i in range(5):
            self.ui._history.append(dict(time=now-4+i, cpu_usage=10+i, cpu_temp=55+i,
                                         gpu_usage=None if i == 2 else 40+i, cpu_fan_rpm=0))
        self.ui._data = self.ui._history[-1]
        self.click("nav_5")
        page = self.item("systemDashboard")
        chart = self.item("overviewSpark_0")
        center = chart.mapToScene(chart.boundingRect().center()).toPoint()
        QTest.mouseMove(self.window, center - QPoint(20, 0))
        QTest.mouseMove(self.window, center)
        QTest.qWait(40)
        self.assertEqual(page.property("sampleIndex"), 2)
        for slot, value in [(0, "12.0"), (1, "—"), (3, "57.0"), (5, "0")]:
            self.assertEqual(self.item(f"overviewMetric_{slot}").property("main"), value)
        self.ui._data = dict(time=time.time(), cpu_usage=91)
        self.ui._history.append(self.ui._data)
        page.refresh()
        self.assertEqual(self.item("overviewMetric_0").property("main"), "12.0")
        QTest.mouseMove(self.window, QPoint(100, 450))
        QTest.qWait(40)
        self.assertEqual(self.item("overviewMetric_0").property("main"), "91.0")
        self.item("overviewMetric_0").forceActiveFocus()
        self.key(Qt.Key_Home)
        self.key(Qt.Key_Right)
        self.assertEqual(page.property("sampleIndex"), 1)
        self.key(Qt.Key_Escape)
        self.assertFalse(page.property("inspecting"))
        self.assertTrue(self.window.isVisible())
        self.click("compareUsage")
        self.assertEqual([query.args[0] for query in self.history.query.call_args_list],
                         ["cpu_usage", "gpu_usage", "ram_percent"])
        self.assertFalse(self.ui.dirty)
