"""Thin widget geometry and persistence across preview, desktop and import."""

import copy
import json
import unittest
from unittest.mock import patch

import test_responsive_layout as fixtures

from native_controller import Controller
from responsive_layout import dimensions, minimum_dimensions, responsive_plan, strip_width
from stats_config import DEFAULT, validate
from widget_catalog import from_template


class StripGeometryTests(unittest.TestCase):
    def test_thin_drag_expands_to_the_minimum_readable_single_row(self):
        for count in range(1, 7):
            for mode in ("auto", "horizontal"):
                for form in ("free", "bar"):
                    for height in (16, 20, 24, 32, 37):
                        with self.subTest(count=count, mode=mode, form=form, height=height):
                            cfg, prefs = fixtures.configuration(80, height, count, mode, title=True)
                            prefs.update(form=form, chart=True)
                            w, h = dimensions(cfg, "test")
                            self.assertEqual((w, h), (72 * count + 8, height))
                            layout = responsive_plan(w, h, prefs["content"], prefs)
                            self.assertFalse(layout.title or layout.chart)
                            self.assertEqual(len(layout.readings), count)
                            self.assertEqual(len(layout.separators), count - 1)
                            for i, r in enumerate(layout.readings):
                                self.assertEqual((r.mode, r.index, r.metric), ("strip", i, prefs["content"][i]))
                                self.assertEqual((r.box.x, r.box.width), (8 + 72 * i, 64))
                                self.assertEqual((r.box.y, r.box.bottom), (0, height))
                            self.assertTrue(prefs["show_title"] and prefs["chart"])

    def test_wide_strip_can_wrap_on_a_small_screen_without_losing_channels(self):
        cfg, prefs = fixtures.configuration(4096, 16)
        self.assertEqual(dimensions(cfg, "test"), (4096, 16))
        for width in (320, strip_width(6) - 1, strip_width(6), 886, 4096):
            _, minimum = minimum_dimensions(prefs, width)
            layout = responsive_plan(width, minimum, prefs["content"], prefs)
            self.assertEqual([r.metric for r in layout.readings], prefs["content"])
            self.assertEqual(minimum == 16, width >= strip_width(6))
            self.assertEqual(all(r.mode == "strip" for r in layout.readings), minimum == 16)

    def test_fixed_vertical_and_grid_layouts_do_not_flatten(self):
        for mode in ("vertical", "grid"):
            cfg, prefs = fixtures.configuration(960, 16, 4, mode=mode, title=True)
            w, h = dimensions(cfg, "test")
            plan = responsive_plan(w, h, prefs["content"], prefs)
            self.assertGreater(h, 60)
            self.assertIsNotNone(plan.title)
            self.assertFalse(any(r.mode == "strip" for r in plan.readings))


class StripControllerTests(unittest.TestCase):
    def setUp(self):
        config = copy.deepcopy(DEFAULT)
        prefs = from_template("custom")
        prefs.update(content=fixtures.CONTENT[:4], form="free", width=180, height=180,
                     show_title=True, chart=True, screen_mode="all", dock="free")
        config.update(widgets={"w_strip": prefs}, widget_order=["w_strip"], mode="separate",
                      visible=True, locked=False)
        with patch("native_controller.load", return_value=validate(config)):
            self.ui = Controller()
        self.addCleanup(self.ui.close)

    def test_horizontal_preset_keeps_screen_and_appearance_and_undo(self):
        before = copy.deepcopy(self.ui._draft)
        self.assertTrue(self.ui.applyLayoutPreset("w_strip", "horizontal"))
        prefs = self.ui._draft["widgets"]["w_strip"]
        self.assertEqual((prefs["width"], prefs["height"]), (560, 24))
        for key in ("dock", "screen_mode", "content", "show_title", "chart"):
            self.assertEqual(prefs[key], before["widgets"]["w_strip"][key])
        self.assertTrue(self.ui.undoDraft())
        self.assertEqual(self.ui._draft, before)

    def test_match_preview_limits_desktop_and_round_trip(self):
        ui = self.ui
        for w, h in ((180, 16), (600, 16), (1200, 28), (4096, 24), (180, 180)):
            with self.subTest(w=w, h=h):
                preview = ui.widgetContentLayout("w_strip", w, h)
                limits = ui.resizeLimits("w_strip", w, h)
                expected = max(limits["min_width"], w), max(limits["min_height"], h)
                self.assertEqual((preview["width"], preview["height"]), expected)
                self.assertEqual(preview["strip"], h < 38)
                self.assertEqual((preview["rows"], preview["columns"]), (1, 4) if h < 38 else (2, 2))
                with patch("native_controller.save") as save:
                    self.assertTrue(ui.resizeWindow("w_strip", w, h))
                persisted = validate(json.loads(json.dumps(save.call_args.args[0])))
                self.assertEqual(dimensions(persisted, "w_strip"), expected)
                self.assertTrue(persisted["widgets"]["w_strip"]["show_title"])
        self.assertFalse(ui.setWidgetDimensions("w_strip", 580, 15))
        self.assertFalse(ui.setWidgetDimensions("w_strip", 580, float("nan")))
        invalid = copy.deepcopy(ui._draft)
        invalid["widgets"]["w_strip"]["height"] = 15
        with self.assertRaises(ValueError):
            validate(invalid)
