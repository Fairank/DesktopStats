"""Widget display selection, draft boundaries and mirrored native resizing."""

import copy
import json
import unittest

from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtTest import QTest

from desktop_placement import desktop_plan
from stats_config import DEFAULT, validate
from tests import test_workspace_ui as fixture


def monitors():
    return [
        dict(id="one", label="Display", primary=True, native_id="A",
             x=0, y=0, width=1440, height=900),
        dict(id="two", label="Display", primary=False, native_id="B",
             x=-900, y=-80, width=900, height=1440),
    ]


class DisplayConfigTests(unittest.TestCase):
    def test_legacy_target_and_roundtrip(self):
        config = copy.deepcopy(DEFAULT)
        prefs = config["widgets"]["cpu"]
        prefs.pop("screen_mode")
        prefs["screen_target"] = "old"
        normalized = validate(config)
        self.assertEqual(normalized["widgets"]["cpu"]["screen_mode"], "selected")
        self.assertEqual(validate(json.loads(json.dumps(normalized))), normalized)
        for mode in ("auto", "primary", "all"):
            prefs.update(screen_mode=mode, screen_target="")
            self.assertEqual(validate(config)["widgets"]["cpu"]["screen_mode"], mode)
        for mode, target in (("none", ""), ("selected", ""), ("selected", "\n"), (1, "")):
            prefs.update(screen_mode=mode, screen_target=target)
            with self.assertRaises(ValueError):
                validate(config)


class DisplayWorkspaceTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        self.ui.set_screen_inventory(monitors())
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 0)
        self.resize(1280, 640)
        self.click("widgetMoreTab")
        self.key = self.window.property("selectedKey")

    def test_select_tile_undo_and_keyboard_choose_all(self):
        original = copy.deepcopy(self.ui._draft)
        self.click("widgetDisplay_1")
        prefs = self.ui._draft["widgets"][self.key]
        self.assertEqual((prefs["screen_mode"], prefs["screen_target"]), ("selected", "B"))
        self.assertTrue(self.item("widgetDisplay_1").property("marked"))
        self.assertTrue(self.ui.undoDraft())
        self.assertEqual(original, self.ui._draft)
        self.assertFalse(self.ui.setWidgetDisplay(self.key, "selected", "unavailable"))
        self.assertFalse(self.ui.setWidgetDisplay(self.key, "all", "two"))
        self.assertFalse(self.ui.setWidgetDisplay(self.key, "unexpected", ""))
        self.assertEqual(original, self.ui._draft)
        self.click("widgetScreen")
        QTest.qWait(100)
        for key in (Qt.Key_Home, Qt.Key_Down, Qt.Key_Down, Qt.Key_Return):
            QTest.keyClick(self.window, key)
        QTest.qWait(100)
        self.assertEqual(self.ui._draft["widgets"][self.key]["screen_mode"], "all")
        for index in range(2):
            self.assertTrue(self.item(f"widgetDisplay_{index}").property("marked"))
        self.assertEqual(self.ui._draft["top_bar"], original["top_bar"])
        self.save.assert_not_called()
        self.assertTrue(self.ui.applyDesktop())
        self.assertEqual(self.ui._saved["widgets"][self.key]["screen_mode"], "all")
        self.assertEqual(self.ui._saved["top_bar"], original["top_bar"])

    def test_reparent_offline_recovery_and_duplicate_names(self):
        self.click("widgetDisplay_1")
        self.ui.set_screen_inventory(monitors()[:1])
        QTest.qWait(50)
        self.assertIn("暂时", self.item("widgetScreenHint").property("text"))
        self.assertFalse(self.item("widgetDisplay_1").isEnabled())
        self.assertEqual(self.ui._draft["widgets"][self.key]["screen_target"], "B")
        self.resize(720, 600)
        self.assertTrue(self.item("widgetScreen").isVisible())
        self.ui.set_screen_inventory(monitors())
        self.resize(1280, 640)
        self.assertTrue(self.item("widgetDisplay_1").property("marked"))
        self.assertNotIn("暂时", self.item("widgetScreenHint").property("text"))
        self.assertTrue(self.ui.setWidgetDisplay(self.key, "primary", ""))
        self.assertTrue(self.item("widgetDisplay_0").property("marked"))
        self.ui.set_screen_inventory([dict(s, id="same") for s in monitors()])
        self.assertEqual([d["id"] for d in self.ui.widgetDisplays(self.key)], ["A", "B"])
        self.click("widgetDisplay_1")
        self.assertEqual(self.ui._draft["widgets"][self.key]["screen_target"], "B")

    def test_single_display_pin_survives_reconnecting_an_identical_model(self):
        first, second = [dict(s, id="Same") for s in monitors()]
        self.ui.set_screen_inventory([second])
        self.click("widgetDisplay_0")
        self.assertEqual(self.ui._draft["widgets"][self.key]["screen_target"], "B")
        for inventory in ([first, second], [first], [second, first]):
            self.ui.set_screen_inventory(inventory)
            chosen, = [row for row in self.ui.widgetDisplays(self.key) if row["selected"]]
            self.assertEqual(chosen["id"], "B")
            self.assertEqual(chosen["disconnected"], second not in inventory)

    def test_mirrored_resize_preserves_other_drafts_and_uses_logical_widget(self):
        self.ui.changeWidget(self.key, "enabled", True)
        self.ui.change("visible", True)
        self.assertTrue(self.ui.setWidgetDisplay(self.key, "all", ""))
        self.assertTrue(self.ui.applyDesktop())
        self.ui.changeWidget(self.key, "title", "Unapplied")
        specs, _ = desktop_plan(self.ui._saved, monitors())
        copies = [s for s in specs if s.get("widget_id") == self.key]
        self.assertEqual(len(copies), 2)
        instance = copies[1]["id"]
        self.assertEqual(self.ui.resizeLimits(instance, 240), self.ui.resizeLimits(self.key, 240))
        self.assertTrue(self.ui.resizeWindow(instance, 240, 212))
        self.assertEqual(self.ui._draft["widgets"][self.key]["title"], "Unapplied")
        self.assertNotEqual(self.ui._saved["widgets"][self.key]["title"], "Unapplied")
        specs, _ = desktop_plan(self.ui._saved, monitors())
        copies = [s for s in specs if s.get("widget_id") == self.key]
        self.assertEqual([(s["width"], s["height"]) for s in copies], [(240, 212)] * 2)
        self.ui._saved["locked"] = True
        self.assertFalse(self.ui.resizeWindow(instance, 280, 250))

    def test_native_corner_click_does_not_convert_widget_but_drag_resizes(self):
        self.ui.changeWidget(self.key, "enabled", True)
        self.ui.change("visible", True)
        self.assertTrue(self.ui.setWidgetDisplay(self.key, "all", ""))
        self.assertTrue(self.ui.applyDesktop())
        self.save.reset_mock()
        specs, _ = desktop_plan(self.ui._saved, monitors())
        spec = next(s for s in specs if s.get("widget_id") == self.key)
        component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(fixture.ROOT / "native/DesktopWidget.qml")))
        self.assertFalse(component.isError(), [e.toString() for e in component.errors()])
        desktop = component.createWithInitialProperties({"spec": spec})
        self.assertIsNotNone(desktop)
        try:
            desktop.show()
            QTest.qWait(50)
            point = QPoint(desktop.width() - 10, desktop.height() - 10)
            QTest.mouseClick(desktop, Qt.LeftButton, Qt.NoModifier, point)
            self.save.assert_not_called()
            QTest.mousePress(desktop, Qt.LeftButton, Qt.NoModifier, point)
            for step in range(1, 7):
                new_point = point + QPoint(7 * step, 3 * step)
                QTest.mouseMove(desktop, new_point)
            self.assertTrue(desktop.property("resizing"))
            QTest.mouseRelease(desktop, Qt.LeftButton, Qt.NoModifier, new_point)
            self.assertFalse(desktop.property("resizing"))
            self.save.assert_called_once()
            prefs = self.ui._saved["widgets"][self.key]
            self.assertEqual((prefs["width"], prefs["height"]), (spec["width"] + 42, spec["height"] + 18))
        finally:
            desktop.hide()
            desktop.destroy()
            desktop.deleteLater()
            component.deleteLater()
