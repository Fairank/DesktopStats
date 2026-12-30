"""Synthetic pressure transitions. No hardware, process enumeration, disk writes or load."""
import copy
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

import native_controller as controls
from stats_config import DEFAULT


class LowMemorySamplingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise RuntimeError("Run via tools/test_isolated.py")

    def setUp(self):
        config = copy.deepcopy(DEFAULT)
        config["refresh"] = .01
        with patch.object(controls, "load", return_value=config):
            self.ui = controls.Controller()
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("No child processes")))
        self.record = self.enterContext(patch.object(self.ui, "_record_history"))
        self.factory = self.enterContext(patch.object(controls.sensors, "Sampler"))
        self.memory = self.enterContext(patch.object(
            controls.sensors.psutil, "virtual_memory", return_value=SimpleNamespace(
                total=32 * 2**30, used=31 * 2**30, available=2**30, percent=96.9)))
        self.now = 100.
        self.enterContext(patch.object(controls.time, "monotonic", side_effect=lambda: self.now))
        self.ticks = queue.Queue()
        self.steps = queue.Queue()
        self.enterContext(patch.object(self.ui.stop, "wait", side_effect=self.wait_for_step))
        self.addCleanup(self.finish)

    def wait_for_step(self, seconds):
        self.ticks.put(seconds)
        self.steps.get(timeout=4)
        self.now += seconds

    def tick(self):
        interval = self.ticks.get(timeout=3)
        self.app.processEvents()
        return interval

    def finish(self):
        self.ui.stop.set()
        self.steps.put(None)
        self.ui.close()
        self.ui.deleteLater()
        self.app.processEvents()

    def test_start_in_pressure_avoids_all_providers_then_resumes(self):
        sampler = self.factory.return_value
        sampler.sample.return_value = dict(cpu_usage=20)
        self.ui.set_memory_pressure(True)
        self.ui.start()
        self.assertGreater(self.tick(), 4)
        self.factory.assert_not_called()
        self.assertEqual(self.ui._data["runtime_status"]["state"], "low_memory")
        self.assertEqual(self.ui._data["ram_available_gb"], 1)
        self.assertEqual(self.ui._data["ram_percent"], 96.9)
        self.assertNotIn("cpu_usage", self.ui._data)
        self.record.assert_not_called()
        self.ui.set_memory_pressure(False)
        self.steps.put(None)
        self.assertLessEqual(self.tick(), .02)
        self.assertEqual(self.ui._data["cpu_usage"], 20)
        self.assertNotIn("ram_percent", self.ui._data)
        self.record.assert_called_once_with({"cpu_usage": 20})
        sampler.write.assert_called_once_with({"cpu_usage": 20})

    def test_pressure_retires_channels_off_ui_thread_and_preserves_draft(self):
        self.ui.change("refresh", 2)
        before = copy.deepcopy((self.ui._saved, self.ui._draft, self.ui._undo_drafts))
        old, new = Mock(), Mock()
        closed = []
        old.close.side_effect = lambda: closed.append(threading.get_ident())
        old.sample.return_value = dict(gpu_usage=80)
        new.sample.return_value = dict(gpu_usage=45)
        self.factory.side_effect = [old, new]
        self.ui.start()
        self.tick()
        self.ui.set_memory_pressure(True)
        self.ui.set_memory_pressure(True)
        self.assertFalse(self.ui.motionEnabled)
        self.steps.put(None)
        self.tick()
        self.assertEqual(closed, [self.ui.thread.ident])
        self.assertNotIn("gpu_usage", self.ui._data)
        self.ui.receive({"gpu_usage": 99})  # Late full sample from the old mode.
        self.assertNotIn("gpu_usage", self.ui._data)
        self.assertFalse(self.ui._history)
        self.steps.put(None)
        self.tick()
        self.assertEqual(self.factory.call_count, 1)
        self.record.assert_called_once_with({"gpu_usage": 80})
        old.write.assert_called_once_with({"gpu_usage": 80})
        self.ui.set_memory_pressure(False)
        self.assertTrue(self.ui.motionEnabled)
        self.steps.put(None)
        self.tick()
        self.ui.receive(controls.sensors.memory_only_sample())  # Late reduced sample.
        self.assertEqual(self.ui._data["gpu_usage"], 45)
        self.assertEqual(self.record.call_count, 2)
        new.write.assert_called_once_with({"gpu_usage": 45})
        self.assertEqual((self.ui._saved, self.ui._draft, self.ui._undo_drafts), before)

    def test_pending_cleanup_never_overlaps_a_replacement_sampler(self):
        old, new = Mock(), Mock()
        old.sample.return_value = dict(gpu_usage=80)
        old.close.side_effect = [False, False, True]
        new.sample.return_value = dict(gpu_usage=20)
        self.factory.side_effect = [old, new]
        self.ui.start()
        self.tick()
        self.ui.set_memory_pressure(True)
        self.steps.put(None)
        self.tick()
        self.ui.set_memory_pressure(False)
        self.steps.put(None)
        self.assertGreater(self.tick(), 4)
        self.assertEqual(self.factory.call_count, 1)
        self.record.assert_called_once_with({"gpu_usage": 80})
        self.steps.put(None)
        self.tick()
        self.assertEqual(old.close.call_count, 3)
        self.assertEqual(self.ui._data["gpu_usage"], 20)

    def test_pauses_demand_without_restarting_workers_or_forgetting_targets(self):
        self.ui._process_sampling_enabled = True
        self.ui.insights._power = {"text": "30 W"}
        monitor = Mock()
        with patch.object(controls.process_usage, "ProcessUsageMonitor", return_value=monitor):
            token = self.ui.beginProcessUsage("cpu_usage", "")
            self.assertIn(token, monitor.set_targets.call_args.args[0])
            self.ui.set_memory_pressure(True)
            monitor.set_targets.assert_called_with({})
            self.assertEqual(self.ui.processUsage(token)["reason_code"], "low_memory")
            self.assertEqual(self.ui.insights.content["power"], {})
            with patch.object(self.ui.insights, "update") as update:
                self.ui.setCodexPanelActive(True)
                update.assert_not_called()
            self.ui.set_motion_enabled(False)
            self.ui.set_memory_pressure(False)
            self.assertFalse(self.ui.motionEnabled)
            self.assertIn(token, monitor.set_targets.call_args.args[0])

    def test_no_fabricated_values_on_memory_api_failure(self):
        self.memory.side_effect = OSError("unavailable")
        sample = controls.sensors.memory_only_sample()
        self.assertEqual(sample["runtime_status"]["state"], "low_memory")
        self.assertNotIn("ram_percent", sample)
