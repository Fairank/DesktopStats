"""Deterministic, isolated alert windows, settings and recovery telemetry."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from health_monitor import Alarm, HealthMonitor, options_from
from memory_pressure import MemorySample

OK = MemorySample(10000, 10000)
BASE = 1800000000


class AlarmTests(unittest.TestCase):
    def test_all_five_rules_thresholds_hysteresis_and_cooldown(self):
        opts = options_from({})
        alarm = Alarm()
        bad = dict(cpu=96, gpu=87, vram=95, ram=3, commit=3.9)
        for t in range(5):
            self.assertEqual(alarm.check(opts, bad, t), [])
        self.assertEqual(set(alarm.check(opts, bad, 5)), set(bad))
        alarm.check(opts, dict(cpu=94, gpu=86, vram=93, ram=3.1, commit=4.1), 6)
        self.assertEqual(alarm.active, set(bad))
        alarm.check(opts, dict(cpu=92, gpu=82, vram=90, ram=4, commit=6), 7)
        self.assertFalse(alarm.active)
        for t in range(8, 15):
            self.assertEqual(alarm.check(opts, bad, t), [])
        self.assertEqual(alarm.check(opts, bad, 301), [])
        for t in range(302, 306):
            self.assertEqual(alarm.check(opts, bad, t), [])
        self.assertEqual(set(alarm.check(opts, bad, 306)), set(bad))

    def test_missing_or_short_samples_and_sleep_do_not_latch(self):
        alarm = Alarm()
        opts = options_from({"rule.gpu": False})
        for t in (0, 1, 2, 3, 4, 55, 56, 57, 58, 59, 60, 61, 62, 63):
            reading = 105 if t != 59 else float("nan")
            self.assertEqual(alarm.check(opts, dict(cpu=reading, gpu=90), t), [])
        self.assertEqual(alarm.check(opts, {"cpu": 105}, 64), [])
        self.assertEqual(alarm.check(opts, {"cpu": 105}, 65), ["cpu"])
        self.assertFalse(alarm.check(options_from({"enabled": False}), {"cpu": 105}, 66))
        self.assertFalse(alarm.active)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.changed = Mock()
        self.snapshot = self.enterContext(patch("process_snapshot.WindowsProcessSnapshot"))
        self.snapshot.return_value.read.return_value = {"rows": []}
        self.m = HealthMonitor(self.folder, self.changed)
        self.addCleanup(self.m.close)

    def tick(self, t, memory=OK, *, stamp=None, cpu=77, protected=False, hibernate=False):
        sample = dict(time=BASE+t if stamp is None else stamp, cpu_temp=cpu, gpu_temp=65, vram_percent=40)
        return self.m.update(memory, protected, sample, t, BASE+t, hibernate=hibernate)

    def test_options_persist_separately_and_reject_invalid_values(self):
        for name, value in (("limit.cpu", 110.1), ("limit.ram", float("nan")), ("notify", 1),
                            ("enabled", "yes"), ("rule.fake", True), ("limit.cpu", False),
                            ("limit.commit", 0), ("no.such.option", True)):
            self.assertFalse(self.m.set_option(name, value))
        self.assertFalse(self.m.path.exists())
        for name, value in (("limit.ram", 2.5), ("rule.gpu", False), ("notify", False),
                            ("adaptive", False), ("processes", False)):
            self.assertTrue(self.m.set_option(name, value))
        self.assertFalse((self.folder / "preferences.json").exists())
        restored = HealthMonitor(self.folder, self.changed)
        self.assertEqual(self.m.options, restored.options)
        self.assertIn("gpu", restored.sources())
        self.assertTrue(restored.set_option("rule.vram", False))
        self.assertNotIn("gpu", restored.sources())
        self.assertTrue(restored.set_option("enabled", False))
        self.assertFalse(restored.sources())
        with patch("health_monitor.write_json", side_effect=PermissionError):
            self.assertFalse(self.m.set_option("limit.ram", 6))
        self.assertEqual(self.m.options["limit.ram"], 2.5)

    def test_stale_hardware_is_absent_and_memory_alerts_remain_independent(self):
        for t in range(6):
            result = self.tick(t, MemorySample(5000, 2900), cpu=100, stamp=BASE-10)
        self.assertEqual(result, ["commit"])
        state = self.m.state("busy", 2)
        self.assertEqual(state["mode"], "busy")
        self.assertIsNone(state["readings"]["cpu"])
        self.assertEqual(state["active"], ["commit"])
        self.m.close()
        self.assertEqual(self.m.events()[0]["keys"], ["commit"])
        self.changed.assert_called()

    def test_one_hot_sample_cannot_trigger_an_alarm_on_repeated_timer_ticks(self):
        for t in range(7):
            self.assertEqual(self.tick(t, stamp=BASE, cpu=99), [])
        self.assertEqual(self.tick(7, cpu=100), ["cpu"])

    def test_pressure_hibernate_and_resume_even_if_alerts_disabled(self):
        self.m.set_option("enabled", False)
        self.tick(0)
        self.tick(1, MemorySample(1000, 1800), protected=True)
        self.tick(4, MemorySample(410, 610), protected=True, hibernate=True)
        self.assertEqual(self.m.state("normal", 1)["interval"], 5)
        self.tick(40)
        self.m.close()
        events = self.m.events()
        self.assertEqual([r["kind"] for r in events], ["recovered", "hibernate", "pressure"])
        self.assertEqual(events[-1]["keys"], ["ram", "commit"])
        self.assertFalse(self.m.detail(events[1]["id"])["points"][-1]["cpu"])
        self.assertFalse(self.m.protected)

    def test_notifications_disabled_still_logs_and_opt_out_skips_processes(self):
        self.m.set_option("processes", False)
        self.m.set_option("notify", False)
        for second in range(10):
            self.assertFalse(self.tick(second, cpu=99))
        self.m.close()
        self.snapshot.assert_not_called()
        self.assertEqual(len(self.m.events()), 1)
        self.assertEqual(self.m.events()[0]["kind"], "alert")

    def test_corrupt_settings_and_write_failure_never_cancel_protection(self):
        self.m.path.write_bytes(b'[bad json')
        self.assertEqual(HealthMonitor(self.folder, self.changed).options, options_from({}))
        with patch.object(self.m.writer, "write", side_effect=PermissionError), self.assertLogs(level="WARNING"):
            self.tick(0, MemorySample(123, 1100), protected=True)
            self.m.close()
            self.assertTrue(self.m.failed)
        self.assertTrue(self.m.protected)
        self.assertEqual(json.loads(json.dumps(self.m.state("normal", 1)))["level"], "critical")
