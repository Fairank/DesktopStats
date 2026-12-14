"""Regression coverage for the independent bar, device counters and calendar history."""
import copy
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from PySide6.QtCore import QObject
from PySide6.QtTest import QTest
from activity_sensors import Activity
from metrics import METRICS
from native_runtime import Runtime
from storage_sensor import decode_health
from top_bar_config import screen_defaults, screen_rows, screen_style, validate_top_bar
from tests import test_workspace_ui as fixture
from tests.test_storage_sensor import response


class HardwareAndLayoutTests(unittest.TestCase):
    def test_nvme_little_endian_counter_units_and_unavailable_data(self):
        raw = bytearray(response())
        self.assertIsNone(decode_health(bytes(raw))["storage_read_tb"])
        for offset, value in ((32, 1953125), (48, 3906250), (128, 335)):
            raw[48+offset:64+offset] = value.to_bytes(16, "little")
        row = decode_health(bytes(raw))
        self.assertEqual((row["storage_read_tb"], row["storage_write_tb"], row["storage_power_hours"]),
                         (1, 2, 335))

    def test_link_is_independent_of_throughput_and_no_extra_probes(self):
        source = Activity()
        source._network_source = Mock()
        source._network_initialized = True
        source._network_source.read.return_value = {"TEST":dict(
            bytes_recv=60, bytes_sent=10, isup=True, rx_link=2500000000, tx_link=1000000000,
            dropin=3, dropout=4)}
        state = source.network(1)
        self.assertEqual((state["net_rx_link"],state["net_tx_link"],state["net_discards"]),(2500,1000,7))
        self.assertIsNone(state["net_download"])
        self.assertEqual(source._network_source.read.call_count, 1)

    def test_disk_latency_is_not_fabricated_across_warmup_or_reset(self):
        source = Activity()
        source.disk_timings = Mock()
        source.disk_timings.read.return_value = {"PhysicalDrive0":.35, "_Total":.39}
        disk = SimpleNamespace(read_bytes=0,write_bytes=0)
        with patch("activity_sensors.psutil.disk_io_counters",return_value={"PhysicalDrive0":disk}):
            self.assertNotIn("disk_latency_ms",source.disk(1))
            disk.read_bytes=12000
            sample=source.disk(2)
            self.assertEqual(sample["disk_latency_ms"],.39)
            self.assertEqual(sample["disks"]["PhysicalDrive0"]["disk_latency_ms"],.35)
            disk.read_bytes=0
            self.assertNotIn("disk_latency_ms",source.disk(3))
            source.close()
            source.disk_timings.clear.assert_called()

    def test_screen_layout_reconciliation_and_rejection(self):
        bar=validate_top_bar({})
        spec=screen_defaults(dict(top_bar=bar))
        spec.update(height=40,glass_transparency=63)
        spec["entries"][0].update(visible=False)
        bar["screen_layouts"]={"DISPLAY2":spec}
        rows=[dict(id=row["id"],placement="left") for row in bar["items"]]
        self.assertIs(screen_rows(rows,None),rows)
        self.assertEqual(len(screen_rows(rows,spec)),len(rows)-1)
        self.assertEqual(screen_style({"glass_transparency":10},spec)["glass_transparency"],63)
        bar["items"].pop(0)
        restored=validate_top_bar(bar)
        self.assertEqual(len(restored["screen_layouts"]["DISPLAY2"]["entries"]),len(bar["items"]))
        spec["height"]=60
        with self.assertRaises(ValueError):
            validate_top_bar(bar)
        spec["height"]=32
        spec["entries"].append(copy.deepcopy(spec["entries"][0]))
        with self.assertRaises(ValueError):
            validate_top_bar(bar)

    def test_unlock_revalidates_windows_and_does_nothing_after_shutdown(self):
        bar, widget, bridge, settings = Mock(),Mock(),Mock(),Mock()
        target=SimpleNamespace(shutting_down=False, top_bar=bar, settings_material=settings,
                               widgets={"w":widget},widget_materials={"w":bridge})
        def rebind(_):
            target.widgets["w"]=Mock()
        bar.refresh_materials.side_effect=rebind
        Runtime._refresh_after_unlock(target)
        bridge.request.assert_not_called()
        settings.request.assert_called_once_with("composition_changed")
        target.shutting_down=True
        Runtime._refresh_after_unlock(target)
        bar.refresh_materials.assert_called_once()


class ScreenAndCalendarTests(unittest.TestCase):
    setUpClass=classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp=fixture.IntegratedWorkspaceTests.setUp
    tearDown=fixture.IntegratedWorkspaceTests.tearDown
    item=fixture.IntegratedWorkspaceTests.item
    click=fixture.IntegratedWorkspaceTests.click

    def test_calendar_comparison_uses_local_midnight_and_real_units(self):
        fetch=self.history.query.side_effect
        def query(metric,period,**kwargs):
            row=fetch(metric,period,**kwargs)
            row["unit"]=METRICS[metric]["unit"]
            return row
        self.history.query.side_effect=query
        yesterday=date.today()-timedelta(days=1)
        span="day:"+yesterday.isoformat()
        choices=list(self.ui.historyMetricChoices)
        usage=next(r["id"] for r in choices if r["unit"]=="%")
        power=next(r["id"] for r in choices if r["unit"]=="W")
        self.ui.historyCompare([usage,power],span)
        params=[call.kwargs for call in self.history.query.call_args_list[-2:]]
        for row in params:
            self.assertEqual(datetime.fromtimestamp(row["calendar_start"]).date(),yesterday)
            self.assertEqual(datetime.fromtimestamp(row["end"]).date(),date.today())
        self.assertEqual(params[0],params[1])
        self.assertEqual(self.ui.historyQuery(usage,"day:invalid")["state"],"error")
        self.click("nav_4")
        page=self.item("historyPage")
        page.choose(usage)
        page.selectDay(yesterday.isoformat())
        page.toggleCompare(power)
        QTest.qWait(80)
        self.assertTrue(page.property("mixedUnits"))
        self.assertFalse(self.window.findChild(QObject,"historyRefreshTimer").property("running"))
        chart=self.item("historyTrendChart")
        series=chart.property("series").toVariant()
        self.assertEqual(len(series),2)
        self.assertEqual(series[1]["sourceUnit"],"W")
        self.assertTrue(any(p is None for p in series[1]["points"]))
        chart.setProperty("hoverTimestamp",self.now-600)
        self.assertEqual(chart.property("hoverRows").toVariant()[1]["unit"],"W")
        page.selectDay("live")
        self.assertTrue(self.window.findChild(QObject,"historyRefreshTimer").property("running"))

    def test_display_changes_do_not_mutate_shared_layout(self):
        self.ui._preview_screens=[dict(id=k,native_id=k,label=k,x=i*1920,y=0,width=1920,height=1080,primary=i==0) for i,k in enumerate(("A","B"))]
        self.window.setProperty("page",3)
        self.ui.previewChanged.emit()
        editor=self.item("topBarSettings")
        editor.setProperty("barOptionsOpen",True)
        QTest.qWait(100)
        initial=copy.deepcopy(self.ui._draft["top_bar"])
        item=initial["items"][0]["id"]
        self.assertFalse(self.ui.editScreenLayout("missing","","enabled",True))
        self.assertTrue(self.ui.editScreenLayout("A","","enabled",True))
        self.assertTrue(self.ui.editScreenLayout("A","","height",40))
        self.assertTrue(self.ui.editScreenLayout("A",item,"move",1))
        self.assertTrue(self.ui.editScreenLayout("A",item,"visible",False))
        QTest.qWait(40)
        self.assertEqual(self.item("screenLayoutHeight").property("value"),"40")
        bar=copy.deepcopy(self.ui._draft["top_bar"])
        custom=bar.pop("screen_layouts")
        self.assertEqual(bar,initial)
        self.assertEqual(set(custom),{"A"})
        self.assertFalse(custom["A"]["entries"][1]["visible"])
        self.assertTrue(self.ui.editScreenLayout("A","","enabled",False))
        self.assertEqual(self.ui._draft["top_bar"],initial)
