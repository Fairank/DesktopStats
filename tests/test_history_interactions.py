"""History interactions driven through the offscreen settings window."""
import math
import unittest
from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from metrics import METRICS
from tests import test_workspace_ui as fixture


class HistoryInteractionTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        fetch = self.history.query.side_effect

        def query(metric, period, **kwargs):
            row = fetch(metric, period, **kwargs)
            row["unit"] = METRICS[metric]["unit"]
            return row

        self.history.query.side_effect = query
        choices = self.ui.historyMetricChoices
        self.keys = [next(row["id"] for row in choices if self.ui._history_choices[row["id"]][0] == metric)
                     for metric in ("cpu_usage", "gpu_usage", "cpu_temp", "ram_percent")]
        self.window.openDashboardHistory(self.keys)
        QTest.qWait(50)
        self.page = self.item("historyPage")
        self.chart = self.item("historyTrendChart")

    def series(self):
        return self.chart.property("series").toVariant()

    def test_legend_swaps_primary_without_losing_series_or_changing_colours(self):
        colours = {row["id"]: row["color"] for row in self.series()}
        self.assertEqual(len(set(colours.values())), 4)
        self.assertFalse(self.item("historyAddCompare").isEnabled())
        self.click("historyPrimary_2")
        self.assertEqual(self.page.property("selectedId"), self.keys[2])
        self.assertEqual(self.item("historyLatestUnit").property("text"), METRICS["cpu_temp"]["unit"])
        self.assertEqual({row["id"]: row["color"] for row in self.series()}, colours)
        self.click("historyRemove_1")
        self.assertTrue(self.item("historyAddCompare").isEnabled())
        del colours[self.keys[1]]
        self.assertEqual({row["id"]: row["color"] for row in self.series()}, colours)
        self.assertFalse(self.ui.dirty)

    def test_summary_clicks_locate_real_buckets_and_escape_restores_chart(self):
        self.resize(720, 600)
        for field in ("peak", "minimum"):
            primary = self.series()[0]
            values = [point["raw"] for point in primary["points"] if point]
            extreme = (max if field == "peak" else min)(values, key=lambda point: point[field])
            self.click("historyStat_" + field)
            self.assertEqual(self.chart.property("hoverTimestamp"), extreme["timestamp"])
            self.assertTrue(self.chart.hasActiveFocus())
            box = self.item("trendHoverReadout")
            self.assertTrue(box.isVisible())
            self.assertLessEqual(box.y() + box.height(), self.chart.height())
            self.assertEqual(len(self.chart.property("hoverRows").toVariant()), 4)
            QTest.keyClick(self.window, Qt.Key_Escape)
            self.assertTrue(self.window.isVisible())
            self.assertTrue(math.isnan(self.chart.property("hoverTimestamp")))

    def test_open_from_another_page_resets_dates_comparison_scroll_and_cursor(self):
        self.resize(720, 600)
        self.page.setProperty("period", "1h")
        self.page.selectDay((date.today() - timedelta(days=1)).isoformat())
        self.click("historyStat_peak")
        flick = self.item("historyPageScroll").property("contentItem")
        flick.setProperty("contentY", 100)
        self.click("nav_1")
        self.history.query.reset_mock()
        self.window.openDashboardHistory([self.keys[1]])
        QTest.qWait(50)
        self.assertEqual(self.page.property("calendarDay"), "live")
        self.assertEqual(self.page.property("period"), "10m")
        self.assertEqual([row["id"] for row in self.series()], self.keys[1:2])
        self.assertEqual(flick.property("contentY"), 0)
        self.assertTrue(math.isnan(self.chart.property("hoverTimestamp")))
        self.assertEqual(self.history.query.call_count, 1)
        self.assertEqual(self.history.query.call_args.args, ("gpu_usage", "10m"))

    def test_relative_scale_does_not_convert_missing_means_to_zero(self):
        fetch = self.history.query.side_effect

        def query(metric, period, **kwargs):
            row = fetch(metric, period, **kwargs)
            if metric == "cpu_temp":
                row["points"][0]["mean"] = None
            return row

        self.history.query.side_effect = query
        self.page.refresh()
        series = self.series()
        self.assertIsNone(series[2]["points"][0])
        self.chart.setProperty("hoverTimestamp", series[0]["points"][0]["timestamp"])
        readouts = self.chart.property("hoverRows").toVariant()
        self.assertEqual(readouts[2]["value"], "—")
        self.assertNotEqual(readouts[0]["value"], "—")
