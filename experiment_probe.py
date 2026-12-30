"""Read-only, transient experiment signals. No Qt, process control or directory searches.

Only allowlisted launchers have their command lines inspected. Never report raw
arguments, file names, paths, account names or arbitrary text from a progress log.
"""
import datetime
import json
import math
import os
from pathlib import Path
import re
import stat

import psutil

_MAX_BYTES = 128 * 1024
_MAX_JOBS = 32
_MAX_AUTOMATIC_READS = 8
_PYTHON = re.compile(r"(?:python(?:w)?(?:\d+(?:\.\d+)?)?|py|pypy3?)$")
_LAUNCHERS = {
    "torchrun": "PyTorch", "torch.distributed.run": "PyTorch",
    "torch.distributed.launch": "PyTorch", "deepspeed": "DeepSpeed",
    "deepspeed.launcher.launch": "DeepSpeed", "deepspeed.launcher.runner": "DeepSpeed",
    "accelerate": "Accelerate", "accelerate.commands.launch": "Accelerate",
}
_FRAMEWORKS = {
    "vllm": ("infer", "vLLM"), "sglang": ("infer", "SGLang"),
    "ollama": ("infer", "Ollama"), "llama-server": ("infer", "llama.cpp"),
    "llama-cli": ("infer", "llama.cpp"), "llama-bench": ("eval", "llama.cpp"),
    "llama-perplexity": ("eval", "llama.cpp"), "lm_eval": ("eval", "lm-eval"),
    "lm-eval": ("eval", "lm-eval"), "evalscope": ("eval", "EvalScope"),
    "opencompass": ("eval", "OpenCompass"), "lighteval": ("eval", "LightEval"),
    "text-generation-launcher": ("infer", "TGI"), "text-generation-server": ("infer", "TGI"),
    "axolotl": ("train", "Axolotl"), "llamafactory-cli": ("train", "LLaMA Factory"),
    "llamafactory": ("train", "LLaMA Factory"), "swift": ("train", "ms-swift"),
    "yolo": ("train", "Ultralytics"), "ultralytics": ("train", "Ultralytics"),
}
_STAGES = {
    "train": {"train", "training", "finetune", "finetuning", "pretrain", "sft", "dpo", "grpo", "rlhf"},
    "infer": {"infer", "inference", "predict", "prediction", "generate", "chat", "serve", "deploy"},
    "eval": {"eval", "evaluate", "evaluation", "benchmark", "val", "validate", "validation", "bench"},
}
_MODEL_FLAGS = {"--model", "--model-name", "--model-path", "--model-name-or-path",
                "--base-model", "--pretrained-model-name-or-path", "--checkpoint", "--weights"}
_TRAIN_FLAGS = {"--epochs", "--learning-rate", "--num-train-epochs", "--max-steps",
                "--per-device-train-batch-size", "--train-batch-size", "--lora-rank", "--do-train"}
_EVAL_FLAGS = {"--do-eval", "--eval-dataset", "--per-device-eval-batch-size", "--tasks"}
_INFER_FLAGS = {"--max-new-tokens", "--max-tokens", "--do-predict", "--tensor-parallel-size"}
_PLAIN_SCRIPTS = {
    "train", "training", "train_all", "train_model", "finetune", "finetuning", "pretrain",
    "infer", "inference", "eval", "evaluate", "evaluation", "sft", "dpo", "grpo",
    "train_network", "train_dreambooth", "train_dreambooth_lora", "run_clm", "run_mlm",
    "run_glue", "run_qa", "run_ner", "run_summarization", "run_translation",
}
_AI_TERMS = {"transformers", "torch", "pytorch", "llama", "llm", "lora", "qlora", "bert",
             "gpt", "llama3", "yolo", "sdxl", "nlp", "peft", "model", "diffusion", "trainer",
             "rlhf", "sft", "dpo", "grpo", "cuda", "onnx", "tensorflow", "keras", "unet",
             "mistral", "qwen", "qwen2", "qwen3", "gemma", "clip", "vit", "nf4", "bf16", "lstm"}


def _leaf(text):
    return text.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def classify_gpu_process(executable_basename):
    """Label concrete GPU model runtimes, never arbitrary GPU Python processes."""
    if not isinstance(executable_basename, str):
        return None
    name = _leaf(executable_basename)
    if name in ("ollama_llama_server", "ollama-runner"):
        return "Ollama", "infer"
    if name in ("llama-bench", "llama-perplexity", "llama-cli", "llama-server",
                "ollama", "vllm", "sglang", "text-generation-server", "text-generation-launcher",
                "lm_eval", "lm-eval", "opencompass", "evalscope", "lighteval"):
        kind, label = _FRAMEWORKS[name]
        return label, kind
    return None


def _python_entry(arguments):
    """Find the invoked script or -m module, not script names in user data."""
    index = 0
    while index < len(arguments):
        arg = arguments[index]
        index += 1
        if arg in ("-", "-c", "-i", "-h", "--help", "--version") or arg.startswith("-c"):
            return "", []
        if arg == "-m" and index < len(arguments):
            return arguments[index].lower(), arguments[index+1:]
        if arg in ("-X", "-W", "--check-hash-based-pycs"):
            index += 1
        if not arg.startswith("-"):
            return _leaf(arg).removesuffix(".pyw").removesuffix(".py"), arguments[index:]
    return "", []


def _classify(exe, args):
    entry, tail = (_python_entry(args) if _PYTHON.fullmatch(exe) else (exe, args))
    if not entry or entry.startswith(("test_", "tests.", "pytest", "unittest", "pip.")):
        return None
    if any(arg in ("--help", "-h", "--version", "--dry-run") for arg in tail):
        return None
    first = tail[0].lower() if tail else ""
    launcher = _LAUNCHERS.get(entry)
    if entry == "accelerate" and first != "launch":
        return None
    if launcher:
        if not tail:
            return None
        script = next((_leaf(arg)[:-3] for arg in tail if arg.lower().endswith(".py")), "")
        if script.startswith("test_"):
            return None
        entry = script or entry
    framework = entry.split(".")[0]
    # Config generators often emit explicit false switches alongside true ones.
    flags = set()
    for index, arg in enumerate(tail):
        if arg.startswith("--"):
            key, equals, value = arg.partition("=")
            if not equals and index+1 < len(tail):
                value = tail[index+1]
            if value.lower() not in ("false", "0", "off", "no"):
                flags.add(key.lower().replace("_", "-"))
    model = bool(flags & _MODEL_FLAGS)
    tokens = set(re.split(r"[_.-]+", entry.replace("fine_tun", "finetun").replace("fine-tun", "finetun")))
    if tokens & {"test", "tests", "pytest", "unittest"}:
        return None
    if framework in _FRAMEWORKS:
        # Ignore service management, model downloads and package management.
        if framework == "ollama" and first not in {"run", "runner"}:
            return None
        if framework in ("llamafactory-cli", "swift", "axolotl") and first not in {
            "train", "sft", "dpo", "grpo", "rlhf", "pretrain", "eval", "infer", "deploy", "chat", "api"
        }:
            return None
        if first in {"download", "list", "pull", "install", "config", "version", "env", "help", "collect-env"}:
            return None
        kind, label = _FRAMEWORKS[framework]
        if framework in ("yolo", "ultralytics"):
            first = next((v for v in tail[:3] if v in {"train", "val", "predict", "benchmark"}), "")
            if not first:
                return None
        if first == "api":
            kind = "infer"
        for mode, names in _STAGES.items():
            if first in names or tokens & names:
                kind = mode
                break
        return kind, label
    if flags & {"--do-train", "--do-eval", "--do-predict"}:
        if "--do-train" in flags:
            return "train", launcher or "Transformers"
        return ("eval" if "--do-eval" in flags else "infer"), launcher or "Transformers"
    has_context = launcher or model or tokens & _AI_TERMS or flags & _TRAIN_FLAGS
    if not (has_context or entry in _PLAIN_SCRIPTS or entry in {"run_eval", "run_train", "run_inference"}):
        return None
    label = launcher or ("Transformers" if "--model-name-or-path" in flags else "Python")
    for mode, names in _STAGES.items():
        if tokens & names:
            return mode, label
    if model and flags & _EVAL_FLAGS:
        return "eval", label
    if model and flags & _INFER_FLAGS:
        return "infer", label
    if launcher or entry in _PLAIN_SCRIPTS or (model and flags & _TRAIN_FLAGS):
        return "train", label
    return None


def _number(raw):
    if type(raw) not in (int, float, str):
        return None
    try:
        value = float(raw)
        if math.isfinite(value) and 0 <= value <= 1e15:
            return value
    except (OverflowError, ValueError):
        pass
    return None


def _time(raw, now):
    value = _number(raw)
    if value is None and isinstance(raw, str):
        try:
            value = datetime.datetime.fromisoformat(raw).timestamp()
        except (OSError, ValueError, OverflowError):
            return None
    if value is not None:
        if value >= 1e12:
            value /= 1000
        if 0 < value <= now + 60:
            return value
    return None


def _duration(raw):
    value = _number(raw)
    if value is not None:
        return value
    if isinstance(raw, str) and len(raw) < 32:
        match = re.fullmatch(r"(?:(\d{1,5}):)?(\d{1,4}):([0-5]\d)", raw.strip())
        if match:
            h, m, s = match.groups()
            return int(h or 0)*3600 + int(m)*60 + int(s)
        match = re.fullmatch(r"(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?", raw.strip())
        if match and any(match.groups()):
            h, m, s = match.groups()
            return int(h or 0)*3600 + int(m or 0)*60 + int(s or 0)
    return None


def _progress(record):
    """Extract counters on the same scale. Never divide steps by epochs."""
    def get(*keys):
        return next((record[k] for k in keys if record.get(k) is not None), None)

    result = {}
    for current, total in (
        (("global_step", "current_step", "current_steps", "step", "iteration"),
         ("max_steps", "total_steps", "num_steps", "max_iterations", "total_iterations", "total")),
        (("current", "completed", "processed", "done", "count", "samples_done", "items_done"),
         ("total", "target", "total_samples", "total_items")),
        (("epoch", "current_epoch"), ("epochs", "total_epochs", "num_train_epochs", "max_epochs")),
    ):
        i, n = _number(get(*current)), _number(get(*total))
        if i is not None and n is not None and i <= n and n > 0:
            result.update(current=i, total=n, progress=100*i/n)
            break
    if not result:
        raw = get("percent", "percentage", "progress_percent", "progress_pct", "pct", "progress")
        value = _number(raw.strip().removesuffix("%") if isinstance(raw, str) else raw)
        if value is not None and value <= 100:
            if raw == record.get("progress") and 0 < value < 1 and "%" not in str(raw):
                value *= 100
            result["progress"] = value
    eta = _duration(get("eta_seconds", "eta_sec", "eta", "remaining_seconds", "remaining_time"))
    elapsed = _duration(get("elapsed_seconds", "elapsed", "seconds", "elapsed_time"))
    if elapsed is not None and elapsed <= 365*86400 and result:
        result["elapsed"] = elapsed
        percent = result.get("progress")
        if eta is None and elapsed > 0 and percent and percent < 100:
            eta = elapsed * (100 - percent) / percent
    if eta is not None and eta <= 365*86400:
        result["eta"] = eta
    return result


def _record(record, now):
    if not isinstance(record, dict):
        return {}
    for key in ("progress", "metrics", "training", "trainer_state"):
        if isinstance(record.get(key), dict):
            record = {**record[key], **record}
    result = _progress(record)
    state = str(record.get("state") or record.get("status") or "").strip().lower()
    if state in {"failed", "error", "aborted", "cancelled", "canceled", "interrupted", "killed", "失败", "中断"}:
        result["state"] = "failed"
    elif state in {"done", "finished", "success", "succeeded", "completed", "complete", "已完成", "完成"} or record.get("done") is True:
        result["state"] = "completed"
    elif state in {"active", "running", "training", "in_progress", "运行中", "正在运行"}:
        result["state"] = "running"
    if not result:
        return {}
    if result.get("state") in ("completed", "failed"):
        result.pop("eta", None)
    for key, fields in (("started", ("started", "started_at", "start_time", "start_ts")),
                        ("updated", ("updated", "updated_at", "timestamp", "time", "ts"))):
        value = next((_time(record[k], now) for k in fields if k in record), None)
        if value is not None:
            result[key] = value
    raw_kind = str(record.get("kind") or record.get("stage") or record.get("phase") or "").lower()
    for kind, names in _STAGES.items():
        if raw_kind in names:
            result["kind"] = kind
    return result


_RATIO = re.compile(
    r"(?<![\d./-])(\d{1,12}(?:\.\d{1,4})?)\s*(?:/|\bof\b)\s*(\d{1,12})(?![\d./-])", re.I)
_PERCENT = re.compile(r"(?<![\d.\-])(\d{1,3}(?:\.\d{1,4})?)\s*%")
_ETA = re.compile(r"(?:\beta\b[:=\s]+|<)(\d{1,5}(?::\d\d){1,2}|\d{1,7}(?:h\d+m\d+s|m\d+s|s|m|h)?)", re.I)
_CONTEXT = re.compile(r"\b(?:iteration|iter|steps?|epochs?|batches|samples|progress|training|evaluating)\b|进度|步数|轮次", re.I)
_FINISHED = re.compile(r"^(?:training|evaluation|inference|experiment|job|run|训练|推理|评测)?\s*(?:completed|finished|done|已完成|完成)[.!。]?$", re.I)
_FAILED = re.compile(r"^(?:(?:training|evaluation|inference|experiment|job|run|训练|推理|评测)\s*)?(?:failed|aborted|interrupted|失败|中断)(?:$|[.:!。])|^cuda out of memory|^torch\.cuda\.outofmemoryerror:", re.I)


def _progress_line(line):
    # Only parse task counters, not dates, learning rates, or accuracy percentages.
    line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line[:4096]).strip()
    if _FAILED.match(line):
        return {"state": "failed"}
    if _FINISHED.match(line):
        return {"state": "completed"}
    percent = _PERCENT.search(line)
    if not (_CONTEXT.search(line) or (percent and ("|" in line or percent.group() == line))):
        return {}
    result = {}
    ratio = _RATIO.search(line)
    if ratio:
        result = _progress(dict(current=ratio[1], total=ratio[2]))
    elif percent:
        result = _progress(dict(percent=percent[1]))
    eta = _ETA.search(line)
    if eta and result:
        result.update(_progress(dict(eta=eta[1].lower())))
    return result


def parse_progress(text, now):
    """Parse a bounded JSON document or recent complete JSONL/console records."""
    if not isinstance(text, str):
        return {}
    text = text[-_MAX_BYTES:].lstrip("\ufeff \t\r\n")
    if not text:
        return {}
    if text.startswith("{"):
        try:
            row = _record(json.loads(text), now)
        except (ValueError, RecursionError):
            pass
        else:
            return {"state": "unknown", **row} if row else {}
    for line in reversed(text.splitlines()[-128:]):
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                row = _record(json.loads(line), now)
            except (ValueError, RecursionError):
                continue
        else:
            row = _progress_line(line)
        if row:
            return {"state": "unknown", **row}
    return {}


def _local_info(path):
    """Do not follow UNC paths, redirects, devices, streams or cloud placeholders."""
    if not path.is_absolute() or len(str(path)) > 1024 or ".." in path.parts:
        return None
    if os.name == "nt":
        import ctypes
        if not re.fullmatch(r"[A-Za-z]:", path.drive):
            return None
        if any(":" in part or part.endswith((" ", ".")) for part in path.parts[1:]):
            return None
        if path.is_reserved() or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3:
            return None
    elif path.anchor == "//":
        return None
    for part in reversed((path, *path.parents)):
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & (0x400 | 0x1000 | 0x40000 | 0x400000)):
            return None
        if part != path and not stat.S_ISDIR(info.st_mode):
            return None
    return info if stat.S_ISREG(info.st_mode) else None


def _read(path, now, automatic=False):
    try:
        path = Path(path)
        info = _local_info(path)
        if not info or not info.st_size:
            return {}
        size = info.st_size
        if size > _MAX_BYTES and (automatic or path.suffix.lower() == ".json"):
            return {}
        with path.open("rb") as source:
            opened = os.fstat(source.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(info, opened):
                return {}
            if size > _MAX_BYTES:
                source.seek(size - _MAX_BYTES)
            raw = source.read(_MAX_BYTES)
        if size > _MAX_BYTES:
            raw = re.sub(rb"^[^\r\n]*[\r\n]?", b"", raw, count=1)
        if size <= _MAX_BYTES and raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            text = raw.decode("utf-16", errors="replace")
        elif b"\0" in raw:
            return {}
        else:
            text = raw.decode("utf-8-sig", errors="replace")
        # A partially replaced state file is not a stream of individual events.
        if automatic or path.suffix.lower() == ".json":
            row = _record(json.loads(text), now)
        else:
            row = parse_progress(text, now)
        if row:
            row.setdefault("state", "unknown")
            row.setdefault("updated", min(now, info.st_mtime))
        return row
    except (OSError, ValueError, UnicodeError, TypeError, OverflowError, RecursionError):
        return {}


def read_progress(path, now):
    """Read a user-selected absolute local file. Missing or unknown data returns {}."""
    return _read(path, now)


def _output_dir(args):
    for index, arg in enumerate(args):
        key, sep, value = arg.partition("=")
        if key in ("--output-dir", "--output_dir"):
            return value if sep else args[index+1] if index+1 < len(args) else ""
    return ""


def _auto_progress(process, args, started, now):
    directory = _output_dir(args)
    if not directory or len(directory) > 1000:
        return {}
    try:
        source = Path(directory)
        if not source.is_absolute():
            if source.drive or source.root:
                return {}
            source = Path(process.cwd()) / source
        row = _read(source / "trainer_state.json", now, automatic=True)
        if row.get("updated", 0) < started or row.get("state") in ("failed", "completed"):
            return {}
        details = {k: row[k] for k in ("current", "total", "progress", "eta", "updated") if k in row}
        percent = details.get("progress")
        if percent and percent < 100 and "eta" not in details:
            elapsed = row["updated"] - started
            if elapsed > 0:
                estimate = elapsed * (100 - percent) / percent
                if estimate <= 365*86400:
                    details["eta"] = estimate
        return details
    except (psutil.Error, OSError, ValueError):
        return {}


def _candidates():
    # One process-table read on Windows. Only known launchers need psutil handles.
    if os.name == "nt":
        from process_snapshot import WindowsProcessSnapshot
        rows = WindowsProcessSnapshot().read()["rows"]
        for row in rows:
            yield row["pid"], row["name"]
    else:
        for proc in psutil.process_iter(["name"]):
            yield proc.pid, proc.info["name"] or ""


def scan_jobs(now):
    """Return live roots, keyed by creation time as well as PID for reuse safety."""
    matches = {}
    reads = 0
    for pid, name in _candidates():
        exe = _leaf(name)
        if not (_PYTHON.fullmatch(exe) or exe in _LAUNCHERS or exe in _FRAMEWORKS):
            continue
        try:
            process = psutil.Process(pid)
            started = process.create_time()
            if not 0 < started <= now + 1 or _leaf(process.name()) != exe:
                continue
            args = process.cmdline()[1:257]
            task = _classify(exe, args)
            if not task:
                continue
            kind, label = task
            parent = process.ppid()
            info = {}
            if reads < _MAX_AUTOMATIC_READS and _output_dir(args):
                reads += 1
                info = _auto_progress(process, args, started, now)
            if not process.is_running():
                continue
            record = dict(id=f"{pid}-{round(started * 1000000)}", name=label, kind=kind,
                          started=started, state="running", **info)
            matches[pid] = (parent, record)
        except (psutil.Error, OSError, ValueError, OverflowError):
            continue

    # Distributed workers and Windows virtualenv launchers can mirror their
    # parent command. Never coalesce unrelated jobs with similar-looking names.
    jobs = []
    for pid, (parent, row) in matches.items():
        if parent != pid and parent in matches:
            outer = matches[parent][1]
            if outer["started"] <= row["started"] and outer["kind"] == row["kind"]:
                if "progress" in row and "progress" not in outer:
                    outer.update({k: row[k] for k in ("current", "total", "progress", "eta", "updated") if k in row})
                continue
        jobs.append(row)
    return sorted(jobs, key=lambda job: job["started"], reverse=True)[:_MAX_JOBS]
