"""Bounded background observers for the local machine and explicitly configured peers."""
import os
import threading
import time
import uuid
from pathlib import Path

from experiment_sources import (MAX_HOSTS, SshReader, gpu_rows, number, read_source, save_snapshot,
                                snapshot, ssh_fields)
from incidents import read_json, write_json

SWITCHES = ("enabled", "notify", "reduce")
INTERVAL = {"local": 6, "ssh": 30, "snapshot": 10, "log": 6, "share": 10}
INTERVALS = (0, 1, 2, 5, 10, 30, 60)
TIMER_SLOP = 0.075
TERMINAL = ("completed", "failed", "ended")


def file_key(path):
    return os.path.normcase(os.path.normpath(path)) if path else ""


def valid_interval(value):
    return type(value) is int and value in INTERVALS


def display_alias(value):
    if not isinstance(value, str):
        return None
    name = value.strip()
    return name if len(name) <= 32 and name.isprintable() else None


def source_record(kind, value, config="", identifier=None):
    if kind not in ("ssh", "snapshot", "log") or not isinstance(value, str) or not value.strip():
        raise ValueError("Unsupported source")
    if identifier is None:
        identifier = uuid.uuid4().hex
    if (not isinstance(identifier, str) or len(identifier) != 32
            or not all(c in "abcdef0123456789" for c in identifier)):
        raise ValueError("Invalid identifier")
    record = dict(type=kind, id=identifier, value=value, alias="")
    if kind == "ssh":
        alias, _ = ssh_fields(value)
        if config and (not isinstance(config, str) or not Path(config).is_absolute()
                       or Path(config).drive.startswith("\\\\")):
            raise ValueError("Invalid OpenSSH file")
        record.update(config=config or "", name=alias)
    else:
        path = Path(value)
        if not path.is_absolute() or path.suffix.lower() not in (".json", ".jsonl", ".log", ".txt", ".ndjson"):
            raise ValueError("Invalid input file")
        record.update(name=path.stem[:72])
    return record


def preferences(raw):
    result = {k: raw.get(k) if isinstance(raw.get(k), bool) else True for k in SWITCHES}
    result.update(sources=[], sharePath="")
    result["interval"] = raw["interval"] if valid_interval(raw.get("interval")) else 0
    result["localAlias"] = display_alias(raw.get("localAlias")) or ""
    share = raw.get("sharePath")
    if isinstance(share, str) and Path(share).is_absolute() and share.lower().endswith(".json"):
        result["sharePath"] = share
    ids = set()
    for source in raw.get("sources")[:MAX_HOSTS] if isinstance(raw.get("sources"), list) else ():
        try:
            row = source_record(source["type"], source["value"], source.get("config"), source["id"])
            row["alias"] = display_alias(source.get("alias")) or ""
            if row["id"] not in ids:
                result["sources"].append(row)
                ids.add(row["id"])
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    return result


class Reader:
    """One outstanding read per source. Even a lost network share cannot block Qt or exit."""
    def __init__(self, interval=0, completed=None):
        self.interval = interval
        self.completed = completed
        self.session = None
        self.launched = None
        self.next_due = 0
        self.thread = None
        self.failures = 0
        self.result = None
        self.generation = 0
        self.cancelled = threading.Event()

    def disconnect(self):
        if self.session is not None:
            self.session.close()
            self.session = None

    def close(self):
        self.cancelled.set()
        self.disconnect()

    def reschedule(self, interval):
        self.interval = interval
        if not self.failures:
            self.next_due = 0
        if interval not in (1, 2, 5) and not (self.thread and self.thread.is_alive()):
            self.disconnect()

    def _run(self, source, now, payload, session):
        try:
            if source["type"] == "share":
                save_snapshot(source["value"], payload, self.cancelled)
                self.result = {"status": "ready"}
            else:
                self.result = (read_source(source, now, session=session) if session is not None
                               else read_source(source, now))
        except (OSError, ValueError, TypeError, RuntimeError, AttributeError, OverflowError, MemoryError,
                RecursionError, KeyError):
            self.result = {"status": "offline" if source["type"] == "ssh" else "error"}
        except Exception:
            # A provider or malformed external data must not stop the other observers.
            self.result = {"status": "error"}
        finally:
            if self.completed and not self.cancelled.is_set():
                try:
                    self.completed()
                except RuntimeError:
                    pass  # Qt may already have destroyed the receiver on exit.

    def take(self, source, tick, generation):
        # A queued signal may reach Qt just before the worker actually exits.
        # Only the owner drains results. Never block the GUI waiting for a worker.
        result = self.result
        if result is None:
            return None
        self.result = None
        if self.interval not in (1, 2, 5):
            self.disconnect()
        if self.generation != generation or self.cancelled.is_set():
            return None
        self.failures = min(4, self.failures + 1) if result["status"] in ("error", "offline") else 0
        if self.failures:
            if self.session is not None and not self.session.fallback:
                self.disconnect()
            baseline = max(self.interval, INTERVAL[source["type"]])
            self.next_due = tick + min(300, baseline * 2 ** self.failures)
        return result

    def poll(self, source, now, tick, generation, payload=None):
        if self.cancelled.is_set():
            return None
        running = self.thread is not None and self.thread.is_alive()
        ready = self.take(source, tick, generation)
        if running:
            if not ready and self.generation == generation and tick - self.launched > 20 and not self.warned:
                self.warned = True
                return {"status": "offline"}
            return ready
        if tick + TIMER_SLOP >= self.next_due:
            # Keep the planned phase through ordinary Qt jitter. If a query
            # missed an entire beat, start one fresh read and skip the backlog.
            period = self.interval or INTERVAL[source["type"]]
            anchor = self.next_due if abs(tick - self.next_due) <= TIMER_SLOP else tick
            self.next_due = anchor + period
            self.generation, self.launched, self.warned = generation, tick, False
            if source["type"] == "ssh" and period <= 5:
                if self.session is None:
                    self.session = SshReader()
            else:
                self.disconnect()
            self.thread = threading.Thread(target=self._run, args=(source, now, payload, self.session),
                                           name="experiment-" + source["type"], daemon=True)
            self.thread.start()
        return ready


class ExperimentMonitor:
    def __init__(self, directory, completed=None):
        self.completed = completed
        self.path = Path(directory) / "experiments.json"
        self.options = preferences(read_json(self.path))
        self.readers, self.rows, self.recent, self.missing = {}, {}, {}, {}
        self.generation = 0
        self.paused = None
        self.busy = False
        self.error = ""
        self.share_failed = False
        self.public_ids = {}
        self.last_refresh = -100
        self.previous_tick = None
        self.last_shared = None

    def persist(self, opts):
        try:
            write_json(self.path, opts)
        except (ValueError, OSError):
            self.error = "save"
            return False
        self.options = opts
        self.error = ""
        self.share_failed = False
        return True

    def set_interval(self, seconds):
        if not valid_interval(seconds):
            return False
        if seconds == self.options["interval"]:
            return True
        if not self.persist(self.options | {"interval": seconds}):
            return False
        for reader in self.readers.values():
            reader.reschedule(seconds)
        return True

    def rename(self, identifier, value):
        name = display_alias(value)
        if name is None:
            self.error = "name"
            return False
        if identifier == "local":
            return self.persist(self.options | {"localAlias": name})
        if not any(s["id"] == identifier for s in self.options["sources"]):
            return False
        sources = [s | {"alias": name} if s["id"] == identifier else s for s in self.options["sources"]]
        return self.persist(self.options | {"sources": sources})

    def set_option(self, key, value):
        if key not in SWITCHES or type(value) is not bool:
            return False
        if not self.persist(self.options | {key: value}):
            return False
        if key == "enabled":
            self.reset()
        if not value and key == "reduce":
            self.busy = False
        return True

    def add(self, kind, value, config=""):
        opts = self.options
        try:
            if kind == "share":
                path = Path(value)
                if not path.is_absolute() or path.suffix.lower() != ".json" or path.parent == self.path.parent:
                    raise ValueError
                if any(file_key(s['value']) == file_key(value) for s in opts["sources"]):
                    raise ValueError
                if self.persist(opts | {"sharePath": value}):
                    self.stop_sharing()
                    return True
                return False
            item = source_record(kind, value, config)
            if len(opts["sources"]) >= MAX_HOSTS:
                self.error = "limit"
                return False
            if file_key(value) == file_key(opts["sharePath"]) or any(
                    s["type"] == kind and (s["value"] == value if kind == "ssh" else
                                            file_key(s["value"]) == file_key(value))
                    and file_key(s.get("config")) == file_key(item.get("config")) for s in opts["sources"]):
                self.error = "duplicate"
                return False
            return self.persist(opts | {"sources": [*opts["sources"], item]})
        except (ValueError, TypeError):
            self.error = "invalid"
            return False

    def stop_sharing(self):
        reader = self.readers.pop("share", None)
        if reader:
            reader.close()
        self.last_shared = None
        self.public_ids.clear()

    def remove(self, identifier):
        if identifier == "share":
            opts = self.options | {"sharePath": ""}
        else:
            sources = [s for s in self.options["sources"] if s["id"] != identifier]
            if len(sources) == len(self.options["sources"]):
                return False
            opts = self.options | {"sources": sources}
        if not self.persist(opts):
            return False
        if identifier == "share":
            self.stop_sharing()
        elif identifier in self.readers:
            self.readers[identifier].close()
        for table in (self.readers, self.rows, self.recent, self.missing):
            table.pop(identifier, None)
        return True

    def refresh(self):
        tick = time.monotonic()
        if tick - self.last_refresh >= 3:
            for reader in self.readers.values():
                reader.next_due = 0
            self.last_refresh = tick
            return True
        return False

    def close(self):
        for reader in self.readers.values():
            reader.close()
        self.readers.clear()

    def reset(self):
        self.generation += 1
        self.stop_sharing()
        self.rows.clear()
        self.recent.clear()
        self.missing.clear()
        self.busy = False
        for reader in self.readers.values():
            reader.disconnect()
            reader.failures = 0
            reader.next_due = 0

    def sources(self):
        return [dict(id="local", type="local", name="", alias=self.options["localAlias"]),
                *self.options["sources"]]

    def accept(self, source, row, now):
        """Only transitions from a known live job can notify. Offline never means failed."""
        uid = source["id"]
        old = self.rows.get(uid, {})
        self.rows[uid] = row
        notices = []
        if row["status"] != "ready" or old.get("status") != "ready":
            self.missing.pop(uid, None)
            self.recent.pop(uid, None)
            return notices
        previous = {j["id"]: j for j in old["jobs"] if j["state"] == "running"}
        current = {j["id"]: j for j in row["jobs"]}
        pending = self.missing.get(uid, {})
        if "gpu-unavailable" in current:
            previous = {k: v for k, v in previous.items() if not k.startswith("gpu-")}
            pending = {k: v for k, v in pending.items() if not k.startswith("gpu-")}
        recent = self.recent.setdefault(uid, {})
        for key in current:
            recent.pop(key, None)
        for key, job in (pending | previous).items():
            if key in current:
                state = current[key]["state"]
                if state not in TERMINAL:
                    continue
            elif key in pending:
                state = "ended"
                recent[key] = (now, {k: v for k, v in job.items() if k != "eta"} | {"state": state})
            else:
                continue
            if self.options["notify"]:
                notices.append((source.get("alias") or source["name"], job["name"], state))
        self.missing[uid] = {k: v for k, v in previous.items() if k not in current}
        self.recent[uid] = {k: v for k, v in recent.items() if now - v[0] < 180}
        return notices

    def tick(self, data, protected, now, tick, *, collect_only=False):
        paused = protected or not self.options["enabled"]
        if self.paused != paused or (self.previous_tick is not None and not 0 <= tick-self.previous_tick <= 8):
            self.reset()
            self.paused = paused
        self.previous_tick = tick
        if paused:
            return []
        notices = []
        interval = self.options["interval"]
        for source in self.sources():
            uid = source["id"]
            if uid not in self.readers:
                if collect_only:
                    continue
                self.readers[uid] = Reader(interval, self.completed)
            reader = self.readers[uid]
            ready = (reader.take(source, tick, self.generation) if collect_only else
                     reader.poll(source, now, tick, self.generation))
            if ready:
                notices += self.accept(source, ready, now)
        local = self.rows.setdefault("local", dict(status="waiting", jobs=[]))
        stamp = data.get("time")
        live = number(stamp) and 0 <= now-stamp <= 12
        local["gpus"] = gpu_rows(data) if live else []
        if live:
            local["updated"] = stamp
        self.busy = self.options["reduce"] and any(
            row.get("status") == "ready" and any(j["state"] == "running" for j in row.get("jobs", []))
            for row in self.rows.values())
        if self.options["sharePath"] and live and local.get("status") == "ready" and not collect_only:
            if "share" not in self.readers:
                self.readers["share"] = Reader(interval)
            reader = self.readers["share"]
            target = dict(type="share", value=self.options["sharePath"])
            completed = reader.take(target, tick, self.generation)
            if completed:
                self.share_failed = completed["status"] != "ready"
            if ((stamp == self.last_shared and not self.share_failed) or
                    tick + TIMER_SLOP < reader.next_due):
                return notices
            self.public_ids = {j["id"]: self.public_ids.get(j["id"]) or uuid.uuid4().hex
                               for j in local["jobs"]}
            status = reader.poll(target, now, tick,
                                 self.generation, snapshot(stamp, local["gpus"], local["jobs"], export=True,
                                                           identifiers=self.public_ids))
            if reader.launched == tick:
                self.last_shared = stamp
            if status:
                self.share_failed = status["status"] != "ready"
        return notices

    def view(self, en, protected):
        now = time.time()
        hosts = []
        for source in self.sources():
            uid = source["id"]
            row = self.rows.get(uid, {})
            status = "paused" if protected or not self.options["enabled"] else row.get("status", "waiting")
            ready = status == "ready"
            jobs = []
            if ready:
                for job in row.get("jobs", []):
                    job = dict(job)
                    if number(job.get("started")) and job["state"] == "running":
                        job["elapsed"] = max(0, now - job["started"])
                    if job.get("name") == "Progress":
                        job["name"] = "Progress" if en else "任务进度"
                    jobs.append(job)
                jobs.extend(j for _, j in self.recent.get(uid, {}).values())
            default = source["name"] or ("This PC" if en else "本机")
            alias = source.get("alias", "")
            hosts.append(dict(id=uid, type=source["type"], name=alias or default, alias=alias,
                              defaultName=default,
                              status=status, updated=row.get("updated"), jobs=jobs,
                              gpus=row.get("gpus", []) if status in ("ready", "waiting") else []))
        reason = self.error or ("share" if self.share_failed else "")
        messages = {"save": ("Could not save preferences.", "无法保存设置。"),
                    "name": ("Use up to 32 printable characters.", "显示名称最多 32 个可显示字符。"),
                    "limit": ("Up to eight sources.", "最多添加八个来源。"),
                    "invalid": ("Check the alias or file path.", "请检查主机别名或文件路径。"),
                    "duplicate": ("Source already exists.", "该来源已添加。"),
                    "share": ("Choose a new, writable JSON file.", "请选择一个新的、可写入的 JSON 文件。")}
        return dict(hosts=hosts, protected=protected, reduced=self.busy and not protected,
                    interval=self.options["interval"],
                    sharing=bool(self.options["sharePath"]), sharePath=self.options["sharePath"],
                    error=messages[reason][0 if en else 1] if reason else "",
                    **{k: self.options[k] for k in SWITCHES})

    def summary(self):
        hosts = []
        for source in self.sources():
            row = self.rows.get(source["id"], {})
            states = [j.get("state") for j in row.get("jobs", ())]
            hosts.append(dict(type=source["type"], status="paused" if self.paused else row.get("status", "waiting"),
                              interval=self.options["interval"] or INTERVAL[source["type"]],
                              gpus=len(row.get("gpus", ())), active=states.count("running"),
                              completed=states.count("completed"), failed=states.count("failed"),
                              unavailable=states.count("error") + states.count("stale")))
        return dict(enabled=self.options["enabled"], reduced=self.busy, notify=self.options["notify"],
                    sharing=bool(self.options["sharePath"]), interval=self.options["interval"], hosts=hosts)
