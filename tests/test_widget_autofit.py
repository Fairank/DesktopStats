"""Free cards respond to both axes, with measured Qt text and stable hit targets."""

import copy
import time
import unittest
from collections import Counter

import test_responsive_layout as fixtures

from responsive_layout import dimensions, minimum_dimensions, responsive_plan


def free_card(width, height, count=4, title=True):
    config, prefs = fixtures.configuration(width, height, count, title=title)
    prefs["form"] = "free"
    return config, prefs


class AutoFitGeometryTests(unittest.TestCase):
    def test_rows_follow_both_axes_and_fill_the_card(self):
        for width, height, expected in (
            (132, 132, [2, 2]),
            (200, 150, [2, 2]),
            (160, 320, [1, 1, 1, 1]),
            (480, 112, [4]),
            (480, 360, [2, 2]),
            (200, 150, [2, 1]),
            (300, 200, [3, 2]),
        ):
            for title in (False, True):
                with self.subTest(width=width, height=height, rows=expected, title=title):
                    config, prefs = free_card(width, height, sum(expected), title)
                    self.assertEqual(dimensions(config, "test"), (width, height))
                    layout = responsive_plan(width, height, prefs["content"], prefs)
                    rows = Counter(r.box.y for r in layout.readings)
                    self.assertEqual(list(rows.values()), expected)
                    for y in rows:
                        row = [r.box for r in layout.readings if r.box.y == y]
                        self.assertAlmostEqual(row[0].x, layout.body.x)
                        self.assertAlmostEqual(row[-1].right, layout.body.right)
                    self.assertAlmostEqual(layout.readings[-1].box.bottom, layout.body.bottom)

    def test_reflow_boundary_clamps_height_and_keeps_all_ids(self):
        for count in range(1, 7):
            for width in (80, 131, 132, 191, 192, 251, 252, 312, 372, 640):
                with self.subTest(count=count, width=width):
                    # At 38 DIP the user can still drag the width down to
                    # wrap. Below it, a single row takes priority.
                    config, prefs = free_card(width, 38, count)
                    before = copy.deepcopy(prefs)
                    w, h = dimensions(config, "test")
                    self.assertEqual((w, h), (width, max(38, minimum_dimensions(prefs, width)[1])))
                    layout = responsive_plan(w, h, prefs["content"], prefs)
                    self.assertEqual([r.metric for r in layout.readings], prefs["content"])
                    for i, item in enumerate(layout.readings):
                        box = item.box
                        self.assertGreaterEqual(box.width, 52 - 0.01)
                        self.assertGreaterEqual(box.height, 30 - 0.01)
                        for other in layout.readings[i + 1 :]:
                            self.assertTrue(box.right <= other.box.x or box.bottom <= other.box.y)
                    self.assertEqual(prefs, before)

    def test_explicit_and_manual_layouts_keep_their_grid(self):
        for mode, expected, minimum_width in (
            ("horizontal", [4], 556),
            ("vertical", [1, 1, 1, 1], 148),
            ("grid", [2, 2], 284),
            ("manual", [3, 1], 404),
        ):
            with self.subTest(mode=mode):
                config, prefs = free_card(80, 150)
                prefs.update(
                    layout_mode=mode, metric_positions=fixtures.placements(prefs["content"])
                )
                width, height = dimensions(config, "test")
                self.assertEqual(width, minimum_width)
                layout = responsive_plan(width, height, prefs["content"], prefs)
                self.assertEqual(list(Counter(r.box.y for r in layout.readings).values()), expected)


class AutoFitPainterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.ResponsivePainterTests.setUpClass()

    def test_small_cells_keep_labels_readings_units_and_hit_targets(self):
        from native_card import formatted

        data = dict(
            time=time.time(),
            cpu_temp=85,
            cpu_usage=100,
            cpu_power=0,
            gpu_fan_rpm=5600,
            battery_charge_watts=12.3,
            net_download=1234.56,
        )
        for language in ("zh-CN", "en"):
            sizes = ((132, 132, 6), (200, 150, 4), (160, 320, 4), (480, 112, 4))
            for width, height, count in sizes:
                for dpr in (1, 1.75):
                    with self.subTest(lang=language, width=width, height=height, dpr=dpr):
                        config, prefs = free_card(width, height, count)
                        config.update(language=language, skin="card")
                        _, card, drawn = fixtures.ResponsivePainterTests.render(config, data, dpr)
                        self.assertFalse(drawn.overflows, drawn.overflows)
                        self.assertEqual(
                            [run["text"] for run in drawn.runs],
                            [
                                part
                                for metric in prefs["content"]
                                for part in formatted(data, metric, prefs)
                            ],
                        )
                        self.assertEqual(len(drawn.labels), count + 1)
                        for label in drawn.labels:
                            self.assertNotIn("…", label["text"])
                            self.assertTrue(label["glyph_fits"], label)
                            self.assertGreaterEqual(label["font"], 10)
                        for index, run in enumerate(drawn.runs):
                            self.assertGreaterEqual(run["font"], 9 if index % 2 else 12)
                        layout = responsive_plan(
                            card.width(), card.height(), prefs["content"], prefs
                        )
                        for reading in layout.readings:
                            box = reading.box
                            center = (box.x + box.width / 2, box.y + box.height / 2)
                            self.assertEqual(card.metricAt(*center), reading.index)
                            self.assertTrue(card.metricLabelAt(*center))

    def test_narrow_gauge_has_room_for_the_exact_readout(self):
        config, prefs = free_card(80, 150, 1, title=False)
        prefs.update(presentation="ring", content=["net_download"])
        config["language"] = "en"
        data = dict(time=time.time(), net_download=1234.56)
        _, _, drawn = fixtures.ResponsivePainterTests.render(config, data)
        self.assertFalse(drawn.overflows, drawn.overflows)
        self.assertEqual([run["text"] for run in drawn.runs], ["1234.56", "MB/s"])
        self.assertTrue(drawn.labels[0]["glyph_fits"])

    def test_fonts_grow_and_missing_channels_keep_their_places(self):
        data = dict(time=time.time(), cpu_temp=0)
        sizes = []
        for width, height in ((160, 160), (280, 240)):
            config, _ = free_card(width, height)
            _, _, drawn = fixtures.ResponsivePainterTests.render(config, data)
            self.assertEqual([run["text"] for run in drawn.runs], ["0", "°C", "—", "—", "—"])
            sizes.append((drawn.labels[1]["font"], drawn.runs[0]["font"], drawn.runs[1]["font"]))
        for small, large in zip(*sizes):
            self.assertGreater(large, small)
