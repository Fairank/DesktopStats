"""Optional, read-only inputs. Connection settings never travel with an exported layout."""
import csv
import json
import math
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from incidents import read_json, write_json

SCHEMA = "desktop-stats/gpu/1"
MAX_OUTPUT = 131072
MAX_JOBS = 24
MAX_HOSTS = 8
JOB_STATES = ("running", "completed", "failed", "ended", "unknown")
JOB_KINDS = ("train", "infer", "eval", "unknown")


def number(value, limit=1e12):
    return type(value) in (int, float) and 0 <= value <= limit and math.isfinite(value)


def text(value, default):
    if not isinstance(value, str):
        return default
    return "".join(c for c in value if c.isprintable()).strip()[:80] or default


def gpu_rows(data):
    devices = data.get("gpus") or ({"0": data} if data.get("gpu_name") else {})
    rows = []
    for device in list(devices.values())[:16]:
        row = {"name": text(device.get("label") or device.get("gpu_name"), "GPU")}
        for name, key in (("usage", "gpu_usage"), ("temp", "gpu_temp"), ("power", "gpu_power"),
                          ("total", "vram_total_gb")):
            if number(device.get(key)):
                row[name] = round(device[key], 3)
        used = device.get("vram_gb")
        if number(device.get("vram_free_gb")) and device["vram_free_gb"] <= row.get("total", -1):
            row["free"] = round(device["vram_free_gb"], 3)
        elif number(used) and used <= row.get("total", -1):
            row["free"] = round(max(0, device["vram_total_gb"] - used), 3)
        rows.append(row)
    return rows


def snapshot(now, gpus, jobs, *, export=False, identifiers=None):
    """Construct a new object from an allowlist, never serialize the host record."""
    result = dict(schema=SCHEMA, updated=now, gpus=[], jobs=[])
    for gpu in gpus[:16]:
        if isinstance(gpu, dict):
            result["gpus"].append(dict(name=text(gpu.get("name"), "GPU"),
                **{k: gpu[k] for k in ("usage", "temp", "power", "free", "total") if number(gpu.get(k))}))
    seen = set()
    for job in jobs[:MAX_JOBS]:
        if not isinstance(job, dict):
            continue
        kind, state = job.get("kind"), job.get("state")
        uid = job.get("id")
        if export:
            uid = identifiers.get(uid) if identifiers else None
            uid = uid or uuid.uuid4().hex
        if not isinstance(uid, str) or not re.fullmatch("[0-9a-f]{32}", uid) or uid in seen:
            raise ValueError("Invalid snapshot job identifier")
        seen.add(uid)
        item = dict(id=uid, name=text(job.get("name"), "Task"),
                    kind=kind if kind in JOB_KINDS else "unknown",
                    state=state if state in JOB_STATES else "unknown")
        for key in ("progress", "current", "total", "elapsed", "started", "eta"):
            if number(job.get(key), 100 if key == "progress" else 1e12):
                item[key] = job[key]
        if export:
            # Only named framework labels from the local detector are exported.
            # No PIDs, accounts, paths, external logs, commands or remote metadata.
            item.pop("started", None)
        result["jobs"].append(item)
    return result


def save_snapshot(path, payload, cancelled=None):
    path = Path(path)
    if path.suffix.lower() != ".json" or path.is_symlink():
        raise ValueError("Choose a dedicated JSON snapshot")
    if path.exists() and read_json(path).get("schema") != SCHEMA:
        raise ValueError("Existing file is not a shared snapshot")
    if cancelled is None or not cancelled.is_set():
        write_json(path, payload)


def ssh_fields(value):
    """Only accept a configured alias. No address, flags, user name or shell syntax."""
    if not isinstance(value, str) or not value.isprintable():
        raise ValueError("Invalid source")
    alias, _, path = value.strip().partition(" ")
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", alias)
            or re.fullmatch(r"[0-9.]+", alias)):
        raise ValueError("Invalid alias")
    path = path.strip().replace("\\", "/")
    if path:
        # Restrict the argument to ordinary absolute file names on both remote shells.
        if not re.fullmatch(r"(?:[A-Za-z]:)?/[\w. /-]{1,230}\.json", path, re.I):
            raise ValueError("Invalid progress path")
        if "//" in path or ".." in path.split("/"):
            raise ValueError("Invalid progress path")
    return alias, path


def ssh_command(value, config=""):
    alias, path = ssh_fields(value)
    config = Path(config) if config else Path.home()/".ssh"/"config"
    if (not config.is_absolute() or config.drive.startswith("\\\\") or not config.is_file()
            or config.stat().st_size > 1048576):
        raise ValueError("OpenSSH config not found")
    lines = config.read_text(encoding="utf-8-sig").splitlines()
    if any(re.match(r'^\s*"?(?:proxycommand|localcommand|knownhostscommand|include|match)"?[\s=]',
                    line, re.I) for line in lines):
        raise ValueError("Use a direct, trusted Host configuration")
    if not any(alias.casefold() in line.split("#", 1)[0].strip().casefold().split()[1:]
               for line in lines if re.match(r"^\s*host\s+", line, re.I)):
        raise ValueError("No explicit Host entry")
    exe = Path(os.environ.get("WINDIR", "C:/Windows"))/"System32"/"OpenSSH"/"ssh.exe"
    args = [str(exe), "-T", "-F", str(config)]
    for option in ("BatchMode=yes", "ConnectTimeout=5", "ConnectionAttempts=1", "StrictHostKeyChecking=yes",
                   "UpdateHostKeys=no", "ClearAllForwardings=yes", "ForwardAgent=no", "ForwardX11=no",
                   "PermitLocalCommand=no", "ControlMaster=no", "RemoteCommand=none", "RequestTTY=no"):
        args += ["-o", option]
    command = ("(nvidia-smi --query-gpu=name,utilization.gpu,temperature.gpu,power.draw,memory.free,memory.total"
               " --format=csv,noheader,nounits || echo DS_NO_GPU)"
               " && (nvidia-smi --query-compute-apps=pid,process_name"
               " --format=csv,noheader,nounits || echo DS_NO_APPS)")
    if path:
        read = ('type "' + path.replace("/", "\\") + '"' if path[0] != "/"
                else 'head -c 65536 "' + path + '"')
        command += " && echo DS_PROGRESS && " + read
    return [*args, alias, command]


def _query(command):
    # Never touch a user process. The timer only owns our local, short-lived SSH client.
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW | subprocess.IDLE_PRIORITY_CLASS) as client:
        timeout = threading.Timer(12, client.kill)
        timeout.daemon = True
        timeout.start()
        try:
            data = client.stdout.read(MAX_OUTPUT + 1)
            if len(data) > MAX_OUTPUT:
                client.kill()
                raise ValueError("Remote output too large")
            code = client.wait()
            if code and (code == 255 or timeout.finished.is_set() or b"DS_PROGRESS" not in data):
                raise OSError("SSH query unavailable")
            return data
        finally:
            timeout.cancel()


class SshReader:
    """One local SSH client per fast source. The remote side only works on request.

    Each request uses the same validated command as a single read. Do not stream
    a remote timer: closing the desktop must also stop the remote samples.
    """
    def __init__(self):
        self.client = None
        self.windows = None
        self.closed = threading.Event()
        self.fallback = False

    def close(self):
        self.closed.set()
        self._disconnect()

    def _disconnect(self):
        client, self.client = self.client, None
        if client is not None and client.poll() is None:
            try:
                client.kill()
            except OSError:
                pass

    def query(self, source):
        value = source["value"]
        args = ssh_command(value, source.get("config"))
        _, path = ssh_fields(value)
        if self.closed.is_set():
            raise OSError("Reader closed")
        if self.fallback:
            return _query(args)
        if self.windows is None:
            if path:
                self.windows = not path.startswith("/")
            else:
                # Learn the command interpreter as part of the initial sample.
                # Never infer the remote OS from the local machine or the alias.
                probe = _query([*args[:-1], "echo DS_PLATFORM_%OS% && " + args[-1]])
                self.windows = b"DS_PLATFORM_Windows_NT" in probe
                if not self.windows and b"DS_PLATFORM_%OS%" not in probe:
                    self.fallback = True
                return probe
        if self.windows and not path.isascii():
            # A redirected cmd.exe stream may use a legacy code page.
            return _query(args)
        client = self.client
        if client is None or client.poll() is not None:
            shell = "cmd.exe /D /Q" if self.windows else "sh -s"
            client = subprocess.Popen([*args[:-1], shell], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW |
                                      subprocess.IDLE_PRIORITY_CLASS)
            self.client = client
        if self.closed.is_set():
            self._disconnect()
            raise OSError("Reader closed")
        tag = "DS_" + uuid.uuid4().hex
        begin, end = tag + "_BEGIN", tag + "_END"
        request = (f"echo {begin} & {args[-1]} & echo. & echo {end}\r\n" if self.windows else
                   f"echo {begin}; {args[-1]}; echo; echo {end}\n")
        alarm = threading.Timer(12, client.kill)
        alarm.daemon = True
        alarm.start()
        try:
            client.stdin.write(request.encode("utf-8"))
            client.stdin.flush()
            return self._frame(client.stdout, begin.encode(), end.encode())
        except (OSError, ValueError):
            # Some SSH servers do not permit a command stream. Retry only
            # after normal backoff, with the compatible single-read command.
            self.fallback = True
            self._disconnect()
            raise
        finally:
            alarm.cancel()

    @staticmethod
    def _frame(stream, begin, end):
        remaining, body = MAX_OUTPUT, None
        while remaining:
            line = stream.readline(remaining + 1)
            if not line or len(line) > remaining:
                break
            remaining -= len(line)
            # A Windows command prompt can precede the opening marker.
            if body is None:
                if line.rstrip().endswith(begin):
                    body = bytearray()
            elif line.strip() == end:
                return bytes(body)
            else:
                body.extend(line)
        raise OSError("No complete SSH sample")


def _quantity(value, divisor=1):
    try:
        value = float(value) / divisor
        return round(value, 3) if number(value) else None
    except ValueError:
        return None


def remote_rows(data, now):
    from experiment_probe import classify_gpu_process, parse_progress
    metrics, marker, raw = data.partition(b"DS_PROGRESS")
    gpus, jobs, seen = [], [], set()
    for row in csv.reader(metrics.decode("utf-8", "replace").splitlines(), skipinitialspace=True):
        if len(row) == 6 and len(gpus) < 16:
            gpu = dict(name=text(row[0], "GPU"))
            for key, cell in zip(("usage", "temp", "power", "free", "total"), row[1:]):
                value = _quantity(cell, 1024 if key in ("free", "total") else 1)
                if value is not None:
                    gpu[key] = value
            if len(gpu) > 1:
                gpus.append(gpu)
        elif len(row) == 2 and row[0].isdigit() and row[0] not in seen and len(jobs) < MAX_JOBS:
            seen.add(row[0])
            name = re.split(r"[/\\]", row[1])[-1].strip()
            label = classify_gpu_process(name)
            if label:
                jobs.append(dict(id="gpu-" + row[0], name=label[0], kind=label[1], state="running"))
    incomplete = b"DS_NO_APPS" in metrics
    if incomplete:
        jobs.append(dict(id="gpu-unavailable", name="GPU", kind="unknown", state="error"))
    if marker:
        raw = raw.lstrip(b" \r\n")
        codec = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        record = parse_progress(raw.decode(codec, errors="replace"), now)
        if record and record.get("state") not in ("completed", "failed") and now - record.get("updated", now) > 900:
            record = {"state": "stale"}
        if not record:
            record = {"state": "error"}
        jobs.insert(0, dict({"kind": "unknown", "name": "Progress", "state": "unknown"},
                            **record, id="progress"))
    if not gpus and not any(j["state"] not in ("stale", "error") for j in jobs):
        raise OSError("No readable GPU or task data")
    return gpus, jobs[:MAX_JOBS]


def read_source(source, now, *, session=None):
    kind = source["type"]
    if kind == "local":
        from experiment_probe import scan_jobs
        return dict(status="ready", jobs=scan_jobs(now)[:MAX_JOBS], updated=now)
    if kind == "ssh":
        output = (session.query(source) if session is not None else
                  _query(ssh_command(source["value"], source.get("config"))))
        now = time.time()
        if ssh_fields(source["value"])[1] and b"DS_PROGRESS" not in output:
            output += b"\nDS_PROGRESS\n"
        gpus, jobs = remote_rows(output, now)
        return dict(status="ready", jobs=jobs, gpus=gpus, updated=now)
    path = Path(source["value"])
    if kind == "snapshot":
        obj = read_json(path)
        if (obj.get("schema") != SCHEMA or not number(obj.get("updated"))
                or not all(isinstance(obj.get(k), list) for k in ("gpus", "jobs"))):
            raise ValueError("Invalid snapshot")
        if not -60 <= now - obj["updated"] <= 90:
            return dict(status="stale", gpus=[], jobs=[], updated=obj["updated"])
        clean = snapshot(obj["updated"], obj["gpus"], obj["jobs"])
        return dict(status="ready", jobs=clean["jobs"], gpus=clean["gpus"], updated=clean["updated"])
    from experiment_probe import read_progress
    record = read_progress(path, now)
    if not record:
        raise ValueError("No readable progress")
    updated = record.get("updated", now)
    if now - updated > 900 and record.get("state") not in ("completed", "failed"):
        return dict(status="stale", jobs=[], updated=updated)
    job = dict({"kind": "unknown", "name": "Progress", "state": "unknown"}, **record, id="progress")
    return dict(status="ready", jobs=[job], updated=updated)
