"""Test actual Windows lifetime events under unique profiles and a simulated clock."""

import io
import json
import sys
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

import recovery as guard
from memory_pressure import MemorySample

GOOD = MemorySample(5000, 6000)
LOW = MemorySample(900, 6000)


def options(**changes):
    return SimpleNamespace(**(dict(background=False, supervised=False, quit=False,
                                   status=False, diagnose=None) | changes))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.profile = SimpleNamespace(ipc_key=uuid.uuid4().hex)
        self.name = guard._key(self.profile)
        self.stop = SimpleNamespace(name=self.name)
        self.now = 0
        self.enterContext(patch.object(guard.time, "monotonic", side_effect=lambda: self.now))
        self.enterContext(patch.object(guard, "_cancelled", side_effect=self.tick))
        self.spawn = self.enterContext(patch.object(guard, "_launch", return_value=0))
        self.probe = self.enterContext(patch.object(guard, "read_memory", return_value=GOOD))
        self.enterContext(patch.object(guard, "log"))

    def tick(self, _stop, ms=0):
        self.now += ms / 1000
        if self.now > 1200:
            raise AssertionError("recovery loop did not terminate")
        return False

    def test_normal_quit_never_reopens(self):
        self.assertEqual(guard.supervise(self.stop, []), 0)
        self.spawn.assert_called_once_with([])
        self.assertEqual(self.now, 0)

    def test_memory_dip_or_unknown_resets_full_gate_before_initial_launch(self):
        self.probe.side_effect = iter([LOW, GOOD, GOOD, None, LOW] + [GOOD] * 12)
        self.assertEqual(guard.supervise(self.stop, ["--overview"]), 0)
        self.assertEqual(self.now, 42)
        self.spawn.assert_called_once_with(["--overview"])

    def test_hibernation_and_crash_restore_in_background(self):
        self.spawn.side_effect = [guard.MEMORY_EXIT, 0xC0000005, 0]
        self.assertEqual(guard.supervise(self.stop, ["--codex"]), 0)
        self.assertEqual(self.spawn.call_args_list, [
            call(["--codex"]), call(["--background"]), call(["--background"])
        ])
        self.assertEqual(self.now, 60)

    def test_repeated_exits_and_launch_errors_are_bounded(self):
        self.spawn.side_effect = [1, OSError("low resources"), MemoryError(), 1]
        self.assertEqual(guard.supervise(self.stop, []), 1)
        self.assertEqual(self.spawn.call_count, 4)
        self.assertEqual(self.now, 210)

    def test_retry_budget_expires_after_stable_run(self):
        times = []

        def launch(_):
            times.append(self.now)
            if len(times) == 4:
                self.now += 610
            return 1 if len(times) < 5 else 0

        self.spawn.side_effect = launch
        self.assertEqual(guard.supervise(self.stop, []), 0)
        self.assertEqual(times, [0, 30, 90, 210, 850])

    def test_stop_while_waiting_cancels_launch(self):
        self.probe.return_value = LOW
        with patch.object(guard, "_cancelled", side_effect=[False, False, True]):
            self.assertEqual(guard.supervise(self.stop, []), 0)
        self.spawn.assert_not_called()

    def test_worker_checks_again_before_importing_qt(self):
        self.probe.return_value = LOW
        self.assertEqual(guard.dispatch(self.profile, options(supervised=True)), 0)
        with guard.Event(self.name, create=True):
            self.assertEqual(guard.dispatch(self.profile, options(supervised=True)), guard.MEMORY_EXIT)
            self.probe.return_value = GOOD
            self.assertIsNone(guard.dispatch(self.profile, options(supervised=True)))
        self.spawn.assert_not_called()

    def test_only_first_launcher_can_supervise(self):
        with guard.Event(self.name, create=True) as owner:
            self.assertTrue(owner.owner)
            self.assertEqual(guard.dispatch(self.profile, options(background=True)), 0)
            self.assertIsNone(guard.dispatch(self.profile, options()))
            self.assertFalse(owner.wait())
            self.spawn.assert_not_called()

    def test_waiting_status_and_quit_use_only_this_profiles_events(self):
        other = SimpleNamespace(ipc_key=uuid.uuid4().hex)
        with (guard.Event(self.name, create=True) as stop,
              guard.Event(self.name + "-waiting", create=True),
              guard.Event(guard._key(other), create=True) as unrelated):
            for key in ("status", "quit"):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(guard.dispatch(self.profile, options(**{key: True})), 0)
                result = json.loads(output.getvalue())
                self.assertEqual(result["recovery_waiting"], key == "status")
                self.assertEqual(stop.wait(), key == "quit")
            self.assertFalse(unrelated.wait())
        with guard.Event(self.name) as closed:
            self.assertFalse(closed.handle)

    def test_install_refuses_to_replace_a_still_running_supervisor(self):
        with guard.Event(self.name, create=True) as stop, patch.object(guard.time, "sleep"):
            with self.assertRaises(RuntimeError):
                guard.stop_recovery(self.profile, wait=True)
            self.assertTrue(stop.wait())
        guard.stop_recovery(self.profile, wait=True)


@unittest.skipUnless(sys.platform == "win32", "Windows process integration")
class ChildProcessTests(unittest.TestCase):
    def test_real_nonzero_exit_restarts_once_and_clean_exit_ends_supervision(self):
        profile = SimpleNamespace(ipc_key=uuid.uuid4().hex)
        with tempfile.TemporaryDirectory() as folder:
            child = Path(folder) / "app.py"
            child.write_text(
                "import sys, pathlib\n"
                "p = pathlib.Path(__file__).with_name('attempts')\n"
                "with p.open('a') as f: f.write(' '.join(sys.argv[1:])+'\\n')\n"
                "sys.exit(0 if '--background' in sys.argv else 7)\n"
            )
            with (guard.Event(guard._key(profile), create=True) as stop,
                  patch.object(guard, "__file__", str(Path(folder) / "recovery.py")),
                  patch.object(guard, "_wait_for_memory", return_value=True) as wait,
                  patch.object(guard, "read_memory", return_value=GOOD),
                  patch.object(guard, "log")):
                self.assertEqual(guard.supervise(stop, ["--overview"]), 0)
                wait.assert_called_once_with(stop, 30)
            self.assertEqual((child.parent / "attempts").read_text().splitlines(),
                             ["--supervised --overview", "--supervised --background"])
