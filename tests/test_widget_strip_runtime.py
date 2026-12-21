"""Real Qt Quick widget grips on a private offscreen surface, synthetic monitors only."""

import copy
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtTest import QSignalSpy, QTest

from desktop_placement import desktop_plan
from responsive_layout import STRIP_MIN_HEIGHT, STRIP_PAD, responsive_plan, strip_width
from stats_config import ASSETS, DEFAULT, validate
from tests import test_performance_contracts as fixture


def configuration(width, height, **prefs):
    value = copy.deepcopy(DEFAULT)
    value.update(widget_order=["cpu"], visible=True, locked=False, mode="separate",
                 reflow_on_resize=False, magnet_enabled=False)
    widget = value["widgets"]["cpu"]
    widget.update(form="free", screen_mode="all", layout_mode="auto", enabled=True,
                  content=["cpu_usage", "cpu_temp", "cpu_power"], width=width, height=height,
                  show_title=True, chart=True)
    widget.update(prefs)
    return validate(value)


def screen(width=1280):
    return dict(id="main", primary=True, x=0, y=0, width=width, height=720)


class StripPlacementTests(unittest.TestCase):
    def test_mirrors_fit_width_first_and_wrap_only_on_the_smallest_display(self):
        screens = [screen(), dict(screen(480), id="left", x=-480, primary=False),
                   dict(screen(220), id="right", x=1280, primary=False)]
        value = configuration(1600, STRIP_MIN_HEIGHT)
        original = copy.deepcopy(value)
        specs, points = desktop_plan(value, screens, rearrange=True)
        self.assertEqual(len(specs), 3)
        for spec, display in zip(specs, screens):
            self.assertEqual(spec["width"], display["width"]-24)
            self.assertEqual(points[spec["id"]][0], display["x"]+12)
            prefs = value["widgets"]["cpu"]
            plan = responsive_plan(spec["width"], spec["height"], prefs["content"], prefs)
            self.assertEqual(len(plan.readings), 3)
            if display["id"] == "right":
                self.assertGreater(spec["height"], STRIP_MIN_HEIGHT)
            else:
                self.assertEqual(spec["height"], STRIP_MIN_HEIGHT)
                self.assertTrue(all(r.mode == "strip" for r in plan.readings))
        self.assertEqual(value, original)

    def test_combined_panel_keeps_padding_outside_the_only_strip(self):
        value = configuration(800, STRIP_MIN_HEIGHT, screen_mode="auto")
        value["mode"] = "combined"
        specs, _ = desktop_plan(value, [screen(600)])
        panel, = specs
        cell, = panel["cells"]
        self.assertEqual(panel["id"], "group")
        self.assertEqual(cell["height"], STRIP_MIN_HEIGHT)
        self.assertEqual(panel["height"], cell["height"] + 2*cell["y"])
        self.assertEqual(panel["width"], cell["width"] + 2*cell["x"])


class StripWindowTests(unittest.TestCase):
    setUpClass = classmethod(fixture.WidgetHistoryQmlTests.setUpClass.__func__)
    setUp = fixture.WidgetHistoryQmlTests.setUp
    items = fixture.WidgetHistoryQmlTests.items
    card = fixture.WidgetHistoryQmlTests.card

    def tearDown(self):
        if self.window:
            self.window.hide()
        fixture.WidgetHistoryQmlTests.tearDown(self)

    def load(self, value, display=None):
        self.ui._saved = value
        self.ui._draft = copy.deepcopy(value)
        monitors = [display or screen()]
        self.ui.set_screen_inventory(monitors)
        specs, _ = desktop_plan(value, monitors)
        self.component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(ASSETS / "native/DesktopWidget.qml")))
        self.window = self.component.createWithInitialProperties({"spec": specs[0]})
        self.assertIsNotNone(self.window, self.component.errorString())
        self.window.setPosition(16, 16)
        self.window.show()
        QTest.qWait(45)
        return specs[0]

    def drag(self, x, y, dx, dy):
        start, end = QPoint(x, y), QPoint(x + dx, y + dy)
        destination = self.window.mapToGlobal(end)
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(self.window, end, 15)
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, self.window.mapFromGlobal(destination))
        QTest.qWait(30)

    def test_bottom_drag_creates_one_readable_row_and_keeps_other_draft_changes(self):
        self.load(configuration(168, 128))
        self.ui.changeWidget("cpu", "title", "pending")
        self.drag(80, self.window.height()-2, 0, -120)
        self.assertEqual((self.window.width(), self.window.height()), (strip_width(3), STRIP_MIN_HEIGHT))
        self.write.assert_called_once()
        widget = self.ui.saved["widgets"]["cpu"]
        self.assertEqual((widget["width"], widget["height"]), (strip_width(3), STRIP_MIN_HEIGHT))
        self.assertTrue(widget["show_title"] and widget["chart"])
        self.assertEqual(self.ui.draft["widgets"]["cpu"]["title"], "pending")
        hint = next(item for item in self.items() if item.objectName() == "stripEdgeHint")
        self.assertTrue(hint.isVisible())
        self.assertGreaterEqual(hint.x(), self.window.width() - STRIP_PAD)
        self.assertLessEqual(hint.y() + hint.height(), self.window.height())
        self.assertFalse(self.window.grabWindow().isNull())

    def test_thin_strip_preserves_direct_drag_menu_and_double_click_at_edges(self):
        spec = self.load(configuration(360, STRIP_MIN_HEIGHT, form="bar", show_title=False))
        move, menu = QSignalSpy(self.ui.moveStarted), QSignalSpy(self.ui.menuRequested)
        settings = QSignalSpy(self.ui.settingsRequested)
        self.drag(90, 8, 32, 10)
        self.assertEqual(move.count(), 1)
        self.assertEqual(move.at(0)[0], spec["id"])
        self.assertEqual((self.window.x(), self.window.y()), (48, 26))
        details = QSignalSpy(self.ui.detailsRequested)
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(65, 14))
        self.assertEqual(details.count(), 1)
        self.assertEqual(details.at(0)[:2], ["cpu", 0])
        QTest.mouseClick(self.window, Qt.RightButton, Qt.NoModifier, QPoint(355, 12))
        self.assertEqual(menu.count(), 1)
        self.assertEqual(menu.at(0)[0], "cpu")
        QTest.mouseDClick(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(180, 14))
        self.assertEqual(settings.count(), 1)
        self.assertEqual(settings.at(0)[0], "cpu")
        self.write.assert_not_called()

    def test_auto_screen_corner_resize_and_locked_edges(self):
        self.load(configuration(360, STRIP_MIN_HEIGHT, screen_mode="auto"))
        self.drag(354, 11, -48, 38)
        self.assertEqual((self.window.width(), self.window.height()), (312, 54))
        self.ui._saved["locked"] = True
        self.ui.savedChanged.emit()
        QTest.qWait(20)
        self.drag(155, self.window.height()-2, 0, -40)
        self.assertEqual((self.window.width(), self.window.height()), (312, 54))
        self.write.assert_called_once()

    def test_single_group_drag_keeps_preview_insets_after_save(self):
        value = configuration(168, 128, screen_mode="auto")
        value["mode"] = "combined"
        self.load(value)
        start, end = QPoint(80, self.window.height()-2), QPoint(80, 8)
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(self.window, end, 15)
        QTest.qWait(20)
        card = self.card()
        preview = (card.x(), card.y(), card.width(), card.height())
        self.assertEqual(preview, (12, 12, strip_width(3), STRIP_MIN_HEIGHT))
        size = (self.window.width(), self.window.height())
        self.assertEqual(size, (strip_width(3) + 24, STRIP_MIN_HEIGHT + 24))
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, end)
        QTest.qWait(30)
        self.write.assert_called_once()
        saved, _ = desktop_plan(self.ui.saved, [screen()])
        self.assertEqual(size, (saved[0]["width"], saved[0]["height"]))
        cell = saved[0]["cells"][0]
        self.assertEqual(preview, (cell["x"], cell["y"], cell["width"], cell["height"]))

    def test_write_failure_restores_original_geometry(self):
        self.load(configuration(360, STRIP_MIN_HEIGHT))
        self.write.side_effect = OSError("read-only fixture")
        self.drag(354, 11, -48, 38)
        self.write.assert_called_once()
        self.assertEqual((self.window.width(), self.window.height()), (360, STRIP_MIN_HEIGHT))
        self.assertFalse(self.window.property("resizing"))
        self.assertEqual(self.ui.saved["widgets"]["cpu"]["height"], STRIP_MIN_HEIGHT)

    def test_unattainable_one_line_height_wraps_instead_of_spilling_offscreen(self):
        self.load(configuration(168, 160), screen(216))
        initial = self.window.height()
        self.drag(80, initial-2, 0, 8-initial)
        self.assertLessEqual(self.window.width(), 216)
        self.assertGreater(self.window.height(), STRIP_MIN_HEIGHT)
        self.assertLess(self.window.height(), initial)
        self.write.assert_called_once()

    def test_right_edge_keeps_the_height_and_bottom_drag_preserves_larger_mirror_width(self):
        self.load(configuration(1200, STRIP_MIN_HEIGHT), screen(600))
        self.drag(200, 14, 0, 16)
        widget = self.ui.saved["widgets"]["cpu"]
        self.assertEqual((widget["width"], widget["height"]), (1200, 32))
        self.drag(self.window.width()-4, 6, -68, 0)
        widget = self.ui.saved["widgets"]["cpu"]
        self.assertEqual((widget["width"], widget["height"]), (508, 32))
        self.assertEqual(self.write.call_count, 2)


if __name__ == "__main__":
    unittest.main()
