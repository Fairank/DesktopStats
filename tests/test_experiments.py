"""Private fixture profiles, simulated providers and synthetic peers only."""
import copy
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from adaptive_sampling import SamplingPolicy
from experiment_sources import (MAX_OUTPUT, SshReader, gpu_rows, read_source, remote_rows, save_snapshot, snapshot,
                                ssh_command, ssh_fields)
from experiments import ExperimentMonitor, Reader, preferences
from tests import test_workspace_ui as fixture
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

CARD = b"Test GPU, 75, 55, 88.5, 3072, 16384\n"
RUNNING = dict(id="444-123456", name="PyTorch", kind="train", state="running", started=500)


class Sources(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.monitor = ExperimentMonitor(self.root / "profile")
        self.source = self.monitor.sources()[0]

    def test_fresh_profile_no_peers_or_sharing(self):
        self.assertEqual(len(self.monitor.sources()), 1)
        self.assertFalse(self.monitor.options["sharePath"])
        self.assertTrue(self.monitor.add("ssh", "lab-01 /runs/metrics.json"))
        self.assertTrue(self.monitor.add("log", str(self.root / "训练.jsonl")))
        self.assertFalse(self.monitor.add("log", str(self.root / "训练.jsonl")))
        another = ExperimentMonitor(self.root / "profile")
        self.assertEqual(self.monitor.options, another.options)
        self.assertNotIn("lab-01", json.dumps(another.summary()))
        self.assertNotIn("metrics", json.dumps(another.summary()))
        self.assertTrue(another.remove(another.sources()[1]["id"]))
        self.assertEqual(len(ExperimentMonitor(self.root / "other").sources()), 1)

    def test_interval_validation_persistence_and_defaults(self):
        m = self.monitor
        self.assertEqual(m.summary()["interval"], 0)
        self.assertTrue(m.add("ssh", "worker"))
        self.assertEqual([r["interval"] for r in m.summary()["hosts"]], [6, 30])
        for seconds in (1, 2, 5, 10, 30, 60, 0):
            self.assertTrue(m.set_interval(seconds))
            loaded = ExperimentMonitor(m.path.parent)
            self.assertEqual(loaded.view(False, False)["interval"], seconds)
            self.assertEqual(loaded.summary()["hosts"][1]["interval"], seconds or 30)
        for invalid in (-1, 3, 500, True, "1", 1.0, None, [], {}):
            self.assertFalse(m.set_interval(invalid))
            self.assertEqual(preferences({"interval":invalid})["interval"], 0)
        with patch("experiments.write_json", side_effect=OSError):
            self.assertFalse(m.set_interval(1))
            self.assertEqual(m.summary()["interval"], 0)

    def test_names_are_local_persisted_and_never_change_connection_or_job_keys(self):
        m = self.monitor
        self.assertTrue(m.add("ssh", "worker /runs/status.json"))
        peer = m.sources()[1]
        m.accept(peer, dict(status="ready", jobs=[RUNNING]), 1000)
        self.assertTrue(m.rename("local", "  工作站  "))
        self.assertTrue(m.rename(peer["id"], "训练服务器"))
        self.assertTrue(m.set_interval(1))
        changed = m.sources()[1]
        for k in ("id", "value", "name", "type", "config"):
            self.assertEqual(changed[k], peer[k])
        self.assertEqual(m.accept(changed, dict(status="ready", jobs=[dict(RUNNING, state="completed")]), 1005),
                         [("训练服务器", "PyTorch", "completed")])
        self.assertNotIn("训练服务器", str(m.summary()))
        loaded = ExperimentMonitor(m.path.parent)
        local, ssh = loaded.view(True, False)["hosts"]
        self.assertEqual((local["name"], ssh["name"]), ("工作站", "训练服务器"))
        self.assertEqual((local["defaultName"], ssh["defaultName"]), ("This PC", "worker"))
        for value in (None, "a\nb", "x"*33, "alias\u202e", True):
            self.assertFalse(loaded.rename(peer["id"], value))
        self.assertFalse(loaded.rename("missing", "fake"))
        with patch("experiments.write_json", side_effect=OSError):
            self.assertFalse(loaded.rename("local", "New"))
        self.assertEqual(loaded.view(True, False)["hosts"][0]["name"], "工作站")
        self.assertTrue(loaded.rename("local", " "))
        self.assertTrue(loaded.rename(peer["id"], ""))
        self.assertEqual([h["name"] for h in loaded.view(False, False)["hosts"]], ["本机", "worker"])

    def test_fast_target_keeps_phase_and_drops_backlog(self):
        reader = Reader(1)
        source = self.source
        with patch("experiments.read_source", return_value={"status":"ready"}) as read:
            for i, tick in enumerate((0, .998, 2.013, 2.997, 4.001, 9.52, 10.52)):
                reader.poll(source, 1000+tick, tick, 3)
                reader.thread.join(1)
                self.assertEqual(read.call_count, i+1)
                reader.poll(source, 1000+tick, tick+.06, 3)
                self.assertEqual(read.call_count, i+1)
            reader.reschedule(60)
            reader.poll(source, 1011, 11, 3)
            reader.thread.join(1)
            self.assertEqual(reader.next_due, 71)

    def test_slow_source_never_queues_and_completed_event_does_not_launch_work(self):
        signal, unblock, started = threading.Event(), threading.Event(), threading.Event()
        def slow(*args):
            started.set()
            unblock.wait(2)
            return dict(status="ready", jobs=[RUNNING])
        monitor = ExperimentMonitor(self.root, completed=signal.set)
        monitor.set_interval(1)
        with patch("experiments.read_source", side_effect=slow) as read:
            monitor.tick({}, False, 1000, 0)
            self.assertTrue(started.wait(1))
            monitor.tick({}, False, 1001, 1)
            monitor.tick({}, False, 1002, 2)
            unblock.set()
            self.assertTrue(signal.wait(1))
            monitor.tick({}, False, 1002.1, 2.1, collect_only=True)
            self.assertTrue(monitor.busy)
            self.assertEqual(read.call_count, 1)
            monitor.tick({}, True, 1003, 3)
            self.assertFalse(monitor.busy)
            monitor.close()

    def test_stream_frames_are_bounded_and_cannot_swallow_another_sample(self):
        stream = io.BytesIO(b"login\r\nX:>BEGIN \r\n"+CARD+b"END\r\nBEGIN\nnext\nEND\n")
        self.assertEqual(SshReader._frame(stream, b"BEGIN", b"END"), CARD)
        self.assertEqual(SshReader._frame(stream, b"BEGIN", b"END"), b"next\n")
        for blob in (b"BEGIN\npartial", b"BEGIN\n"+b"a"*MAX_OUTPUT+b"\nEND\n", b"no marker"):
            with self.assertRaises(OSError):
                SshReader._frame(io.BytesIO(blob), b"BEGIN", b"END")

    def test_fast_ssh_client_only_issues_fixed_reads_and_reuses_one_process(self):
        config = self.root / "config"
        config.write_text("Host lab\n HostName example.test\n")
        for path, shell in (("/runs/a.json","sh -s"), ("E:/runs/a.json","cmd.exe /D /Q")):
            client = Mock()
            client.poll.return_value = None
            client.stdin = io.BytesIO()
            client.stdout = io.BytesIO((b"DS_FIXED_BEGIN\n"+CARD+b"DS_PROGRESS\n"
                                        b'{"status":"running"}\nDS_FIXED_END\n')*2)
            source = dict(type="ssh", value="lab "+path, config=str(config), alias="untrusted & text")
            with (patch("experiment_sources.subprocess.Popen", return_value=client) as launch,
                  patch("experiment_sources.uuid.uuid4", return_value=Mock(hex="FIXED"))):
                session = SshReader()
                for _ in range(2):
                    self.assertEqual(read_source(source, 0, session=session)["jobs"][0]["state"], "running")
                launch.assert_called_once()
                self.assertEqual(launch.call_args.args[0][-2:], ["lab",shell])
                self.assertNotIn(b"untrusted", client.stdin.getvalue())
                self.assertEqual(client.stdin.getvalue().count(b"nvidia-smi --query-gpu"), 2)
                session.close()
                client.kill.assert_called_once()
                with self.assertRaises(OSError):
                    session.query(source)

    def test_retiming_slow_ssh_preserves_backoff_and_ends_fast_session(self):
        reader = Reader(1)
        source = {"type":"ssh"}
        with patch("experiments.read_source", side_effect=OSError):
            reader.poll(source, 1000, 0, 1)
            reader.thread.join(1)
            self.assertEqual(reader.take(source, .1, 1)["status"],"offline")
            reader.reschedule(2)
            self.assertGreaterEqual(reader.next_due, 60)
        session = reader.session = Mock()
        reader.reschedule(0)
        session.close.assert_called_once()
        self.assertIsNone(reader.session)

    def test_read_only_explicit_alias_linux_and_windows(self):
        config = self.root / "config"
        config.write_text("Host *\nHost student lab-01\n HostName localhost\n")
        self.assertEqual(ssh_fields("lab-01 /研究/进度.json"), ("lab-01", "/研究/进度.json"))
        for path, cmd in (("/mnt/experiments/x.json", "head -c"), ("D:/lab runs/task.json", "type ")):
            args = ssh_command("lab-01 "+path, config)
            self.assertIn("BatchMode=yes", args)
            self.assertIn("StrictHostKeyChecking=yes", args)
            self.assertIn("ClearAllForwardings=yes", args)
            self.assertEqual(args[-2], "lab-01")
            self.assertIn(cmd, args[-1])
            self.assertNotIn("python", args[-1])
        with self.assertRaises(ValueError):
            ssh_command("unknown", config)
        config.write_text("Host lab-01\n ProxyCommand test\n")
        with self.assertRaises(ValueError):
            ssh_command("lab-01", config)
        for invalid in ("-F", "host@user", "1.2.3.4", "job\nother", "node relative.json",
                        "test /x/../file.json", "host /x&more.json", "host /%ENV%.json"):
            with self.assertRaises(ValueError):
                ssh_fields(invalid)

    def test_gpu_rows_mixed_hardware(self):
        self.assertEqual(gpu_rows({}), [])
        a, b = gpu_rows(dict(gpus={"vendor-a": dict(label="One", gpu_usage=0, vram_gb=6, vram_total_gb=8),
                                  "vendor-b": dict(gpu_name="Two", vram_total_gb=16, vram_free_gb=9.5)}))
        self.assertEqual((a["free"], b["free"]), (2, 9.5))
        self.assertNotIn("temp", b)
        self.assertNotIn("power", a)
        self.assertEqual(a["usage"], 0)

    def test_remote_partial_readings_and_progress(self):
        metrics = CARD + b"GPU B, 10, [N/A], [N/A], 0, 8192\n1,python.exe\n2,/usr/bin/llama-server\n"
        record = b'{"stage":"train","status":"running","step":12,"total_steps":60,"elapsed":30}'
        gpus, jobs = remote_rows(metrics+b"DS_PROGRESS\r\n"+record, time.time())
        self.assertEqual(len(gpus), 2)
        self.assertEqual(gpus[0]["free"], 3)
        self.assertNotIn("power", gpus[1])
        self.assertEqual([j["kind"] for j in jobs], ["train", "infer"])
        self.assertEqual(jobs[0]["eta"], 120)
        self.assertNotIn("python.exe", str(jobs))
        self.assertEqual(remote_rows(CARD+b"DS_PROGRESS\n{}", 1000)[1][0]["state"], "error")
        self.assertEqual(remote_rows(b"DS_NO_GPU\nDS_NO_APPS\nDS_PROGRESS\n"+record, 1000)[1][0]["progress"], 20)
        stale = b'{"status":"running","updated":1670000000}'
        self.assertEqual(remote_rows(CARD+b"DS_PROGRESS\n"+stale, 1670002000)[1][0]["state"], "stale")
        with self.assertRaises(OSError):
            remote_rows(b"DS_NO_GPU\nDS_NO_APPS\n", time.time())

    def test_local_log_status(self):
        path = self.root / "metrics.json"
        source = dict(value=str(path), type="log")
        path.write_text('{"status":"running","step":4,"total":10}')
        now = time.time()
        self.assertEqual(read_source(source, now)["jobs"][0]["progress"], 40)
        self.assertEqual(read_source(source, now+950)["status"], "stale")
        path.write_text('{"status":"failed"}')
        self.assertEqual(read_source(source, now+950)["jobs"][0]["state"], "failed")

    def test_shared_ids_are_private_stable_and_not_positions(self):
        jobs = [dict(RUNNING, pid=444, command="hidden", path="hidden"), dict(RUNNING, id="555-1234")]
        path = self.root / "readings.json"
        aliases = {"444-123456": "a"*32, "555-1234": "b"*32}
        clean = snapshot(1000, [dict(name="Vendor", hostname="hidden")], jobs,
                         export=True, identifiers=aliases)
        for private in ("444", "555", "started", "hidden", "pid", "command"):
            self.assertNotIn(private, str(clean))
        save_snapshot(path, clean)
        source = dict(type="snapshot", value=str(path))
        first = read_source(source, 1010)["jobs"]
        save_snapshot(path, snapshot(1010, [], jobs[::-1], export=True, identifiers=aliases))
        second = read_source(source, 1011)["jobs"]
        self.assertEqual(first, second[::-1])
        self.assertEqual(read_source(source, 1250)["status"], "stale")
        self.assertEqual(read_source(source, 1250)["jobs"], [])
        with self.assertRaises(ValueError):
            snapshot(1011, [], first + first)

    def test_share_cannot_replace_foreign_files_or_itself(self):
        path = self.root / "notes.json"
        path.write_text('{"saved":true}')
        with self.assertRaises(ValueError):
            save_snapshot(path, {})
        self.assertEqual(json.loads(path.read_text()), {"saved": True})
        self.assertTrue(self.monitor.add("share", str(path)))
        self.assertFalse(self.monitor.add("snapshot", str(self.root / "tasks" / ".." / path.name)))
        self.assertTrue(self.monitor.remove("share"))
        self.assertFalse(self.monitor.add("share", str(self.monitor.path)))
        flag = threading.Event()
        flag.set()
        save_snapshot(self.root / "other.json", {}, flag)
        self.assertFalse((self.root / "other.json").exists())

    def test_no_false_failure_on_disconnect_or_resume(self):
        def accept(status, *jobs):
            return self.monitor.accept(self.source, dict(status=status, jobs=list(jobs)), 1000)
        for status in ("offline", "stale", "error"):
            self.assertFalse(accept("ready", RUNNING))
            self.assertFalse(accept(status))
            self.assertFalse(accept("ready"))
            self.assertFalse(accept("ready"))
        accept("ready", RUNNING)
        self.assertFalse(accept("ready"))
        self.assertFalse(accept("ready", RUNNING))
        self.assertFalse(accept("ready"))
        self.assertEqual(accept("ready"), [("", "PyTorch", "ended")])
        self.assertFalse(accept("ready"))

    def test_only_confirmed_terminal_events_once(self):
        for state in ("completed", "failed"):
            self.monitor.accept(self.source, dict(status="ready", jobs=[RUNNING]), 1000)
            row = dict(status="ready", jobs=[dict(RUNNING, state=state)])
            self.assertEqual(self.monitor.accept(self.source, row, 1001), [("", "PyTorch", state)])
            self.assertFalse(self.monitor.accept(self.source, row, 1002))
        self.monitor.set_option("notify", False)
        self.monitor.accept(self.source, dict(status="ready", jobs=[RUNNING]), 1003)
        self.assertFalse(self.monitor.accept(self.source, row, 1004))

    def test_protection_pauses_polling_and_background_cadence(self):
        monitor = self.monitor
        with patch.object(Reader, "poll", return_value=dict(status="ready", jobs=[RUNNING])) as poll:
            monitor.tick({}, True, 1000, 0)
            poll.assert_not_called()
            monitor.tick({}, False, 1001, 1)
            self.assertTrue(monitor.busy)
            monitor.tick({}, True, 1002, 2)
            poll.assert_called_once()
            self.assertFalse(monitor.busy)
            self.assertFalse(monitor.view(True, True)["hosts"][0]["jobs"])
            monitor.set_option("enabled", False)
            monitor.tick({}, False, 1003, 3)
            poll.assert_called_once()
        policy = SamplingPolicy()
        for interactive, reduced, interval in ((False, False, 2), (True, False, .5), (True, True, 5)):
            self.assertEqual(policy.select({"cpu_usage":5}, 10, .5, enabled=False, interactive=interactive,
                                           reduced=reduced, experiment=True)[1], interval)

    def test_unavailable_peer_backs_off_and_drops_inflight_result_on_pause(self):
        reader = Reader()
        peer = {"type":"ssh"}
        with patch("experiments.read_source", side_effect=OSError):
            reader.poll(peer, 1000, 0, 1)
            reader.thread.join(1)
            self.assertEqual(reader.poll(peer, 1001, 1, 1)["status"], "offline")
            self.assertGreater(reader.next_due, 31)
            reader.poll(peer, 1100, 100, 1)
            reader.thread.join(1)
            self.assertIsNone(reader.poll(peer, 1101, 101, 2))


class Integration(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    resize = fixture.IntegratedWorkspaceTests.resize

    def test_dashboard_navigation_is_lazy_and_preserves_editor(self):
        self.ui._experiments = ExperimentMonitor(self.folder)
        self.ui.change("refresh", 0.5)
        draft = copy.deepcopy(self.ui._draft)
        self.click("nav_5")
        self.assertFalse(self.item("experimentLoader").property("active"))
        self.click("openExperimentsButton")
        self.assertTrue(self.ui._experiment_visible)
        self.assertTrue(self.item("experimentLoader").property("active"))
        self.click("experimentManageSources")
        self.assertTrue(self.ui.addExperimentSource("ssh", "lab-worker"))
        self.assertEqual(self.ui.experimentState["hosts"][1]["name"], "lab-worker")
        identifier = self.ui.experimentState["hosts"][1]["id"]
        self.assertTrue(self.ui.renameExperimentSource(identifier, "实验室"))
        self.assertEqual(self.ui.experimentState["hosts"][1]["name"], "实验室")
        self.assertTrue(self.ui.setExperimentInterval(1))
        self.assertEqual(self.ui.experimentState["interval"], 1)
        self.assertTrue(self.ui.setExperimentOption("reduce", False))
        self.ui.refreshExperiments()
        self.assertTrue(self.ui.removeExperimentSource(self.ui.experimentState["hosts"][1]["id"]))
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(150)
        self.assertFalse(self.ui._experiment_visible)
        self.resize(720, 600)
        QTest.keyClick(self.window, Qt.Key_7, Qt.ControlModifier)
        QTest.qWait(150)
        self.assertTrue(self.item("experimentLoader").property("active"))
        self.assertEqual(draft, self.ui._draft)

    def test_one_minute_of_detail_without_expanding_main_bar(self):
        ui = self.ui
        for i in range(801):
            frame = dict(time=int(self.now)-80+i/10, cpu_usage=10)
            ui._history.append(frame)
            ui._remember_minute(frame)
        self.assertEqual(len(ui._history), 40)
        self.assertLessEqual(len(ui._minute_history), 61)
        item = next(r for r in ui._saved["top_bar"]["items"] if r["metric"]=="cpu_usage")
        detail = ui.topBarDetailRow(item["id"])
        self.assertGreaterEqual(detail["history_elapsed_s"], 59)
        self.assertLessEqual(detail["history_elapsed_s"], 60)
        ui._remember_minute(dict(time=self.now+50))
        self.assertEqual(len(ui._minute_history), 1)
        ui.set_memory_pressure(True)
        self.assertFalse(ui._minute_history)
