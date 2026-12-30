"""Exercise the runtime timer with an injected clock, without a desktop or real sensors."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import native_runtime as runtime
from memory_pressure import MemoryGuard, MemorySample
from recovery import MEMORY_EXIT

CRITICAL = MemorySample(490, 8100)
LOW = MemorySample(3900, 1800)
GOOD = MemorySample(3000, 3900)


class RuntimeMemoryTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(runtime.time, "monotonic"))
        self.probe = self.enterContext(patch.object(runtime, "read_memory"))
        self.stopped = self.enterContext(patch.object(runtime, "supervisor_stopped", return_value=False))
        self.enterContext(patch.object(runtime.logging, "warning"))
        self.ui = SimpleNamespace(
            app=Mock(), memory_guard=MemoryGuard(), shutting_down=False, hibernating=False,
            drag_origins={}, _settings_loading=False, tray=Mock(), settings=None,
            controller=SimpleNamespace(_saved={"language": "zh-CN"}, dirty=False, set_memory_pressure=Mock()),
        )

    def tick(self, now, sample):
        self.clock.return_value = now
        self.probe.return_value = sample
        runtime.Runtime.check_memory(self.ui)

    def test_single_spike_immediately_throttles_then_restores_only_after_stability(self):
        self.tick(0, CRITICAL)
        self.tick(1, LOW)
        self.tick(2, GOOD)
        self.tick(31, None)
        self.tick(32, GOOD)
        for second in range(33, 62):
            self.tick(second, GOOD)
        self.ui.controller.set_memory_pressure.assert_called_once_with(True)
        self.tick(62, GOOD)
        self.assertEqual(self.ui.controller.set_memory_pressure.call_args_list, [call(True), call(False)])
        self.ui.app.exit.assert_not_called()

    def test_critical_needs_consecutive_samples_and_a_live_guard(self):
        for second, sample in enumerate([LOW, CRITICAL, CRITICAL, None, CRITICAL, CRITICAL, CRITICAL]):
            self.tick(second, sample)
        self.ui.app.exit.assert_not_called()
        self.stopped.return_value = True
        self.tick(7, CRITICAL)
        self.ui.app.exit.assert_not_called()
        self.stopped.return_value = False
        self.tick(8, CRITICAL)
        self.assertTrue(self.ui.hibernating)
        self.tick(9, CRITICAL)
        self.ui.app.exit.assert_called_once_with(MEMORY_EXIT)

    def test_critical_never_discards_drafts_uncommitted_fields_or_drag(self):
        self.ui.controller.dirty = True
        self.tick(0, CRITICAL)
        for second in range(1, 5):
            self.tick(second, CRITICAL)
        self.ui.controller.dirty = False
        self.ui.settings = Mock()
        self.ui.settings.property.return_value = True
        self.tick(5, CRITICAL)
        self.ui.settings.property.assert_called_with("pendingEdits")
        self.ui.settings.property.return_value = False
        self.ui.drag_origins = {"cpu": (1, 2)}
        self.tick(6, CRITICAL)
        self.ui.drag_origins.clear()
        self.ui._settings_loading = True
        self.tick(7, CRITICAL)
        self.ui.app.exit.assert_not_called()
        self.ui._settings_loading = False
        self.tick(8, CRITICAL)
        self.ui.app.exit.assert_called_once_with(MEMORY_EXIT)

    def test_does_not_initialize_preferences_from_partial_sample(self):
        self.ui.controller._data = {"runtime_status": {"state": "low_memory"}}
        with patch.object(runtime, "CONFIG") as config, patch.object(runtime, "load") as load:
            config.exists.return_value = False
            runtime.Runtime.first_reading(self.ui)
            load.assert_not_called()

    def test_no_restart_during_shutdown(self):
        self.tick(0, CRITICAL)
        self.ui.shutting_down = True
        self.tick(4, CRITICAL)
        self.ui.app.exit.assert_not_called()
