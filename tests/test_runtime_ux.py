"""Focused regression tests for preview.15 runtime UX and recovery changes."""

import copy
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import native_controller as controls
import profile_paths as profiles
import sensors
from diagnostic_actions import cards, safe_report
from energy_sensor import SOURCE
from history_store import HistoryStore
from sensor_diagnostics import source_rows
from stats_config import DEFAULT, validate

PROFILE_ID = "65d78913-4660-4b0d-8799-e4758dfbddb5"
OTHER_ID = "d94acf3b-0f42-4b0e-8b45-7b1db139887c"


class TopBarRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        value = copy.deepcopy(DEFAULT)
        value["top_bar"]["items"] = [dict(id="b_power", metric="cpu_power", prefs={})]
        with patch.object(controls, "load", return_value=validate(value)):
            self.ui = controls.Controller()
        self.addCleanup(self.ui.close)

    def select(self, *, age=2, current=None, state="retrying", frame_age=0):
        now = time.time()
        previous = dict(time=now - age, cpu_power=42.5, cpu_power_source=SOURCE,
                        metric_timestamps={"cpu_power": now - age})
        self.ui._history = [previous]
        self.ui._data = dict(time=now - frame_age, cpu_power=current,
                             cpu_power_source=SOURCE, cpu_power_state=state,
                             cpu_power_error="PDH_NO_DATA" if state == "retrying" else "")
        return self.ui.topBarRows()[0]

    def test_short_retry_displays_bounded_last_value_with_explicit_reason(self):
        row = self.select()
        self.assertEqual(row["value"], "42.5 W")
        self.assertEqual(row["numeric_value"], 42.5)
        self.assertTrue(row["available"])
        self.assertFalse(row["current_available"])
        self.assertTrue(row["display_stale"])
        self.assertIn("上次读数", row["reason"])
        self.assertIn("秒前", row["reason"])
        self.assertEqual(row["source"], SOURCE)

    def test_old_value_expires_and_never_survives_a_stale_frame(self):
        expired = self.select(age=16)
        self.assertEqual(expired["value"], "—")
        self.assertFalse(expired["available"])
        self.assertFalse(expired["display_stale"])
        stale_frame = self.select(age=2, frame_age=40)
        self.assertEqual(stale_frame["value"], "—")
        self.assertFalse(stale_frame["display_stale"])

    def test_fresh_value_replaces_last_value_and_clears_retry_presentation(self):
        row = self.select(current=47.25, state="ready")
        self.assertEqual(row["value"], "47.2 W")
        self.assertTrue(row["current_available"])
        self.assertFalse(row["display_stale"])
        self.assertIsNone(row["last_value_age_seconds"])
        self.assertEqual(row["reason"], "")


class ProfileRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="desktopstats-recovery-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.user = self.root / "user"
        self.install = self.root / "install"
        self.user.mkdir()
        self.install.mkdir()
        self.executable = self.install / "DesktopStats.exe"
        self.pointer = self.install / profiles.POINTER_NAME
        self.stable = self.user / "AppData" / "Local" / "DesktopStats"
        self.stable.mkdir(parents=True)
        self.missing = self.user / "removed-package" / "DesktopStats"
        self.env = dict(USERPROFILE=str(self.user), LOCALAPPDATA=str(self.stable.parent))

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def stable_files(self, profile_id=PROFILE_ID):
        self.write_json(self.stable / profiles.MARKER_NAME, dict(schema=1, profile_id=profile_id))
        self.write_json(self.stable / "preferences.json", dict(version=8))

    def recover(self):
        return profiles.recover_installed_profile(
            environ=self.env, frozen=True, executable=self.executable)

    def pointer_value(self):
        return json.loads(self.pointer.read_text(encoding="utf-8"))

    def test_missing_target_recovers_only_to_identity_matched_stable_profile(self):
        self.stable_files()
        original = dict(schema=1, profile_id=PROFILE_ID, directory=str(self.missing))
        self.write_json(self.pointer, original)
        self.assertTrue(self.recover())
        self.assertEqual(self.pointer_value()["directory"], str(self.stable))
        resolved = profiles.resolve_profile_paths(
            environ=self.env, frozen=True, executable=self.executable)
        self.assertEqual(resolved.directory, self.stable)
        backups = list(self.install.glob(profiles.POINTER_NAME + ".recovery-*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads(backups[0].read_text(encoding="utf-8")), original)
        self.assertFalse(self.recover())

    def test_mismatched_identity_or_existing_target_never_rewrites_pointer(self):
        for mismatch in (True, False):
            with self.subTest(existing_target=not mismatch):
                self.stable_files(OTHER_ID if mismatch else PROFILE_ID)
                target = self.missing
                if not mismatch:
                    target.mkdir(parents=True, exist_ok=True)
                original = dict(schema=1, profile_id=PROFILE_ID, directory=str(target))
                self.write_json(self.pointer, original)
                before = self.pointer.read_bytes()
                self.assertFalse(self.recover())
                self.assertEqual(self.pointer.read_bytes(), before)
                self.assertEqual(list(self.install.glob("*.bak")), [])
                if target.exists():
                    target.rmdir()

    def test_corrupt_pointer_and_explicit_override_fail_closed(self):
        self.stable_files()
        self.pointer.write_bytes(b"not-json")
        self.assertFalse(self.recover())
        self.assertEqual(self.pointer.read_bytes(), b"not-json")
        self.assertFalse(profiles.recover_installed_profile(
            environ=dict(self.env, DESKTOP_STATS_DATA=str(self.root / "isolated")),
            frozen=True, executable=self.executable))


class RetentionAndDiagnosticsTests(unittest.TestCase):
    def test_retention_is_configurable_and_maintenance_removes_only_old_history(self):
        temporary = tempfile.TemporaryDirectory(prefix="desktopstats-retention-test-")
        self.addCleanup(temporary.cleanup)
        now = [1_000.0]
        wall = [1_700_000_000.0]
        database = Path(temporary.name) / "history.sqlite3"
        store = HistoryStore(database, clock=lambda: now[0], wall_clock=lambda: wall[0],
                             retention_days=7)
        self.addCleanup(store.close)
        self.assertEqual(store.status["retention_days"], 7)
        self.assertTrue(store.record(dict(time=wall[0], cpu_usage=50)))
        store.set_retention_days(1)
        now[0] += 2 * 86400
        wall[0] += 2 * 86400
        self.assertTrue(store.record(dict(time=wall[0], cpu_usage=60)))
        connection = sqlite3.connect(database)
        try:
            old = connection.execute(
                "SELECT COUNT(*) FROM sensor_history WHERE resolution=60 AND second<?",
                (int(wall[0] - 86400),)).fetchone()[0]
            current = connection.execute(
                "SELECT COUNT(*) FROM sensor_history WHERE resolution=60").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(old, 0)
        self.assertGreater(current, 0)
        self.assertEqual(store.status["retention_days"], 1)
        for invalid in (0, 31, True, 1.5, "7"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                store.set_retention_days(invalid)

    def test_runtime_card_exposes_resources_failures_and_resume_recoveries(self):
        data = dict(runtime_status=dict(
            state="ready", process_cpu_percent=1.25, process_rss_mb=96.0,
            sample_ms=12.5, max_sample_ms=22.0, sample_count=100,
            sample_failures=2, resume_recoveries=1))
        row = source_rows(data)[0]
        self.assertEqual(row["id"], "runtime")
        self.assertIn("CPU 1.2%", row["detail"])
        self.assertIn("96 MB", row["detail"])
        self.assertIn("2 次失败", row["detail"])
        self.assertIn("1 次间隔恢复", row["detail"])
        card = cards(data)[0]
        self.assertTrue(card["healthy"])
        self.assertEqual(card["badge"], "正常")
        report = safe_report(dict(data, runtime_status=dict(
            data["runtime_status"], private_note="alice 10.0.0.8")), "test")
        self.assertEqual(report["runtime"]["sample_failures"], 2)
        self.assertEqual(report["runtime"]["resume_recoveries"], 1)
        self.assertNotIn("private_note", json.dumps(report))
        self.assertNotIn("alice 10.0.0.8", json.dumps(report))

    def test_sampler_long_loop_gap_resets_only_cpu_power_and_counts_recovery(self):
        class Stop:
            def __init__(self):
                self.stopped = False

            def is_set(self):
                return self.stopped

            def wait(self, _):
                self.stopped = True

        sampler = sensors.Sampler.__new__(sensors.Sampler)
        sampler._last_loop_at = 0.0
        sampler._resume_recoveries = 0
        sampler._last_resume_at = None
        sampler._sample_failures = 0
        sampler.cpu_power = Mock()
        sampler.cpu_power.reset.return_value = True
        sampler.sample = Mock(return_value={})
        sampler.write = Mock()
        sampler.close = Mock()
        with patch.object(sensors, "load", return_value=dict(refresh=1)), \
                patch.object(sensors.time, "monotonic", return_value=100.0):
            sampler.run(Stop())
        sampler.cpu_power.reset.assert_called_once_with()
        self.assertEqual(sampler._resume_recoveries, 1)
        self.assertIsInstance(sampler._last_resume_at, float)
        sampler.write.assert_called_once_with({})
        sampler.close.assert_called_once_with()

    def test_sampler_wall_clock_suspend_gap_recovers_when_monotonic_excludes_sleep(self):
        class Stop:
            def __init__(self):
                self.stopped = False

            def is_set(self):
                return self.stopped

            def wait(self, _):
                self.stopped = True

        sampler = sensors.Sampler.__new__(sensors.Sampler)
        sampler._last_loop_at = 100.0
        sampler._last_loop_wall_at = 1000.0
        sampler._resume_recoveries = 0
        sampler._last_resume_at = None
        sampler._sample_failures = 0
        sampler.cpu_power = Mock()
        sampler.cpu_power.reset.return_value = True
        sampler.sample = Mock(return_value={})
        sampler.write = Mock()
        sampler.close = Mock()
        with patch.object(sensors, "load", return_value=dict(refresh=1)), \
                patch.object(sensors.time, "monotonic", return_value=100.0), \
                patch.object(sensors.time, "time", return_value=1100.0):
            sampler.run(Stop())
        sampler.cpu_power.reset.assert_called_once_with()
        self.assertEqual(sampler._resume_recoveries, 1)
        self.assertEqual(sampler._last_resume_at, 1100.0)
        self.assertEqual(sampler._last_loop_wall_at, 1100.0)
        sampler.write.assert_called_once_with({})
        sampler.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
