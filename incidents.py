"""Bounded local event history shared by the desktop and its Qt-free supervisor."""

import json
import math
import re
import time
import uuid
from pathlib import Path

KINDS = ("alert", "pressure", "hibernate", "recovered", "hang", "crash", "restarted", "retry_limit")
KEYS = ("ram", "commit", "vram", "cpu", "gpu")
MAX_EVENTS = 64
WINDOW = 30
_ID = re.compile(r"\d{13}-[0-9a-f]{12}")
TAIL = "health-tail.json"


def read_json(path):
    try:
        with path.open("rb") as stream:
            blob = stream.read(65537)
        if len(blob) <= 65536:
            value = json.loads(blob)
            if isinstance(value, dict):
                return value
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def write_json(path, value):
    """Flush a complete replacement alongside the old file, never truncate a live record."""
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("x", encoding="utf8") as output:
            json.dump(value, output, allow_nan=False, separators=(",", ":"))
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _number(n):
    return type(n) in (int, float) and -1e12 < n < 1e12 and math.isfinite(n)


def _files(directory):
    root = Path(directory) / "incidents"
    try:
        return sorted((p for p in root.glob("*.json") if _ID.fullmatch(p.stem)), reverse=True)
    except OSError:
        return []


def _points(rows, stamp):
    result = {}
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not _number(row.get("time")):
            continue
        delta = round(row["time"] - stamp)
        if abs(delta) <= WINDOW:
            result[delta] = {"time": row["time"], **{
                k: row[k] if _number(row.get(k)) else None for k in KEYS
            }}
    return [result[k] for k in sorted(result)]


def _processes(rows):
    result = []
    if isinstance(rows, list):
        for row in rows[:3]:
            if not isinstance(row, dict) or not _number(row.get("mb")) or not isinstance(row.get("name"), str):
                continue
            name = re.split(r"[/\\]", row["name"])[-1][:80]
            if name and row["mb"] >= 0:
                result.append(dict(name=name, mb=round(row["mb"])))
    return result


def record_event(directory, kind, **details):
    """Best effort only. An inaccessible disk must not prevent a worker restart."""
    if kind not in KINDS:
        return None
    try:
        directory = Path(directory)
        stamp = details.get("time", time.time())
        # The watchdog needs more than a full replay window to establish a
        # stall. Use its last responsive observation as the estimated onset.
        seconds = details.get("seconds")
        if kind == "hang" and _number(seconds) and 0 < seconds <= 3600:
            stamp -= seconds
        event_id = f"{int(stamp * 1000):013d}-{uuid.uuid4().hex[:12]}"
        if not _ID.fullmatch(event_id):
            return None
        tail = details.get("tail")
        if not isinstance(tail, dict):
            tail = read_json(directory / TAIL)
        points = _points(tail.get("points"), stamp)
        keys = [key for key in KEYS if key in details.get("keys", ())]
        code = details.get("code")
        captured = tail.get("captured")
        recent = _number(captured) and 0 <= stamp - captured <= WINDOW
        processes = _processes(tail.get("processes")) if recent else []
        value = dict(id=event_id, kind=kind, keys=keys, time=stamp, points=points,
                     processes=processes, code=code if type(code) is int else None)
        write_json(directory / "incidents" / (event_id + ".json"), value)
        for old in _files(directory)[MAX_EVENTS:]:
            old.unlink(missing_ok=True)
        return event_id
    except (OSError, ValueError, TypeError, MemoryError, OverflowError):
        return None


def list_events(directory):
    events = []
    for path in _files(directory)[:MAX_EVENTS]:
        data = read_json(path)
        if data.get("kind") not in KINDS or not _number(data.get("time")):
            continue
        keys = data.get("keys")
        events.append(dict(id=path.stem, time=data["time"], kind=data["kind"],
                           keys=[k for k in KEYS if isinstance(keys, list) and k in keys]))
    return events


def event_detail(directory, event_id, current=None):
    if not isinstance(event_id, str) or not _ID.fullmatch(event_id):
        return {}
    data = read_json(Path(directory) / "incidents" / (event_id + ".json"))
    if not _number(data.get("time")) or data.get("kind") not in KINDS:
        return {}
    stamp = data["time"]
    rows = _points(data.get("points"), stamp)
    points = _points(rows + (current or []), stamp)
    return dict(processes=_processes(data.get("processes")),
                points=[dict(offset=round(row["time"] - stamp), **{k: row[k] for k in KEYS})
                        for row in points], code=data.get("code") if type(data.get("code")) is int else None)


class Recorder:
    """Only the background writer touches disk or takes native process snapshots."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.captured = 0
        self.processes = []
        self.pending = None
        self.startup_check = None

    def _snapshot(self, now, include, pressured):
        if not include:
            self.processes, self.captured = [], 0
        elif not pressured and not 0 <= now - self.captured < 10:
            try:
                from process_snapshot import WindowsProcessSnapshot

                # Discard the transient native buffer. No command lines, tokens or executable paths.
                rows = WindowsProcessSnapshot(private=True).read()["rows"]
                top = sorted(rows, key=lambda row: row["private_bytes"], reverse=True)[:3]
                self.processes = [dict(name=r["name"], mb=round(r["private_bytes"] / 1048576))
                                  for r in top if r["private_bytes"] > 0]
                self.captured = now
            except (OSError, MemoryError, AttributeError):
                self.processes, self.captured = [], 0

    def write(self, points, include, pressured, events):
        now = points[-1]["time"]
        self._snapshot(now, include, pressured)
        tail = dict(points=points, captured=self.captured, processes=self.processes)
        # The supervisor can report a restart just after our first write.
        if self.pending is None or (self.startup_check and now >= self.startup_check):
            self.startup_check = now + 10 if self.pending is None else None
            self.pending = [e for e in list_events(self.directory) if 0 <= now - e["time"] <= WINDOW]
        pending = []
        for event in self.pending:
            path = self.directory / "incidents" / (event["id"] + ".json")
            data = read_json(path)
            if data.get("time") != event["time"]:
                continue
            stamp = event["time"]
            data["points"] = _points(_points(data.get("points"), stamp) + points, stamp)
            try:
                write_json(path, data)
            except OSError:
                pass
            if now - stamp < WINDOW:
                pending.append(event)
        self.pending = pending
        for kind, keys in events:
            event_id = record_event(self.directory, kind, time=now, keys=keys, tail=tail)
            if event_id:
                self.pending.append(dict(id=event_id, time=now))
        # Keep recent context for a sudden native crash, independently of the heavy history database.
        write_json(self.directory / TAIL, tail)
