"""Deterministic worker timing with synthetic readings. No hardware, no desktop."""

import copy
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from PySide6.QtWidgets import QApplication

import native_controller as controls
from adaptive_sampling import SamplingPolicy, trend_frame
from stats_config import DEFAULT

QUIET = dict(cpu_usage=10, gpu_usage=0, ram_percent=40, vram_percent=20)
WARM = dict(cpu_usage=42, gpu_usage=15, ram_percent=52, vram_percent=38)
BUSY = dict(cpu_usage=36, gpu_usage=96, ram_percent=60, vram_percent=85)


class CadenceTests(unittest.TestCase):
    def setUp(self):
        self.policy = SamplingPolicy()

    def decide(self, time, data=QUIET, requested=1, **overrides):
        flags = dict(enabled=True, interactive=False, reduced=False)
        return self.policy.select(data, time, requested, **(flags | overrides))

    def test_each_kind_of_sustained_load_enters_busy_and_short_spikes_do_not(self):
        for key, value in (("gpu_usage", 85), ("cpu_usage", 92), ("ram_percent", 95), ("vram_percent", 98)):
            with self.subTest(metric=key):
                self.policy = SamplingPolicy()
                data = QUIET | {key: value}
                self.assertEqual(self.decide(0, data), ("normal", 1))
                self.assertEqual(self.decide(3, data), ("normal", 1))
                self.decide(4, WARM)
                self.assertEqual(self.decide(5, data), ("normal", 1))
                self.assertEqual(self.decide(9, data), ("busy", 2))

    def test_busy_hysteresis_and_longer_saved_interval(self):
        for t in range(5):
            self.decide(t, BUSY)
        self.decide(6, WARM)
        self.assertEqual(self.decide(10, WARM | {"cpu_usage": 71}), ("busy", 2))
        self.assertEqual(self.decide(12, WARM, requested=5), ("busy", 5))
        self.assertEqual(self.decide(18, WARM), ("busy", 2))
        self.assertEqual(self.decide(22, WARM), ("normal", 1))

    def test_idle_requires_real_low_usage_and_wakes_on_load_or_interaction(self):
        for t in range(30):
            self.assertEqual(self.decide(t), ("normal", 1))
        self.assertEqual(self.decide(30), ("idle", 3))
        self.assertEqual(self.decide(33, QUIET | {"cpu_usage": 25}), ("idle", 3))
        self.assertEqual(self.decide(36, BUSY), ("normal", 1))
        self.assertEqual(self.decide(40, BUSY), ("busy", 2))
        self.assertEqual(self.decide(42, BUSY, interactive=True), ("normal", 1))
        for time in range(50, 81, 5):
            result = self.decide(time, requested=5)
        self.assertEqual(result, ("idle", 5))
        self.assertEqual(self.decide(82, interactive=True), ("normal", 1))

    def test_gaps_missing_values_and_sleep_do_not_count_as_consecutive(self):
        for missing in (None, {"cpu_usage": None}, {"cpu_usage": False},
                        {"cpu_usage": 2, "gpu_usage": float("nan")}):
            with self.subTest(missing=missing):
                for time in range(0, 30, 2):
                    self.decide(time)
                self.assertEqual(self.decide(29, missing), ("normal", 1))
                self.assertEqual(self.decide(31), ("normal", 1))
                self.assertEqual(self.decide(1400), ("normal", 1))
                self.assertEqual(self.decide(0), ("normal", 1))

    def test_protection_precedes_disabled_policy_and_resets_the_candidate(self):
        self.decide(1, BUSY)
        self.assertEqual(self.decide(5, BUSY), ("busy", 2))
        self.assertEqual(self.decide(7, BUSY, enabled=False), ("normal", 1))
        self.assertEqual(self.decide(8, BUSY, enabled=False, interactive=True, reduced=True),
                         ("low_memory", 5))
        self.assertEqual(self.decide(13, BUSY, requested=.1), ("normal", .1))

    def test_synthetic_minute_has_fewer_polls_without_changing_config(self):
        def polls(sample, enabled):
            policy = SamplingPolicy()
            now = count = 0
            while now < 60:
                _, interval = policy.select(sample, now, 1, enabled=enabled, interactive=False, reduced=False)
                count += 1
                now += interval
            return count
        self.assertEqual(polls(WARM, True), 60)
        self.assertEqual(polls(QUIET, False), 60)
        self.assertEqual(polls(BUSY, True), 32)
        self.assertEqual(polls(QUIET, True), 40)

    def test_chart_data_keeps_external_bindings_and_original_metric_sources(self):
        frame = dict(time=15, **BUSY, metric_sources={"gpu_usage": "Synthetic"},
                     metric_timestamps={"gpu_usage": 14}, external_sensors={"fan": {"value": 700}},
                     gpus={"1": {"gpu_usage": 52}}, cpu_per_core=[1, 2],
                     runtime_status={"channel_sampling": {"health": "ok"}}, provider_status={"status": "ok"})
        copy_frame = trend_frame(frame)
        self.assertIn("runtime_status", frame)
        for key in ("runtime_status", "provider_status", "cpu_per_core"):
            self.assertNotIn(key, copy_frame)
        for key in ("time", "metric_sources", "metric_timestamps", "external_sensors", "gpus"):
            self.assertIs(copy_frame[key], frame[key])


class AdaptiveWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise RuntimeError("Use tools/test_isolated.py")

    def test_worker_switches_motion_and_preserves_all_real_samples_and_preferences(self):
        config = copy.deepcopy(DEFAULT)
        config["refresh"] = 1
        with patch.object(controls, "load", return_value=config):
            ui = controls.Controller()
        self.addCleanup(ui.close)
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("No child processes")))
        self.enterContext(patch.object(controls, "save", side_effect=AssertionError("No writes")))
        self.enterContext(patch.object(controls.sensors, "INSPECT_UNTIL", 0))
        self.enterContext(patch.object(ui, "_record_history"))
        self.enterContext(patch.object(ui, "set_sampling_state"))
        sampler = SimpleNamespace(sample=Mock(), close=Mock(), write=Mock())
        self.enterContext(patch.object(controls.sensors, "Sampler", return_value=sampler))
        ui.adaptiveEnabled = True
        ui.sampling_interactive = False
        samples, motion, phases, delivered = [], [], [], []
        ui.sampleReady.connect(delivered.append)
        now = 500
        self.enterContext(patch.object(controls.time, "monotonic", side_effect=lambda: now))
        ui.motionChanged.connect(lambda: motion.append((ui.motionEnabled, threading.get_ident())))

        def sample():
            reading = dict(BUSY, time=now, runtime_status={"state": "ready"})
            samples.append(reading)
            return reading

        def wait(seconds):
            nonlocal now
            phases.append((seconds, sampler.export_interval))
            now += seconds
            if len(phases) == 6:
                ui.sampling_interactive = True
            if len(phases) == 7:
                ui.stop.set()

        sampler.sample.side_effect = sample
        self.enterContext(patch.object(ui.stop, "wait", side_effect=wait))
        ui.start()
        ui.thread.join(timeout=3)
        self.assertFalse(ui.thread.is_alive())
        ui.stop.clear()  # Allow queued mode changes to drain before closing the fixture.
        self.app.processEvents()
        self.assertEqual(phases, [(1, 2.9)] * 4 + [(2, 6)] * 2 + [(1, 2.9)])
        self.assertEqual(ui.set_sampling_state.call_args_list,
                         [call("normal", 1), call("busy", 2), call("normal", 1)])
        self.assertEqual(ui._record_history.call_args_list, [call(s) for s in samples])
        self.assertEqual(len(delivered), len(samples))
        for original, received in zip(samples, delivered):
            self.assertIs(received, original)
            self.assertIn("runtime_status", original)
            self.assertNotIn("external_sensors", original)
        self.assertEqual(motion, [(False, threading.get_ident()), (True, threading.get_ident())])
        self.assertEqual(len(ui._history), len(samples))
        self.assertEqual(ui._data["runtime_status"]["state"], "ready")
        self.assertNotIn("runtime_status", ui._history[-1])
        self.assertEqual(ui._saved["refresh"], 1)
        self.assertFalse(ui.dirty)
        sampler.close.assert_called_once_with()
