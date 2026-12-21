"""Real Qt font metrics for shallow, single-line widgets. No desktop windows."""

import time
import unittest

import test_responsive_layout as fixtures

from native_card import formatted
from responsive_layout import responsive_plan


def strip_config(width, height, count, *, language="en", title=False):
    config, prefs = fixtures.configuration(width, height, count, title=title)
    prefs["form"] = "free"
    config.update(language=language, skin="card")
    return config, prefs


class StripPaintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.ResponsivePainterTests.setUpClass()

    def render(self, config, data, dpr=1):
        prefs = config["widgets"]["test"]
        _, card, drawn = fixtures.ResponsivePainterTests.render(config, data, dpr)
        self.assertEqual((card.width(), card.height()), (prefs["width"], prefs["height"]))
        layout = responsive_plan(card.width(), card.height(), prefs["content"], prefs)
        self.assertEqual([r.mode for r in layout.readings], ["strip"] * len(prefs["content"]))
        self.assertFalse(drawn.overflows, drawn.overflows)
        for label in drawn.labels:
            self.assertTrue(label["glyph_fits"], label)
            self.assertNotIn("…", label["text"])
        expected = []
        for reading in layout.readings:
            box = reading.box
            center = box.x + box.width / 2, box.y + box.height / 2
            self.assertEqual(card.metricAt(*center), reading.index)
            self.assertTrue(card.metricLabelAt(*center))
            number, unit = formatted(data, reading.metric, prefs)
            expected.append(number)
            if number != "—" and unit:
                expected.append(unit)
        self.assertEqual([run["text"] for run in drawn.runs], expected)
        return card, drawn, layout

    def test_six_cells_fit_small_and_large_fonts_in_both_languages(self):
        data = dict(
            time=time.time(),
            cpu_temp=85,
            cpu_usage=100,
            cpu_power=0,
            gpu_fan_rpm=5600,
            battery_charge_watts=12.3,
            net_download=1234.56,
        )
        for language in ("en", "zh-CN"):
            for width in (440, 716, 1280):
                for height in (16, 24, 37):
                    for dpr in (1, 1.75):
                        with self.subTest(lang=language, w=width, h=height, dpr=dpr):
                            config, prefs = strip_config(width, height, 6, language=language)
                            prefs["temperature_unit"] = "F"
                            card, drawn, layout = self.render(config, data, dpr)
                            if width == 1280:
                                self.assertEqual(len(drawn.labels), 6)
                            for value, unit in zip(drawn.runs[::2], drawn.runs[1::2]):
                                self.assertEqual(value["baseline"], unit["baseline"])
                                self.assertGreaterEqual(value["font"], 12)
                                self.assertGreaterEqual(unit["font"], 9)
                            self.assertEqual(len(layout.separators), 5)
                            for divider in layout.separators:
                                self.assertEqual(card.metricAt(divider.x, height / 2), -1)

    def test_extreme_width_retains_precision_zero_and_missing_data(self):
        config, prefs = strip_config(80, 16, 1)
        prefs["content"] = ["net_download"]
        for value in (123456789.12, 0, None):
            with self.subTest(value=value):
                data = dict(time=time.time(), net_download=value)
                _, drawn, _ = self.render(config, data)
                if value == 123456789.12:
                    self.assertEqual([r["text"] for r in drawn.runs], ["123456789.12", "MB/s"])
                    self.assertFalse(drawn.labels)
                elif value is None:
                    self.assertEqual([r["text"] for r in drawn.runs], ["—"])

    def test_strip_text_grows_with_height_even_when_title_is_enabled(self):
        data = dict(time=time.time(), cpu_temp=85)
        sizes = []
        for height in (16, 26, 37, 52):
            config, prefs = strip_config(260, height, 1, title=True)
            _, drawn, layout = self.render(config, data)
            self.assertIsNone(layout.title)
            self.assertTrue(prefs["show_title"])
            self.assertEqual(len(drawn.labels), 1)
            sizes.append((drawn.labels[0]["font"], drawn.runs[0]["font"], drawn.runs[1]["font"]))
        for values in zip(*sizes):
            self.assertEqual(list(values), sorted(values))
            self.assertGreater(values[-1], values[0])

    def test_hover_keeps_literal_channel_name_when_only_value_fits(self):
        config, prefs = strip_config(80, 16, 1)
        name = "Front intake fan · 主板风扇 / controller A"
        prefs.update(
            content=["external_1"],
            sensor_bindings={
                "external_1": dict(
                    provider="LibreHardwareMonitor",
                    sensor_id="/fan/0",
                    sensor_type="Fan",
                    name=name,
                    hardware_name="Test device",
                )
            },
        )
        data = dict(
            time=time.time(),
            external_sensors={"/fan/0": dict(type="Fan", id="/fan/0", unit="RPM", value=5600)},
        )
        card, drawn, _ = self.render(config, data, 1.75)
        self.assertFalse(drawn.labels)
        self.assertEqual(card.metricLabelAt(40, 8), name)
