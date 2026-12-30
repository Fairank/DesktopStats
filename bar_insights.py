"""Shared app-bar readouts. No request bodies, transcripts or credential files."""
import contextlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import time

from PySide6.QtCore import QObject, Property, QTimer, Qt, Signal, Slot

from codex_activity import installed_icon, job_key, local_status, project, retry_until, support_text

_HOMES = (".codex", ".codex-account2")


def _number(value, unit="W", digits=1):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        return "—"
    return f"{value:.{digits}f} {unit}"


def power_text(data, en=False):
    label = lambda zh, english: english if en else zh
    adapter = _number(data.get("dc_input_watts"))
    ac_in = _number(data.get("adapter_input_watts"))
    output = _number(data.get("adapter_output_watts"))
    system = _number(data.get("system_power"))
    voltage = _number(data.get("voltage"), "V", 2)
    online = data.get("power_online")
    supply = ("AC" if online is True else "BAT" if online is False else "PWR")
    charge = _number(data.get("battery_charge_watts"))
    drain = _number(data.get("battery_discharge_watts"))
    detail = [label("外接电源", "AC connected") if online is True else
              label("电池供电", "On battery") if online is False else label("供电状态未知", "Supply unknown")]
    if adapter == "—":
        detail.append(label("DC Power In   —   无独立读数", "DC Power In   —   unavailable"))
    else:
        detail.append("DC IN   " + adapter)
    detail += [label("充电器输入", "Charger in") + "   " + ac_in,
               label("适配器输出", "Adapter out") + "   " + output,
               label("整机", "System") + "   " + system,
               "CPU   " + _number(data.get("cpu_power")) + "     GPU   " + _number(data.get("gpu_power")),
               label("电池电压", "Battery") + "   " + voltage,
               label("充电", "Charge") + "   " + charge + "     " + label("放电", "Drain") + "   " + drain,
               label("剩余电量", "Remaining") + "   " + _number(data.get("battery_percent"), "%", 0)
               + "   ·   " + _number(data.get("battery_remaining_wh"), "Wh")]
    primary = supply + "  " + voltage if voltage != "—" else supply
    if system != "—":
        primary = label("整机 ", "SYS ") + system
    if charge not in ("—", "0.0 W"):
        primary = label("充电 ", "INTO BAT ") + charge
    elif drain not in ("—", "0.0 W"):
        primary = label("放电 ", "FROM BAT ") + drain
    if adapter != "—":
        primary = "DC IN  " + adapter
    return dict(text=primary, tip="\n".join(detail))


def account_status(home, stop):
    # Codex itself resolves the logged-in account. No access to auth files.
    executable = Path(os.environ["LOCALAPPDATA"]) / "Programs/OpenAI/Codex/bin/codex.exe"
    if not executable.is_absolute() or not executable.is_file() or stop.is_set():
        return {}
    env = dict(os.environ, CODEX_HOME=str(home))
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_THREAD_ID", "CODEX_TURN_ID"):
        env.pop(name, None)
    p = subprocess.Popen([str(executable), "app-server", "--stdio"], cwd=home.parent,
                         env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    def request(method, params, seq=0):
        message = dict(method=method, params=params)
        if seq:
            message["id"] = seq
        p.stdin.write((json.dumps(message) + "\n").encode())
        p.stdin.flush()
        if seq:
            while not stop.is_set():
                line = p.stdout.readline(1024 * 1024)
                if not line or not line.endswith(b"\n"):
                    break
                item = json.loads(line)
                if item.get("id") == seq and "method" not in item:
                    return item.get("result") or {}
        return {}

    done = threading.Event()

    def guard():
        deadline = time.monotonic() + 12
        while not done.wait(.25):
            if stop.is_set() or time.monotonic() > deadline:
                with contextlib.suppress(OSError):
                    p.kill()
                break

    threading.Thread(target=guard, daemon=True).start()
    result = {}
    try:
        request("initialize", dict(clientInfo=dict(name="desktop_stats", title="Desktop Stats", version="1.0")), 1)
        request("initialized", {})
        account = request("account/read", dict(refreshToken=False), 2).get("account") or {}
        email = account.get("email") or ""
        if not re.fullmatch(r"[^@\s\x00-\x1f]{1,64}@[^@\s\x00-\x1f]{1,190}", email):
            return {}
        plan=account.get("planType") or ""
        result = dict(email=email, checked=time.time(), plan=plan.upper() if re.fullmatch("[a-zA-Z0-9_-]{1,24}",plan) else "")
        limit = request("account/rateLimits/read", {}, 3).get("rateLimits") or {}
        for key in ("primary", "secondary"):
            block = limit.get(key) or {}
            used = block.get("usedPercent")
            window = {300:"five",10080:"weekly"}.get(block.get("windowDurationMins"))
            if window and type(used) in (float,int) and 0 <= used <= 100:
                result[window] = round(100-used)
                reset=block.get("resetsAt")
                if type(reset) in (int,float) and 0<reset<4102444800:
                    result[window+"_reset"]=reset
    except (OSError, ValueError, AttributeError):
        pass
    finally:
        with contextlib.suppress(OSError):
            p.stdin.close()
        try:
            p.wait(timeout=1)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=2)
        done.set()
        p.stdout.close()
    return result


def codex_text(rows, now, en=False):
    label = lambda zh, english: english if en else zh
    short, detail = [], []
    count = sum(row.get("count", 0) for row in rows)
    for i, row in enumerate(rows):
        email = row.get("email", "")
        alias = email.partition("@")[0] or ("CLI " + str(i+1))
        quota = str(row["weekly"]) + "%" if "weekly" in row else "—"
        status = label("空闲", "Idle") if row.get("ok") else label("未知", "Unknown")
        if row.get("count"):
            elapsed = max(0, int(now - row["start"]))
            status = f"▶ {elapsed//60}:{elapsed%60:02d}"
        if row.get("retry", 0) > now:
            status = label("过载 ", "Busy ") + str(math.ceil(row["retry"] - now)) + "s"
        short.append(f"{alias}  {status}  " + label("周余 ", "wk ") + quota)
        lines = [email or alias, (row.get("model") or "—") + "   ·   " + status,
                 label("运行中约 ", "Active ≈ ") + str(row.get("count", "—")) + "   ·   " +
                 label("周额度剩余 ", "Week left ") + quota]
        if row.get("checked"):
            lines.append(label("额度查询 ", "Checked ") + time.strftime("%H:%M", time.localtime(row["checked"])))
        detail.append("\n".join(lines))
    active = next((row for row in rows if row.get("count")), rows[0] if rows else {})
    model = active.get("model", "").removeprefix("gpt-").replace("-astra", " Astra").replace("-sol", " Sol")
    header = "Codex " + (f"×{count}" if rows and all(r.get("ok") for r in rows) else "—")
    headline = header + ("   " + model if model else "")
    hint = label("时长从本轮提交开始。点击更新额度。", "Time since submission. Click to refresh quota.")
    return dict(**project(rows,now,en), text="    ·    ".join([headline] + short), compact=header + "   " + "   ·   ".join(short),
                tiny=header, tip="\n\n".join(detail + [hint]) if rows else label("未发现本地会话", "No local sessions"))


class QuotaWindow:
    """Session-only observations. No extra requests, transcripts or account files."""

    def __init__(self):
        from collections import deque
        self.points = deque(maxlen=384)
        self._cache = None

    def observe(self, row):
        checked, percent, reset = (row.get(k) for k in ("checked", "weekly", "weekly_reset"))
        if row.get("stale") or not all(type(x) in (int, float) and math.isfinite(x)
                                      for x in (checked, percent, reset)):
            return
        if not 0 <= percent <= 100 or not 0 < checked < reset < 4102444800:
            return
        if self.points:
            previous = self.points[-1]
            if checked <= previous[0]:
                return
            if checked - previous[0] < 300 and previous[2] == reset:
                self.points.pop()
        self.points.append((checked, percent, reset))
        self._cache = None

    def summary(self, now):
        from datetime import datetime, timedelta
        today = datetime.fromtimestamp(now).date()
        minute = int(now // 60)
        if self._cache and self._cache[0] == minute:
            return self._cache[1]
        days = [today - timedelta(days=n) for n in range(6, -1, -1)]
        totals = {}
        previous = None
        streak = []
        for item in self.points:
            stamp, remaining, reset = item
            day = datetime.fromtimestamp(stamp).date()
            if day < days[0] or stamp > now:
                continue
            # Never join data across a reset, overnight gap, credit adjustment
            # or a period without observations. Display missing days as gaps.
            if (previous and previous[2] == reset and previous[1] >= remaining
                    and stamp - previous[0] <= 5400):
                if datetime.fromtimestamp(previous[0]).date() == day:
                    totals[day] = totals.get(day, 0) + previous[1] - remaining
            else:
                streak.clear()
            streak.append(item)
            previous = item
        forecast = ""
        recent = [p for p in streak if now - p[0] <= 86400]
        if len(recent) >= 3:
            first, last = recent[0], recent[-1]
            span, used = last[0] - first[0], first[1] - last[1]
            if span >= 3600 and used >= 2 and now - last[0] <= 3900 and last[1] > 0:
                predicted = last[0] + last[1] * span / used
                if now < predicted < last[2]:
                    forecast = time.strftime("%m/%d %H:%M", time.localtime(predicted))
                elif now < last[2] <= predicted:
                    forecast = "reset"
        overview = dict(days=[dict(label=d.strftime("%m/%d"), used=totals.get(d)) for d in days],
                        forecast=forecast)
        self._cache = (minute, overview)
        return overview


class Insights(QObject):
    changed = Signal()
    _received = Signal(int, object)
    content = Property("QVariantMap", lambda self: self._value, notify=changed)

    def __init__(self, parent):
        super().__init__(parent)
        self._value, self._power, self._rows = {}, {}, []
        self._generation = 0
        self._quota_windows = {}
        self.panel_active = False
        self._presentation_key = None
        self._icon = ""
        self._checking = False
        self._last_manual = float("-inf")
        self._wake = threading.Event()
        self._stop = None
        self._refresh = threading.Event()
        self._en = False
        self._received.connect(self._accept)
        # One clock for every display, the hover panel and the settings view.
        # It only projects cached metadata. No SQL, hardware or quota calls here.
        self._clock = QTimer(self)
        self._clock.setTimerType(Qt.TimerType.PreciseTimer)
        self._clock.setSingleShot(True)
        self._clock.timeout.connect(self._tick)

    def update(self, config, data):
        bar = config.get("top_bar", {})
        self._en = config.get("language") == "en"
        enabled = bar.get("enabled")
        self._power = power_text(data, self._en) if enabled and bar.get("power_summary") else {}
        ai = (self.panel_active or enabled and bar.get("ai_status")) and not os.environ.get("DESKTOP_STATS_DATA")
        if ai and self._stop is None:
            self._stop, self._refresh, self._wake = threading.Event(), threading.Event(), threading.Event()
            self._icon = installed_icon()
            self._checking = True
            threading.Thread(target=self._watch, args=(self._generation, self._stop, self._refresh, self._wake),
                             daemon=True, name="codex-status").start()
        elif not ai and self._stop is not None:
            self.close()
        self._publish()

    @Slot(result=bool)
    def refresh(self):
        now=time.monotonic()
        if self._stop is None or self._checking or now-self._last_manual<30:
            return False
        self._last_manual=now
        self._checking=True
        self._refresh.set()
        self._wake.set()
        self._publish()
        return True

    @Slot(int, str, bool, result=bool)
    def copySession(self,index,key,report):
        from PySide6.QtGui import QGuiApplication
        if not 0<=index<len(self._rows) or not key:
            return False
        row=self._rows[index]
        job=next((value for value in row.get("jobs",[]) if job_key(value)==key),None)
        if not job or not job.get("thread"):
            return False
        text=support_text(row,job,time.time()) if report else job["thread"]
        QGuiApplication.clipboard().setText(text)
        return True

    def _watch(self, generation, stop, refresh, wake):
        homes = [Path.home()/name for name in _HOMES if (Path.home()/name/"state_5.sqlite").is_file()]
        accounts = [{} for home in homes]
        quota_job = None
        next_check = float("-inf")
        next_poll = time.monotonic()
        while not stop.is_set():
            now = time.monotonic()
            if (now >= next_check or refresh.is_set()) and (
                    quota_job is None or not quota_job.is_alive()):
                refresh.clear()
                next_check = now + 1800

                def update_accounts():
                    for i, home in enumerate(homes):
                        if stop.is_set():
                            return
                        try:
                            fresh=account_status(home,stop)
                        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                            fresh={}
                        previous=accounts[i]
                        if fresh and fresh.get("email")==previous.get("email") and "weekly" not in fresh:
                            accounts[i]=dict(previous,stale=True)
                        else:
                            accounts[i]=fresh or dict(stale=True)
                    wake.set()

                quota_job = threading.Thread(target=update_accounts, name="codex-quota", daemon=True)
                quota_job.start()
            rows = []
            for index, home in enumerate(homes):
                try:
                    row = local_status(home, time.time())
                except (sqlite3.Error, OSError, TypeError, ValueError):
                    row = dict(ok=False)
                rows.append({**row, **accounts[index]})
            if stop.is_set():
                return
            checking=quota_job.is_alive()
            self._received.emit(generation,(rows,checking))
            # Keep reads on a one-second cadence even with two local profiles.
            # Skip missed deadlines after slow I/O or sleep, never replay a backlog.
            next_poll += 1.0
            finished = time.monotonic()
            if next_poll <= finished:
                next_poll = finished + 1.0
            if wake.wait(next_poll - finished):
                wake.clear()
                next_poll = time.monotonic()

    @Slot(int, object)
    def _accept(self, generation, payload):
        if generation == self._generation and self._stop is not None:
            self._rows,self._checking=payload
            now = time.time()
            for index, row in enumerate(self._rows):
                email = row.get("email")
                if not email or "weekly" not in row or row.get("stale"):
                    continue
                if self._quota_windows.get(index, (None,))[0] != email:
                    self._quota_windows[index] = (email, QuotaWindow())
                window = self._quota_windows[index][1]
                window.observe(row)
                if window.points and row.get("weekly_reset") == window.points[-1][2]:
                    row["trend"] = window.summary(now)
            self._publish()

    def health(self):
        # Non-identifying verification only. Do not expose email, usage or thread data.
        return dict(power=bool(self._power), codex=self._stop is not None,
                    profiles_ready=sum(1 for row in self._rows if row.get("ok")),
                    local_icon=bool(self._icon) and self._stop is not None,
                    active_tasks=sum(row.get("count",0) for row in self._rows),
                    short_quotas_ready=sum("five" in row for row in self._rows),
                    quotas_ready=sum(1 for row in self._rows if "weekly" in row))

    @Slot()
    def _tick(self):
        if self._stop is not None:
            self._publish()

    def _publish(self):
        now = time.time()
        if self._stop is not None and any(row.get("count") for row in self._rows):
            if not self._clock.isActive():
                # Align to the next wall-clock second, including after resume.
                self._clock.start(max(1, math.ceil((math.floor(now) + 1 - now) * 1000)))
        elif self._clock.isActive():
            self._clock.stop()
        key = (int(now), id(self._rows), self._en, self._checking, self._generation)
        if self._stop is None:
            ai={}
        elif self._presentation_key==key:
            ai=self._value["ai"]
        else:
            ai=dict(project(self._rows,now,self._en),icon=self._icon,checking=self._checking,enabled=True)
        self._presentation_key=key if self._stop is not None else None
        value=dict(power=self._power,ai=ai)
        if value != self._value:
            self._value = value
            self.changed.emit()

    def suspend(self):
        """Stop background work and clear displayed values, retaining panel demand."""
        self.close()
        self._power = {}
        self._checking = False
        self._publish()

    def close(self):
        self._clock.stop()
        if self._stop is not None:
            self._stop.set()
            self._wake.set()
            self._generation += 1
            self._rows, self._stop = [], None
            self._quota_windows.clear()
