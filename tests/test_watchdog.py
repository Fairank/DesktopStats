"""Hang policy with a private memory channel, fake clocks and no live desktop or sensors."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import recovery
import watchdog as wd
from memory_pressure import MemorySample


def channel_name():
    return "Local\\DesktopStatsTest-" + os.urandom(16).hex()


def fake_runtime():
    return SimpleNamespace(
        shutting_down=False, hibernating=False, _settings_loading=False, drag_origins={},
        controller=SimpleNamespace(dirty=False), memory_guard=SimpleNamespace(active=False),
        settings=None, app=Mock(**{name + ".return_value": None for name in
                                  ("activeModalWidget", "activePopupWidget", "mouseButtons",
                                   "modalWindow", "focusWindow")}),
    )


class EligibilityTests(unittest.TestCase):
    def test_incomplete_draft_information_visible_editors_and_pending_drag_are_protected(self):
        r = fake_runtime()
        self.assertTrue(wd._safe(r))
        for owner, key, value in (
            (r, "shutting_down", True), (r, "hibernating", True), (r, "_settings_loading", True),
            (r, "drag_origins", {"cpu": 1}), (r.controller, "dirty", True),
            (r.controller, "dirty", None), (r.memory_guard, "active", True),
        ):
            with patch.object(owner, key, value):
                self.assertFalse(wd._safe(r))
        r.settings = Mock()
        r._settings_window = Mock(return_value=r.settings)
        r.settings.isVisible.return_value = False
        for pending in (None, True, False):
            r.settings.property.return_value = pending
            self.assertEqual(wd._safe(r), pending is False)
        r.settings.isVisible.return_value = True
        self.assertFalse(wd._safe(r))
        r.settings.isVisible.return_value = False
        r._settings_window.return_value = Mock()
        self.assertFalse(wd._safe(r))

    def test_modal_work_mouse_input_foreground_or_debugger_blocks_replacement(self):
        r = fake_runtime()
        for field in ("activeModalWidget", "activePopupWidget", "mouseButtons",
                      "modalWindow", "focusWindow"):
            with patch.object(r.app, field, return_value=True):
                self.assertFalse(wd._safe(r))
        with patch.object(wd.sys, "gettrace", return_value=object()):
            self.assertFalse(wd._safe(r))

    def test_lock_screen_memory_shortage_and_uncertain_debug_state_are_not_eligible(self):
        proc = SimpleNamespace(_handle=1)
        with (patch.object(wd, "_interactive", return_value=True) as active,
              patch.object(wd, "_kernel") as kernel, patch.object(wd, "read_memory") as probe):
            for value in (None, MemorySample(490, 5000), MemorySample(5000, 1999)):
                probe.return_value = value
                self.assertFalse(wd._eligible(proc))
            active.return_value = False
            probe.return_value = MemorySample(5000, 5000)
            self.assertFalse(wd._eligible(proc))
            kernel.assert_not_called()
            active.return_value = True
            kernel.return_value.CheckRemoteDebuggerPresent.return_value = False
            self.assertFalse(wd._eligible(proc))
            kernel.return_value.CheckRemoteDebuggerPresent.return_value = True
            self.assertFalse(wd._eligible(proc))

    def test_worker_without_supervisor_does_not_import_qt_or_create_a_channel(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(wd, "Heartbeat") as channel:
            self.assertIsNone(wd.attach_watchdog(None))
            channel.assert_not_called()


@unittest.skipUnless(sys.platform == "win32", "Windows process integration")
class HangTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.proc = Mock()
        self.proc.poll.return_value = None
        self.cancelled = Mock(return_value=False)
        self.report = Mock()
        self.enterContext(patch.object(wd.time, "monotonic", side_effect=lambda: self.now))
        self.enterContext(patch.object(wd, "log"))
        self.eligible = self.enterContext(patch.object(wd, "_eligible", return_value=True))
        self.ping = self.enterContext(patch.object(wd, "_probe", return_value=True))
        self.owner = self.enterContext(patch.object(wd, "_owned_and_hung", return_value=True))
        self.check = wd.HangCheck()
        name = channel_name()
        self.ui = wd.Heartbeat(name)
        self.monitor = wd.Heartbeat(name)
        self.addCleanup(self.monitor.close)
        self.addCleanup(self.ui.close)

    def tick(self, now):
        self.now = now
        return self.check.check(self.proc, self.monitor, self.cancelled, self.report)

    def advance(self, until):
        for i in range(self.now + 5, until + 1, 5):
            self.assertFalse(self.tick(i))

    def test_requires_stale_heartbeat_and_repeated_os_confirmation(self):
        self.ui.publish(123, True)
        self.advance(55)
        self.report.assert_not_called()
        self.advance(85)
        self.report.assert_called_once()
        self.assertEqual(self.report.call_args.args[0], "hang")
        self.proc.terminate.assert_not_called()
        self.assertTrue(self.tick(90))
        self.proc.terminate.assert_called_once()

    def test_missing_beats_or_editing_only_log_once_no_forced_exit(self):
        self.advance(110)
        self.report.assert_called_once()
        self.ui.publish(123, False)
        self.advance(230)
        self.assertEqual(self.report.call_count, 2)
        self.ui.publish(0, True)
        self.advance(360)
        self.proc.terminate.assert_not_called()
        self.ping.assert_not_called()

    def test_sleep_and_resource_pressure_restart_grace_period(self):
        self.ui.publish(123, True)
        self.advance(85)
        self.assertFalse(self.tick(600))
        self.advance(650)
        self.eligible.return_value = False
        self.advance(710)
        self.eligible.return_value = True
        self.advance(770)
        self.proc.terminate.assert_not_called()
        self.assertTrue(self.tick(775))

    def test_new_beat_or_successful_message_probe_prevents_replacement(self):
        self.ui.publish(123, True)
        self.advance(85)
        self.ui.publish(123, True)
        self.assertFalse(self.tick(90))
        self.ping.return_value = False
        self.advance(200)
        self.ping.return_value = True
        self.advance(225)
        self.proc.terminate.assert_not_called()

    def test_quit_install_or_ownership_loss_during_final_probe_aborts(self):
        self.ui.publish(123, True)
        self.advance(85)
        self.cancelled.side_effect = [False, True]
        self.assertFalse(self.tick(90))
        self.cancelled.side_effect = None
        self.owner.return_value = False
        self.assertFalse(self.tick(95))
        self.owner.return_value = True
        self.proc.poll.return_value = 0
        self.assertFalse(self.tick(100))
        self.proc.terminate.assert_not_called()

    def test_edit_while_probe_in_flight_cannot_discard_input(self):
        self.ui.publish(123, True)
        self.advance(85)
        self.ping.side_effect = lambda *_: self.ui.publish(123, False) or True
        self.assertFalse(self.tick(90))
        self.proc.terminate.assert_not_called()

    def test_healthy_heartbeat_does_not_query_desktop_or_memory(self):
        for t in range(5, 500, 5):
            self.ui.publish(123, True)
            self.assertFalse(self.tick(t))
        self.eligible.assert_not_called()
        self.report.assert_not_called()
        self.proc.terminate.assert_not_called()

    def test_normal_qt_tick_reports_only_after_ui_ready_and_holds_on_input(self):
        from PySide6.QtCore import QObject, Signal

        class Runtime(QObject):
            timeout = Signal()
            focusWindowChanged = Signal(object)
            draftChanged = Signal()
            moveStarted = Signal(str)
            menuRequested = Signal(str)
            aboutToQuit = Signal()

        r = Runtime()
        r.__dict__.update(vars(fake_runtime()))
        r.controller = r.memory_timer = r
        r.dirty = False
        r.app.focusWindowChanged = r.focusWindowChanged
        r.app.aboutToQuit = r.aboutToQuit
        r.supervised = True
        r.session_notifications = SimpleNamespace(_handle=123)
        name = channel_name()
        page = wd.Heartbeat(name)
        self.addCleanup(page.close)
        with patch.dict(os.environ, {wd._ENV: name}):
            watch = wd.attach_watchdog(r)
            self.addCleanup(watch.close)
            self.assertNotIn(wd._ENV, os.environ)
        self.assertEqual(page.read(), (0, 0, False))
        for signal, args in ((r.draftChanged, ()), (r.focusWindowChanged, (None,)),
                             (r.moveStarted, ("cpu",)), (r.menuRequested, ("cpu",))):
            r.timeout.emit()
            self.assertEqual(page.read()[1:], (123, True))
            signal.emit(*args)
            self.assertEqual(page.read()[1:], (123, False))
        r.timeout.emit()
        r.aboutToQuit.emit()
        self.assertIsNone(watch.channel)
        self.assertFalse(page.read()[2])


class SupervisionTests(unittest.TestCase):
    def test_watcher_error_never_relaunches_over_existing_child(self):
        process = Mock()
        process.wait.side_effect = [subprocess.TimeoutExpired("private", 5), 0]
        with (patch.object(wd, "Heartbeat") as channel,
              patch.object(wd.subprocess, "Popen", return_value=process) as launch,
              patch.object(wd, "log")):
            channel.return_value.read.side_effect = OSError("reading failed")
            self.assertEqual(wd.wait_for_worker(["private"], lambda: False, Mock(), False), 0)
            process.wait.assert_called_with()
            launch.assert_called_once()
            process.terminate.assert_not_called()

    def test_hang_consumes_same_retry_budget_and_crash_reports_exact_code(self):
        exit_codes = [wd.HANG_EXIT, 77, 78, 79]
        with (patch.object(recovery, "_cancelled", return_value=False),
              patch.object(recovery, "_launch", side_effect=exit_codes) as launch,
              patch.object(recovery, "read_memory", return_value=MemorySample(4096, 4096)),
              patch.object(recovery, "_wait_for_memory", return_value=True) as wait,
              patch.object(recovery, "log"), patch("incidents.record_event") as report):
            profile = Path("synthetic")
            self.assertEqual(recovery.supervise(None, [], directory=profile), 1)
            self.assertEqual(launch.call_count, 4)
            self.assertFalse(launch.call_args_list[0].kwargs["restarting"])
            self.assertTrue(launch.call_args_list[-1].kwargs["restarting"])
            self.assertEqual(wait.call_args_list, [call(None, n) for n in (30, 60, 120)])
            self.assertEqual(report.call_args_list, [
                call(profile, "crash", code=n) for n in (77, 78, 79)
            ] + [call(profile, "retry_limit", code=79)])

    @unittest.skipUnless(sys.platform == "win32", "Windows process integration")
    def test_real_isolated_worker_publishes_without_disk_or_qt(self):
        cmd = [
            sys.executable, "-B", "-c",
            "import os,sys,time,watchdog as w\n"
            "assert 'PySide6' not in sys.modules and 'psutil' not in sys.modules\n"
            "h=w.Heartbeat(os.environ.pop(w._ENV))\n"
            "h.publish(0,False)\n"
            "time.sleep(0.7)\n"
            "h.close()\n",
        ]
        report = Mock()
        with patch.object(wd, "POLL_SECONDS", .1):
            self.assertEqual(wd.wait_for_worker(cmd, lambda: False, report, True), 0)
        report.assert_called_once_with("restarted")
