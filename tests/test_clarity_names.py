"""Display names stay separate from sensor identities, units and user-provided text."""

import copy
import unittest
from unittest.mock import patch

import native_controller as controls
from compact_labels import COMPACT_LABELS, display_label, metric_names
from external_sensor import PROVIDER
from localization import LANGUAGES, translate
from metrics import METRICS
from stats_config import DEFAULT


class ReadingNameTests(unittest.TestCase):
    def setUp(self):
        with patch.object(controls, "load", return_value=copy.deepcopy(DEFAULT)):
            self.ui = controls.Controller()
        self.addCleanup(self.ui.close)

    def test_plain_language_retains_technical_terms_in_picker_and_search(self):
        for language, name, technical in (
            ("zh-CN", "处理器功耗", "CPU 封装功率"),
            ("zh-TW", "處理器功耗", "CPU 封裝功率"),
            ("en", "CPU power", "CPU package power"),
        ):
            self.ui.change("language", language)
            rows = [self.ui.metricRowsFor("cpu"), self.ui.sensorRows, self.ui.catalog["metrics"]]
            for collection in rows:
                row = next(item for item in collection if item["id"] == "cpu_power")
                self.assertEqual((row["label"], row["technical_label"]), (name, technical))
                for term in (technical, name, "cpu_power", "CPU 封装功率", "CPU package power", "W"):
                    self.assertIn(term, row["search"])
                if language == "zh-CN":
                    self.assertIn("CPU功耗", row["search"])
                    self.assertIn("CPU封装功率", row["search"])
            template = next(item for item in self.ui.catalog["templates"] if item["id"] == "power")
            self.assertIn(name, template["search"])
            self.assertIn(technical, template["search"])
        self.assertEqual(METRICS["cpu_power"]["label"], "CPU 封装功率")

    def test_original_names_and_units_survive_each_language(self):
        for language in LANGUAGES:
            for key in COMPACT_LABELS:
                row = metric_names(key, language)
                self.assertEqual(row["label"], display_label(key, language))
                self.assertEqual(row["technical_label"] or row["label"],
                                 translate(METRICS[key]["label"], language))
                self.assertIn(METRICS[key]["unit"], row["search"])
                self.assertIn(row["label"], row["search"])
            for first, second in (
                ("gpu_asic_power", "gpu_power"), ("gpu_fan_percent", "gpu_fan_rpm"),
                ("battery_charge_watts", "battery_discharge_watts"),
                ("net_rx_link", "net_download"),
            ):
                self.assertNotEqual(display_label(first, language), display_label(second, language))

    def test_dashboard_picker_and_history_agree_without_changing_ids(self):
        expected = {"cpu_usage": "处理器使用率", "gpu_usage": "显卡使用率", "ram_percent": "内存占用",
                    "cpu_temp": "处理器温度", "gpu_temp": "显卡温度", "cpu_fan_rpm": "处理器风扇转速"}
        history = {row["id"]: row for row in self.ui.historyMetricChoices}
        for row in self.ui.dashboardSnapshot()["cards"]:
            metric = row["metric"]
            self.assertEqual(row["label"], expected[metric])
            self.assertEqual(row["technical_label"], METRICS[metric]["label"])
            self.assertEqual(history[row["history"]]["label"], row["label"])
            info = self.ui.metricInfoFor("cpu", metric)
            self.assertEqual(info["label"], row["label"])
            self.assertEqual(info["icon"], row["icon"])
        self.ui.change("language", "en")
        self.assertEqual(set(history), {row["id"] for row in self.ui.historyMetricChoices})

    def test_power_labels_on_bar_and_in_grouped_readings(self):
        ui = self.ui
        live = next(row for row in ui.topBarRows() if row["metric"] == "gpu_power")
        self.assertEqual((live["label"], live["technical_label"]), ("显卡功耗", "GPU 功率"))
        self.assertEqual(live["bar_label"], COMPACT_LABELS["gpu_power"]["zh-CN"])
        cpu = next(row for row in ui.topBarDraftRows() if row["metric"] == "cpu_usage")
        self.assertTrue(ui.setTopBarGroupMetrics(cpu["id"], ["cpu_usage", "cpu_power"]))
        group = next(row for row in ui.topBarDraftRows() if row["id"] == cpu["id"])
        self.assertEqual(group["group_rows"][1]["label"], "处理器功耗")
        self.assertEqual(group["group_rows"][1]["technical_label"], "CPU 封装功率")
        self.assertEqual(ui.metricInfoFor("gpu", "gpu_asic_power")["label"], "显卡芯片功耗")

    def test_external_sensor_names_are_never_translated_or_reclassified(self):
        self.ui.change("language", "en")
        binding = dict(provider=PROVIDER, sensor_id="/fixture/power/0", sensor_type="Power",
                       name="CPU 封装功率", hardware_name="Demo")
        self.ui._draft["widgets"]["cpu"]["sensor_bindings"] = {"external_1": binding}
        info = self.ui.metricInfoFor("cpu", "external_1")
        self.assertEqual(info["label"], binding["name"])
        self.assertEqual(info["technical_label"], "")
        self.assertEqual(info["icon"], "power")

    def test_monitor_choices_distinguish_primary_and_disconnected(self):
        self.ui._preview_screens = [dict(native_id="displayA", label="Monitor", primary=True),
                                    dict(native_id="displayB", label="Monitor")]
        self.ui.changeTopBar("screens", ["displayC"])
        rows = {r["id"]: (r["primary"], r["disconnected"]) for r in self.ui.topBarScreenChoices}
        self.assertEqual(rows, {"displayA": (True, False), "displayB": (False, False),
                                "displayC": (False, True)})

    def test_widget_trend_uses_the_draft_gpu_and_temperature_precision(self):
        ui = self.ui
        ui.changeWidget("gpu", "gpu_target", "1")
        ui.changeWidget("gpu", "temperature_unit", "F")
        ui.changeWidget("gpu", "precision", "1")
        ui._history.extend([
            {"gpus": {"1": {"gpu_temp": 0}}, "gpu_temp": 70},
            {"gpus": {"0": {"gpu_temp": 90}}, "gpu_temp": 90},
            {"gpus": {"1": {"gpu_temp": 25}}},
            {"gpus": {"1": {"gpu_temp": float("nan")}}},
        ])
        self.assertEqual(ui.widgetTrendFor("gpu", "gpu_temp"),
                         dict(points=[32.0, None, 77.0, None], count=2, low="32.0 °F", high="77.0 °F"))

    def test_widget_trend_keeps_only_the_current_adapter_and_real_zeros(self):
        ui = self.ui
        ui.changeWidget("cpu", "content", ["net_download"])
        ui.changeWidget("cpu", "network_unit", "Mbps")
        ui._history.extend([
            dict(network_active="old", net_download=5, networks={"old": dict(net_download=5)}),
            dict(network_active="old", net_download=3, networks={"new": dict(net_download=0)}),
            dict(network_active="new", net_download=2, networks={"new": dict(net_download=2)}),
        ])
        ui._data = ui._history[-1]
        self.assertEqual(ui.widgetTrendFor("cpu", "net_download"),
                         dict(points=[None, 0.0, 16.0], count=2, low="0.00 Mbps", high="16.00 Mbps"))

    def test_widget_trend_excludes_unselected_metrics_and_expired_samples(self):
        ui = self.ui
        ui._history.extend(dict(cpu_temp=i, gpu_usage=90) for i in range(45))
        empty = dict(points=[], count=0, low="—", high="—")
        self.assertEqual(ui.widgetTrendFor("cpu", "gpu_usage"), empty)
        self.assertEqual(ui.widgetTrendFor("missing", "cpu_temp"), empty)
        self.assertEqual(ui.widgetTrendFor("cpu", "cpu_temp")["points"], list(range(5, 45)))
        ui._history.clear()
        ui._history.append({})
        self.assertEqual(ui.widgetTrendFor("cpu", "cpu_temp"), dict(empty, points=[None]))
