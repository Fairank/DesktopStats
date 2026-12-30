"""Experiment detection uses mock process identities and disposable logs only."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import psutil

import experiment_probe as probe

NOW = 1800000000.0


def fake(pid, exe, *args, parent=4, age=40):
    row = Mock(pid=pid)
    row.name.return_value = exe
    row.create_time.return_value = NOW - age
    row.ppid.return_value = parent
    row.cmdline.return_value = [exe, *args]
    row.is_running.return_value = True
    return row


def scan(*processes):
    by_pid = {p.pid: p for p in processes}
    rows = [(p.pid, p.name.return_value) for p in processes]
    with patch.object(probe, "_candidates", return_value=rows), \
            patch.object(psutil, "Process", side_effect=by_pid.__getitem__):
        return probe.scan_jobs(NOW)


class DetectionTests(unittest.TestCase):
    def test_framework_and_script_signals_are_generic(self):
        cases = [
            ("pythonw.exe", ["-u", r"C:\work\train.py"], "train"),
            ("python3.11", ["run_eval.py", "--model", "model"], "eval"),
            ("python", ["-X", "utf8", "-m", "torch.distributed.run", "finetune.py"], "train"),
            ("python", ["-m", "vllm.entrypoints.openai.api_server", "--model", "m"], "infer"),
            ("python", ["-m", "lm_eval", "--model", "hf"], "eval"),
            ("python", ["someone.py", "--model_name_or_path=a", "--num_train_epochs", "1"], "train"),
            ("python", ["my_eval.py", "--model-path=x"], "eval"),
            ("python", ["run_qa.py", "--do-train=False", "--do-eval", "true"], "eval"),
            ("llamafactory-cli", ["train", "config.yaml"], "train"),
            ("accelerate.exe", ["launch", "train.py"], "train"),
            ("deepspeed", ["inference.py"], "infer"),
            ("llama-server.exe", ["-m", "not-public.gguf"], "infer"),
            ("ollama", ["run", "not-public"], "infer"),
            ("llama-bench", ["-m", "model"], "eval"),
            ("yolo", ["detect", "train", "model=yolo.pt"], "train"),
        ]
        for executable, args, expected in cases:
            with self.subTest(executable=executable, args=args):
                job, = scan(fake(52, executable, *args))
                self.assertEqual(job["kind"], expected)
                self.assertEqual(job["state"], "running")
                self.assertEqual(job["started"], NOW-40)
                self.assertNotIn("not-public", json.dumps(job))

    def test_does_not_report_idle_services_unrelated_jobs_or_test_tools(self):
        cases = [
            ("ollama.exe", ["serve"]), ("ollama.exe", ["pull", "some-model"]),
            ("python.exe", ["-m", "pytest", "train.py"]),
            ("python.exe", ["test_train.py", "--model", "x"]),
            ("python.exe", ["-c", "import train"]),
            ("python.exe", ["build.py", "tests/eval.py"]),
            ("python.exe", ["run_review.py", "--input", "train.py"]),
            ("python.exe", ["train_tickets.py"]),
            ("python.exe", ["benchmark.py"]), ("python.exe", ["train.py", "--help"]),
            ("accelerate", ["config"]), ("cmd.exe", ["train.py"]),
        ]
        for exe, args in cases:
            with self.subTest(exe=exe, args=args):
                self.assertFalse(scan(fake(42, exe, *args)))

    def test_other_software_never_has_arguments_requested_and_access_denial_is_local(self):
        other = fake(10, "word.exe", "--model", "fake")
        gone = fake(11, "python.exe")
        gone.cmdline.side_effect = psutil.AccessDenied(11)
        stale = fake(12, "python.exe", "train.py")
        stale.is_running.return_value = False
        found = fake(13, "python.exe", r"D:\Users\test-private\train.py", "--token=secret", "--model=hidden")
        (job,) = scan(other, gone, stale, found)
        self.assertEqual(set(job), {"id", "name", "state", "kind", "started"})
        for token in ("hidden", "private", "secret"):
            self.assertNotIn(token, json.dumps(job))
        other.cmdline.assert_not_called()
        found.cwd.assert_not_called()

    def test_children_share_one_job_and_reused_pids_do_not(self):
        outer = fake(10, "torchrun.exe", "--nproc_per_node=2", "train.py", age=100)
        first = fake(11, "python.exe", "train.py", parent=10)
        second = fake(12, "python.exe", "train.py", parent=10)
        separate = fake(13, "python.exe", "train.py")
        jobs = scan(first, outer, second, separate)
        self.assertEqual(len(jobs), 2)
        old = next(j for j in jobs if j["name"] == "PyTorch")
        new, = scan(fake(10, "torchrun.exe", "train.py", age=10))
        self.assertNotEqual(new["id"], old["id"])
        self.assertEqual(len(scan(first, fake(10, "python.exe", "train.py", age=1))), 2)

    def test_gpu_executable_does_not_leak_path_or_claim_unrelated_python_is_ml(self):
        self.assertIsNone(probe.classify_gpu_process("python.exe"))
        self.assertIsNone(probe.classify_gpu_process("private_tool.exe"))
        self.assertEqual(probe.classify_gpu_process(r"C:\Users\test-private\llama-server.exe"), ("llama.cpp", "infer"))
        self.assertEqual(probe.classify_gpu_process("LLAMA-BENCH.EXE"), ("llama.cpp", "eval"))


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def log(self, name, contents, age=10):
        path = self.folder / name
        path.write_text(contents, encoding="utf8")
        os.utime(path, (NOW-age, NOW-age))
        return path

    def test_generic_progress_counts_eta_and_explicit_state_only(self):
        row = dict(status="running", done=12, total=100, seconds=30, stage="train", token="secret")
        result = probe.parse_progress(json.dumps(row), NOW)
        self.assertEqual(result, dict(state="running", kind="train", current=12, total=100,
                                      progress=12, elapsed=30, eta=220))
        for key, state in (("error", "failed"), ("done", "completed")):
            result = probe.parse_progress(json.dumps(dict(row, status=key)), NOW)
            self.assertEqual(result["state"], state)
            self.assertNotIn("eta", result)

    def test_no_mixed_scales_or_false_completions(self):
        self.assertEqual(probe.parse_progress('{"global_step":1,"epochs":2}', NOW), {})
        self.assertEqual(probe.parse_progress('{"status":"running","percent":100}', NOW)["state"], "running")
        self.assertEqual(probe.parse_progress('{"current":5,"total":4}', NOW), {})
        self.assertEqual(probe.parse_progress('{"progress":NaN}', NOW), {})
        self.assertEqual(probe.parse_progress("accuracy 95%", NOW), {})
        self.assertEqual(probe.parse_progress("2000/12/01", NOW), {})
        self.assertEqual(probe.parse_progress("progress 101%", NOW), {})
        self.assertEqual(probe.parse_progress("100%|######| 44/44", NOW)["state"], "unknown")

    def test_text_tqdm_jsonl_and_partial_last_line(self):
        path = self.log("steps.jsonl", '{"step":1,"total_steps":4}\n{"step":2,"total_steps":4}\n{"step":3,')
        self.assertEqual(probe.read_progress(path, NOW)["progress"], 50)
        self.assertEqual(probe.read_progress(path, NOW)["updated"], NOW-10)
        for text, progress, eta in (
            ("Step 23 of 100 ETA: 1:04:00", 23, 3840),
            ("Epoch 1/5 ETA 23m", 20, 1380),
            ("11%\r42%|####    | 42/100 [00:11<00:16, 3.4it/s]", 42, 16),
            ('{"epoch":0.5,"num_train_epochs":1,"eta":25}', 50, 25),
            ("Progress: 3%", 3, None),
        ):
            with self.subTest(text=text):
                result = probe.parse_progress(text, NOW)
                self.assertEqual(result["progress"], progress)
                self.assertEqual(result.get("eta"), eta)
        self.assertEqual(probe.parse_progress("training completed", NOW)["state"], "completed")
        self.assertEqual(probe.parse_progress("CUDA out of memory", NOW)["state"], "failed")

    def test_automatic_trainer_progress_requires_an_explicit_fresh_state_file(self):
        path = self.log("trainer_state.json", '{"global_step":3,"max_steps":12,"run_name":"private"}')
        for args in (["--output_dir", str(self.folder)], ["--output-dir="+str(self.folder)]):
            process = fake(7, "python.exe", "train.py", *args)
            job, = scan(process)
            self.assertEqual(job["progress"], 25)
            self.assertEqual(job["eta"], 90)
            self.assertNotIn("private", json.dumps(job))
        os.utime(path, (NOW-90, NOW-90))
        self.assertNotIn("progress", scan(process)[0])
        self.assertNotIn("progress", scan(fake(8, "python", "train.py"))[0])

    def test_bounded_reads_no_devices_links_or_binary(self):
        utf16 = self.folder/"powershell.json"
        utf16.write_text('{"progress":0.6,"status":"正在运行"}', encoding="utf-16")
        self.assertEqual(probe.read_progress(utf16, NOW)["progress"], 60)
        large = self.log("large.log", "x"*(probe._MAX_BYTES+200)+"\nstep 5/10")
        self.assertEqual(probe.read_progress(large, NOW)["progress"], 50)
        too_big = self.log("data.json", " "*(probe._MAX_BYTES+1)+'{"percent":30}')
        for path in (too_big, self.folder, self.folder/"missing", self.log("binary", "\x00step 3/6"),
                     self.log("bad.json", '{"step":5,"total":9'), "relative.log", r"\\server\share\file"):
            self.assertEqual(probe.read_progress(path, NOW), {})
        with patch("experiment_probe.stat.S_ISLNK", return_value=True):
            self.assertEqual(probe.read_progress(large, NOW), {})
