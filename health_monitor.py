"""Desktop alert policy. Heavy diagnostics are never collected on the Qt thread."""

import logging
import math
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from incidents import KEYS, Recorder, event_detail, list_events, read_json, write_json

# Default, allowed range, clear margin. These are user preferences, not hardware limits.
RULES = {
    "ram": (3, 0.5, 32, 0.5), "commit": (4, 1, 64, 0.5), "vram": (95, 50, 100, 3),
    "cpu": (95, 50, 110, 3), "gpu": (87, 50, 110, 3),
}
SWITCHES = ("enabled", "adaptive", "notify", "processes")
DWELL = 5
COOLDOWN = 300


def _number(value):
    return type(value) in (float, int) and -1e6 < value < 1e6 and math.isfinite(value)


def _valid(key, value):
    if key in SWITCHES or key.startswith("rule.") and key[5:] in RULES:
        return type(value) is bool
    if key.startswith("limit.") and key[6:] in RULES and _number(value):
        _, lo, hi, _ = RULES[key[6:]]
        return lo <= value <= hi
    return False


def options_from(raw):
    settings = dict.fromkeys(SWITCHES, True)
    settings.update({"rule." + k: True for k in KEYS})
    settings.update({"limit." + k: v[0] for k, v in RULES.items()})
    for key in settings:
        if key in raw and _valid(key, raw[key]):
            settings[key] = raw[key]
    return settings


class Alarm:
    """Require a sustained violation, a separate reset threshold and a per-rule cooldown."""

    def __init__(self):
        self.since = {}
        self.active = set()
        self.notified = {}
        self.last = None

    def check(self, options, readings, now, sample_times=None):
        if self.last is not None and not 0 <= now - self.last <= 2.5:
            self.since.clear()
            self.active.clear()
        self.last = now
        raised = []
        for key in KEYS:
            value = readings.get(key)
            if not options["enabled"] or not options["rule." + key] or not _number(value):
                self.since.pop(key, None)
                self.active.discard(key)
                continue
            difference = value - options["limit." + key]
            if key in ("ram", "commit"):
                difference = -difference
            if difference < 0:
                self.since.pop(key, None)
                if difference <= -RULES[key][3]:
                    self.active.discard(key)
                continue
            # Holding one hot sensor reading over several timer ticks is not
            # evidence that it remained hot. Wait for a confirming sample.
            observed = (sample_times or {}).get(key, now)
            if key in self.active or observed - self.since.setdefault(key, now) < DWELL:
                continue
            self.active.add(key)
            if now - self.notified.get(key, -math.inf) >= COOLDOWN:
                raised.append(key)
                self.notified[key] = now
        return raised


class HealthMonitor:
    def __init__(self, directory, changed):
        self.directory = directory
        self.path = directory / "protection.json"
        self.options = options_from(read_json(self.path))
        self.changed = changed
        self.alarm = Alarm()
        self.protected = self.supervised = self.watchdog = False
        self.level = "unknown"
        self.readings = dict.fromkeys(KEYS)
        self.points = deque(maxlen=36)
        self.writer = Recorder(directory)
        self.pool = None
        self.pending = None
        self.last_write = -math.inf
        self.last_notice = -math.inf
        self.last_sample = None
        self.failed = False

    def set_option(self, name, value):
        if not _valid(name, value):
            return False
        updated = self.options | {name: value}
        try:
            write_json(self.path, updated)
        except OSError:
            return False
        self.options = updated
        if name.startswith(("rule.", "limit.")) or name == "enabled":
            self.alarm.since.clear()
            self.alarm.active.clear()
        if name == "processes" and not value and self.points:
            self._schedule([], force=True)
        return True

    def sources(self):
        if not self.options["enabled"]:
            return frozenset()
        return frozenset("cpu" if k == "cpu" else "gpu" for k in ("cpu", "gpu", "vram")
                         if self.options["rule." + k])

    def state(self, mode, interval):
        return dict(**{k: self.options[k] for k in SWITCHES},
                    level=self.level, protected=self.protected, supervised=self.supervised,
                    watchdog=self.watchdog, mode="low_memory" if self.protected else mode,
                    interval=5 if self.protected else interval, active=sorted(self.alarm.active),
                    limits={k: self.options["limit." + k] for k in KEYS},
                    enabledRules={k: self.options["rule." + k] for k in KEYS},
                    readings=dict(self.readings), writeError=self.failed)

    def events(self):
        return list_events(self.directory)

    def detail(self, event_id):
        return event_detail(self.directory, event_id, list(self.points))

    def _write(self, points, include, pressured, events):
        try:
            self.writer.write(points, include, pressured, events)
            self.failed = False
            if events:
                self.changed()
        except (OSError, ValueError, TypeError, RuntimeError, MemoryError):
            if not self.failed:
                logging.warning("Could not update local incident history", exc_info=True)
            self.failed = True

    def _schedule(self, events, force=False):
        if not force and not events and self.pending is not None and not self.pending.done():
            return
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="health-journal")
        self.pending = self.pool.submit(self._write, list(self.points), self.options["processes"],
                                        self.protected, events)

    def update(self, memory, protected, data, now, wall, *, hibernate=False):
        """Run at the 1 Hz guard cadence independently of display and sensor sampling."""
        self.level = memory.level if memory else "unknown"
        values = dict.fromkeys(KEYS)
        if memory is not None:
            values.update(ram=round(memory.available_mb / 1024, 3),
                          commit=round(memory.commit_free_mb / 1024, 3))
        sample_time = data.get("time")
        observations = {}
        if _number_time(sample_time) and 0 <= wall - sample_time <= 6 and not protected:
            for key, metric in (("cpu", "cpu_temp"), ("gpu", "gpu_temp"), ("vram", "vram_percent")):
                value = data.get(metric)
                stamp = (data.get("metric_timestamps") or {}).get(metric, sample_time)
                if _number(value) and _number_time(stamp) and 0 <= wall - stamp <= 6:
                    values[key] = round(value, 2)
                    observations[key] = now - (wall - stamp)
        self.readings = values
        self.points.append(dict(time=wall, **values))
        raised = self.alarm.check(self.options, values, now, observations)
        events = []
        entering = protected and not self.protected
        self.protected = protected
        reason = []
        if memory:
            if memory.available_mb < 1536:
                reason.append("ram")
            if memory.commit_free_mb < 2048:
                reason.append("commit")
        if entering:
            events.append(("pressure", reason))
        elif not protected and self.last_sample is True:
            events.append(("recovered", []))
        self.last_sample = protected
        if raised:
            events.append(("alert", raised))
        if hibernate:
            events.append(("hibernate", reason))
        if events or not protected and now - self.last_write >= 5:
            self._schedule(events)
            self.last_write = now
        if (raised and self.options["notify"] and now - self.last_notice >= 5
                and not hibernate and self.level != "critical"):
            self.last_notice = now
            return raised
        return []

    def close(self):
        if self.pool:
            self.pool.shutdown(wait=True)
            self.pool = None


def _number_time(value):
    return type(value) in (float, int) and 0 < value < 1e12
