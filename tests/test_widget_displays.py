"""Synthetic desktop monitors, fake window handles and private positions only."""

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect

from desktop_placement import desktop_plan
from magnet_layout import contained, separated
from native_layout import logical_widget_id, read_positions, windows, write_positions
from native_runtime import Runtime
from stats_config import DEFAULT
from widget_catalog import from_template


def configuration(*modes, **overrides):
    config = copy.deepcopy(DEFAULT)
    widgets = {}
    for index, mode in enumerate(modes):
        widgets[f"w_{index}"] = dict(from_template("custom"), screen_mode=mode, grouped=True)
    config.update(widgets=widgets, widget_order=list(widgets), mode="separate",
                  magnet_enabled=False, magnet_bounce=False, locked=False)
    config.update(overrides)
    return config


def displays():
    return [
        dict(id="external", native_id="DISPLAY2", x=-1344, y=-120, width=1344, height=900),
        dict(id="main", native_id="DISPLAY1", x=0, y=0, width=1120, height=780, primary=True),
    ]


class PlacementTests(unittest.TestCase):
    def test_only_unpinned_auto_widgets_can_combine_and_legacy_targets_still_win(self):
        cfg = configuration("auto", "primary", "selected", "auto", "all", mode="combined")
        for key in ("w_1", "w_2", "w_3", "w_4"):
            cfg["widgets"][key]["screen_target"] = "external"
        screens = displays()
        original = copy.deepcopy((cfg, screens))
        logical = windows(cfg)
        self.assertEqual([cell["key"] for cell in logical[0]["cells"]], ["w_0"])
        self.assertEqual(len(logical), 5)
        specs, points = desktop_plan(cfg, screens)
        self.assertEqual([s["screen_id"] for s in specs],
                         ["main", "main", "external", "external", "external", "main"])
        self.assertEqual(len(points), 6)
        for spec in specs[-2:]:
            self.assertEqual(spec["widget_id"], "w_4")
            self.assertEqual(logical_widget_id(spec["id"]), "w_4")
            self.assertEqual(spec["cells"][0]["key"], "w_4")
        self.assertIsNot(specs[-1]["cells"], specs[-2]["cells"])
        self.assertEqual((cfg, screens), original)

    def test_arrange_docks_and_spaces_each_display_without_relying_on_enumeration_order(self):
        cfg = configuration("all", "all", "all", magnet_enabled=True, magnet_gap=12)
        cfg["widgets"]["w_0"]["dock"] = "top"
        screens = displays()
        for screen in screens:
            screen["id"] = "Same panel"
        specs, points = desktop_plan(cfg, screens, rearrange=True)
        self.assertEqual(len(points), 6)
        self.assertEqual(desktop_plan(cfg, list(reversed(screens)), points)[1], points)
        for screen in screens:
            occupied = []
            for spec in (s for s in specs if s["screen_id"] == screen["native_id"]):
                box = (*points[spec["id"]], spec["width"], spec["height"])
                self.assertTrue(contained(box, [spec["screen_area"]]))
                self.assertTrue(separated(box, occupied, cfg["magnet_gap"]))
                if spec["dock"] == "top":
                    self.assertEqual(box[1], screen["y"] + 8)
                occupied.append(box)
            self.assertEqual(len(occupied), 3)

    def test_position_file_keeps_mirror_ids_and_rejects_malformed_suffixes(self):
        cfg = configuration("all")
        cfg["widget_order"] = ["w_" + "a" * 46]
        cfg["widgets"][cfg["widget_order"][0]] = cfg["widgets"].pop("w_0")
        _, points = desktop_plan(cfg, displays())
        points.update(settings=[0, 0], group=[5, 12], cpu=[80, 120])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "positions.json"
            with patch("native_layout.POSITIONS", path):
                write_positions(points)
            self.assertEqual(read_positions(path), points)
            malformed = {"w_0@bad": [1, 2], "cpu@"+"1"*21: [2, 1], "group@"+"a"*20: [3, 4]}
            path.write_text(json.dumps(malformed), encoding="utf-8")
            self.assertEqual(read_positions(path), {})


def fake_window(properties):
    window = Mock()
    window.property.side_effect = properties.get
    window.setProperty.side_effect = properties.__setitem__
    window.flags.return_value = properties["nativeFlags"]
    window.width.side_effect = lambda: properties["spec"]["width"]
    window.height.side_effect = lambda: properties["spec"]["height"]
    window.x.side_effect = lambda: properties["x"]
    window.y.side_effect = lambda: properties["y"]
    window.setPosition.side_effect = lambda x, y: properties.update(x=x, y=y)
    return window


class DisplayLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("native_runtime.animations_enabled", return_value=False))
        self.enterContext(patch("native_runtime.write_positions", side_effect=AssertionError))
        self.screens = displays()
        self.cfg = configuration("all")
        component = Mock(createWithInitialProperties=Mock(side_effect=fake_window))
        self.r = SimpleNamespace(
            widgets={}, positions={}, motion={}, drag_origins={}, widget_materials={}, composition={},
            _widget_appearance_config={}, _widget_native_options={}, _widget_mask_states={},
            _widget_mask_pending=set(), headless=False, shutting_down=False, settings=None,
            app=SimpleNamespace(primaryScreen=lambda:SimpleNamespace(
                availableGeometry=lambda:QRect(0, 0, 1120, 780))),
            controller=Mock(_saved=self.cfg), component=component, frame_bridge=None,
            screen_inventory=lambda:self.screens, ensure_widget_material=Mock(),
            compose=Mock(), refresh_appearance=Mock(), update_menu=Mock(), position_timer=Mock(),
        )
        for method in (Runtime.arrange, Runtime.position, Runtime.cancel_motion):
            setattr(self.r, method.__name__, MethodType(method, self.r))

    def test_hotplug_reuses_survivor_releases_missing_copy_and_restores_both_positions(self):
        r = self.r
        Runtime.apply(r)
        left, main = r.widgets
        survivor, removed = r.widgets[main], r.widgets[left]
        self.assertEqual(len(r.widgets), 2)
        r.position(left, -1000, 120)
        r.position(main, 200, 140)
        # Ignore a system relocation on unplug before the inventory signal.
        r.position(left, 120, 80)
        detached = self.screens.pop(0)
        Runtime.apply(r)
        removed.deleteLater.assert_called_once()
        self.assertEqual(r.widgets, {main: survivor})
        self.screens.append(detached)
        Runtime.apply(r)
        r.widgets[left].setPosition.assert_called_with(-1000, 120)
        survivor.setPosition.assert_called_with(200, 140)
        self.cfg["widgets"]["w_0"]["screen_mode"] = "primary"
        Runtime.apply(r)
        self.assertEqual(list(r.widgets), ["w_0"])
        self.cfg["widgets"]["w_0"]["screen_mode"] = "all"
        Runtime.apply(r)
        self.assertEqual(set(r.widgets), {left, main})
        self.assertEqual(r.positions[left], [-1000, 120])

    def test_missing_selected_monitor_uses_temporary_position_without_overwriting_target(self):
        self.cfg["widgets"]["w_0"].update(screen_mode="selected", screen_target="external")
        self.r.positions["w_0"] = [-900, 240]
        detached = self.screens.pop(0)
        Runtime.apply(self.r)
        self.r.position("w_0", 120, 80)
        Runtime.apply(self.r)
        self.r.widgets["w_0"].setPosition.assert_called_with(120, 80)
        self.screens.append(detached)
        Runtime.apply(self.r)
        self.r.widgets["w_0"].setPosition.assert_called_with(-900, 240)

    def test_pinned_widget_keeps_its_offset_when_display_changes_desktop_origin(self):
        r = self.r
        self.cfg["widgets"]["w_0"].update(screen_mode="selected", screen_target="DISPLAY2")
        Runtime.apply(r)
        r.position("w_0", -1300, -80)
        self.screens[0].update(x=1120, y=100)
        Runtime.apply(r)
        r.widgets["w_0"].setPosition.assert_called_with(1164, 140)
        self.screens[0].update(x=-1344, y=-120)
        Runtime.apply(r)
        r.widgets["w_0"].setPosition.assert_called_with(-1300, -80)

    def test_transient_empty_inventory_and_queued_close_do_not_hide_recreated_copy(self):
        r = self.r
        Runtime.apply(r)
        key = next(iter(r.widgets))
        queued = []
        with patch("native_runtime.QTimer.singleShot", side_effect=lambda _, fn: queued.append(fn)):
            Runtime.queue_window_close(r, key)
            self.screens.clear()
            Runtime.apply(r)
            self.assertEqual(r.widgets, {})
            self.screens.extend(displays())
            Runtime.apply(r)
            queued.pop()()
            r.controller.hideWindow.assert_not_called()
            Runtime.queue_window_close(r, key)
            queued.pop()()
            r.controller.hideWindow.assert_called_once_with("w_0")

    def test_reconnected_monitor_moves_to_opposite_side_across_restart(self):
        r = self.r
        Runtime.apply(r)
        left, main = r.widgets
        r.position(left, -1300, -80)
        stationary = list(r.positions[main])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "positions.json"
            with patch("native_layout.POSITIONS", path):
                write_positions(r.positions)
            r.positions = read_positions(path)
        self.screens[0].update(x=1120, y=100)
        before = copy.deepcopy(r.positions)
        self.assertEqual(desktop_plan(self.cfg, self.screens, r.positions)[1][left], [1164, 140])
        self.assertEqual(r.positions, before)
        Runtime.apply(r)
        Runtime.apply(r)
        self.assertEqual(r.positions[left], [1164, 140])
        self.assertEqual(r.positions[main], stationary)

    def test_release_on_other_display_stays_local_with_or_without_magnets(self):
        r = self.r
        for magnetic in (False, True):
            self.cfg["magnet_enabled"] = magnetic
            Runtime.apply(r)
            left, main = r.widgets
            previous = list(r.positions[main])
            Runtime.begin_move(r, left)
            window = r.widgets[left]
            window.setPosition(210, 120)
            Runtime.end_move(r, left)
            self.assertLessEqual(window.x()+window.width(), 0)
            self.assertEqual(r.positions[left], [window.x(), window.y()])
            self.assertEqual(r.positions[main], previous)


if __name__ == "__main__":
    unittest.main()
