"""Local, read-only activity projections. Never read message or tool payloads."""
import contextlib
import hashlib
import math
from pathlib import Path
import re
import sqlite3
import statistics
import time

_LABELS = {
    "commandExecution": ("执行命令", "Command"),
    "fileChange": ("修改文件", "File edit"),
    "webSearch": ("网页检索", "Web search"),
    "mcpToolCall": ("调用工具", "Tool call"),
    "dynamicToolCall": ("调用工具", "Tool call"),
    "collabAgentToolCall": ("协作任务", "Delegated task"),
    "imageView": ("检查图片", "Image review"),
    "imageGeneration": ("生成图片", "Image creation"),
    "contextCompaction": ("整理上下文", "Compacting context"),
    "sleep": ("等待中", "Waiting"),
    "agentMessage": ("输出回复", "Reply"),
    "reasoning": ("处理中", "Processing"),
    "userMessage": ("已提交", "Submitted"),
}
_TOOLS = set(_LABELS) - {"agentMessage", "userMessage", "reasoning", "contextCompaction", "sleep"}
_CLIENT = {"codex-tui":"CLI", "Codex Desktop":"Desktop", "Dot":"Dot", "dot":"Dot",
           "codex-vscode":"VS Code", "codex_vscode":"VS Code", "codex_cli_rs":"CLI"}
_RETRY = re.compile(r'retrying response stream turn_id=([0-9a-f-]+) request=Sampling '
                    r'retries=(\d+) max_retries=(\d+) delay=([\d.]+)(ms|s) error_kind="([\w_-]+)"')
_CODEX_ICON_SHA = "b995b8820f8b3e775cfaffaa884e63c227b11e12a6c4b71d4e329deb3289f5fa"


def installed_icon():
    # Use the locally installed OpenAI plugin's original vector, if present.
    base = Path.home()/".codex/plugins/cache/openai-curated-remote/cloud-environment"
    try:
        for path in sorted(base.glob("*/assets/codex.svg"), reverse=True)[:8]:
            if path.stat().st_size < 16384 and hashlib.sha256(path.read_bytes()).hexdigest() == _CODEX_ICON_SHA:
                return path.as_uri()
    except OSError:
        pass
    return ""


def _db(home, name):
    db = sqlite3.connect((home/name).as_uri()+"?mode=ro", uri=True, timeout=.035)
    db.execute("PRAGMA query_only=ON")
    return contextlib.closing(db)


def _retry(log, turn, stamp):
    match = _RETRY.search(log or "")
    if match and match[1] == turn:
        seconds = float(match[4]) / (1000 if match[5]=="ms" else 1)
        if 0 < seconds <= 3600:
            return dict(until=stamp+seconds, attempt=int(match[2]), maximum=int(match[3]),
                        reason="overload" if match[6]=="server_overloaded" else "retry",
                        at=stamp)
    return {}


def retry_until(log, turn, stamp):
    event = _retry(log, turn, stamp)
    return event["until"] if event.get("reason")=="overload" else 0


def _backoff(home, thread, turn, now, start):
    try:
        with _db(home,"logs_2.sqlite") as logs:
            line = logs.execute(
                "SELECT ts,ts_nanos,substr(feedback_log_body,instr(feedback_log_body,"
                "'retrying response stream'),230) FROM logs WHERE target='codex_core::responses_retry' "
                "AND id IN (SELECT id FROM logs WHERE thread_id=? AND ts>=? "
                "ORDER BY ts DESC,ts_nanos DESC,id DESC LIMIT 96) "
                "ORDER BY ts DESC,ts_nanos DESC,id DESC LIMIT 1",
                (thread, max(start, now-3600))).fetchone()
            if line:
                return _retry(line[2],turn,line[0]+line[1]/1e9)
    except (sqlite3.Error,OSError,TypeError,ValueError):
        pass
    return {}


def _columns(conn,table):
    return {r[1] for r in conn.execute("PRAGMA table_info("+table+")")}


def _safe(value):
    return value if isinstance(value,str) and re.fullmatch(r"[\w.+-]{1,64}",value) else ""


def _items(history, thread, turn):
    # Use the indexed tail of this turn. No item_json, titles, paths or message strings.
    rows = history.execute(
        "SELECT item_type,started_at_ms,completed_at_ms,created_at_ms FROM thread_items "
        "WHERE thread_id=? AND turn_id=? ORDER BY rollout_ordinal DESC LIMIT 513",
        (thread,turn)).fetchall()
    if not rows:
        return {}
    kind,started,ended,created=rows[0]
    recent=max((stamp or 0 for stamp in (started,ended,created)))/1000
    return dict(event=kind if kind in _LABELS else "", activity=recent, pending=ended is None,
                tools=sum(r[0] in _TOOLS for r in rows[:512]),
                replies=sum(r[0]=="agentMessage" for r in rows[:512]), limited=len(rows)>512)


def _recent(history):
    # Bound work even for large archives. Use finished turns only.
    records=history.execute(
        "SELECT status,duration_ms,started_at,completed_at FROM "
        "(SELECT status,duration_ms,started_at,completed_at FROM thread_turns ORDER BY rowid DESC LIMIT 96) "
        "WHERE status IN ('completed','failed','interrupted') "
        "ORDER BY coalesce(completed_at,started_at) DESC LIMIT 10").fetchall()
    successful=[duration/1000 for status,duration,_,_ in records
                if status=="completed" and duration is not None and duration>=0]
    return dict(outcomes=[row[0] for row in reversed(records)],
                median=statistics.median(successful) if successful else None,
                lastEnd=(records[0][3] or 0) if records else 0)


def local_status(home, now):
    with _db(home,"state_5.sqlite") as state:
        cols=_columns(state,"threads")
        extra=",".join(name if name in cols else "null" for name in
                       ("originator","reasoning_effort","cli_version","tokens_used"))
        recent=state.execute("SELECT id,model,updated_at,"+extra+
                             " FROM threads WHERE archived=0 ORDER BY updated_at DESC LIMIT 24").fetchall()
    result=dict(ok=True,count=0,model="",start=None,retry=0,jobs=[],outcomes=[])
    ongoing=[]
    previous=None
    with _db(home,"thread_history_1.sqlite") as history:
        full="duration_ms" in _columns(history,"thread_turns")
        events={"item_type","started_at_ms","completed_at_ms","created_at_ms"}.issubset(
            _columns(history,"thread_items"))
        if full:
            with contextlib.suppress(sqlite3.Error):
                result.update(_recent(history))
        for thread,model,updated,client,effort,version,tokens in recent:
            if not result["model"]:
                result["model"]=_safe(model)
            if previous and now-updated>3600:
                break
            row=history.execute(
                "SELECT turn_id,started_at,status,completed_at,"+("duration_ms" if full else "null")+
                " FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1",(thread,)).fetchone()
            if not row or not row[1]:
                continue
            turn,started,status,ended,duration=row
            job=dict(thread=_safe(thread),turn=_safe(turn),model=_safe(model),start=started,
                     client=_CLIENT.get(client,"Codex"),effort=_safe(effort),version=_safe(version),
                     tokens=tokens if isinstance(tokens,int) and tokens>=0 else None,
                     outcome=status if status in ("completed","interrupted","failed") else "",
                     end=ended or 0,seconds=duration/1000 if duration is not None else None,
                     retry=0,activity=ended or started)
            # The client can persist a provisional final_agent_item_id while it
            # handles a follow-up. Only a closed turn or terminal status ends it.
            if status=="inProgress" and ended is None:
                if now-max(started,updated)>3600:
                    continue
                if events:
                    job.update(_items(history,thread,turn))
                event=_backoff(home,thread,turn,now,started)
                if event.get("until",0)>now and event["at"]+1 >= job["activity"]:
                    job.update(retry=event["until"],reason=event["reason"],
                               attempt=event["attempt"],maximum=event["maximum"])
                    job["activity"]=max(job["activity"],event["at"])
                age=now-max(started,updated,job["activity"])
                if age>180 and job["retry"]<=now:
                    # Abandoned sessions from terminated clients are not running.
                    if age<3600 and previous is None:
                        previous=dict(job,outcome="quiet")
                    continue
                ongoing.append(job)
            elif job["outcome"] and (not previous or started>previous["start"]):
                previous=job
    ongoing.sort(key=lambda j:(j["retry"],j["start"]),reverse=True)
    if not ongoing and previous and events and previous["outcome"]!="quiet":
        with _db(home,"thread_history_1.sqlite") as history:
            details=_items(history,previous["thread"],previous["turn"])
            for key in ("tools","replies","limited"):
                if key in details:
                    previous[key]=details[key]
    result["count"]=len(ongoing)
    if ongoing:
        result["jobs"]=ongoing
        primary=ongoing[0]
        result.update(model=primary["model"],start=primary["start"],retry=primary["retry"])
    elif previous:
        result["jobs"]=[previous]
        result["model"]=previous["model"]
    return result


def duration(seconds):
    if not isinstance(seconds,(int,float)) or not math.isfinite(seconds):
        return "—"
    n=max(0,int(seconds))
    return f"{n//3600}:{(n//60)%60:02}:{n%60:02}" if n>=3600 else f"{n//60}:{n%60:02}"


def _time(stamp, fmt="%H:%M:%S"):
    try:
        return time.strftime(fmt,time.localtime(stamp)) if stamp and stamp>0 else "—"
    except (ValueError,OverflowError,TypeError,OSError):
        return "—"


def job_key(job):
    return hashlib.sha256((job.get("thread","")+"|"+job.get("turn","")).encode()).hexdigest()[:16]


def job_view(job, now, en):
    def tr(zh,eng):
        return eng if en else zh
    stamp=job.get("activity",0)
    age=max(0,int(now-stamp)) if stamp else None
    event=job.get("event","")
    event_text=_LABELS.get(event,("",""))[int(en)]
    phase=job.get("outcome") or "active"
    status={"completed":tr("已完成","Completed"),"failed":tr("失败","Failed"),
            "interrupted":tr("已中断","Stopped"),"quiet":tr("暂无新活动","Quiet")}.get(phase,"")
    running=phase=="active"
    remaining=math.ceil(job.get("retry",0)-now)
    if running:
        if remaining>0:
            phase=job.get("reason","overload")
            status=(tr("服务过载","Overload") if phase=="overload" else tr("等待重试","Retry"))+f" {remaining}s"
        elif age is not None and age>=45:
            phase="quiet"
            status=tr("暂无新活动","Quiet")
        elif event=="userMessage" and not job.get("replies"):
            phase="waiting"
            status=tr("等待响应","Waiting")
        elif event in _TOOLS and job.get("pending"):
            status=event_text
        elif event=="sleep" and job.get("pending"):
            phase="waiting"
            status=event_text
        else:
            status=tr("运行中","Running")
    age_text=("—" if age is None else (f"{age}s" if age<60 else f"{age//60}m" if age<3600
                                       else f"{age//3600}h" if age<86400 else f"{age//86400}d"))
    elapsed=duration(now-job["start"]) if running else duration(job.get("seconds"))
    model=job.get("model","").removeprefix("gpt-").replace("-astra"," Astra").replace("-sol"," Sol")
    client=job.get("client","Codex")
    if client=="Desktop" and not en:
        client="桌面端"
    job_label=event_text or status
    if event_text and not job.get("pending") and event in _TOOLS:
        job_label+=tr("结束"," done")
    if remaining>0:
        job_label=tr("重试 ","Retry ")+str(job.get("attempt","—"))+"/"+str(job.get("maximum","—"))+"  ·  "+_time(job["retry"])
    return dict(phase=phase,status=status,elapsed=elapsed,age=age_text,model=model,client=client,
                key=job_key(job),
                lastEvent=job_label,lastTime=_time(stamp),running=running,effort=job.get("effort","").upper(),
                version=job.get("version",""),started=_time(job.get("start"),"%m/%d %H:%M:%S"),
                ended=_time(job.get("end")),brief=job.get("thread","")[:8],
                tools=str(job["tools"])+("+" if job.get("limited") else "") if "tools" in job else "—",
                replies=str(job["replies"])+("+" if job.get("limited") else "") if "replies" in job else "—",
                tokens="{:,}".format(job["tokens"]) if isinstance(job.get("tokens"),int) else "—")


def project(rows,now,en=False):
    def tr(zh,eng):
        return eng if en else zh
    cards=[]
    for i,row in enumerate(rows):
        email=row.get("email","")
        alias=email.partition("@")[0] or f"CLI {i+1}"
        jobs=[job_view(job,now,en) for job in row.get("jobs",[])[:24]]
        if not jobs and row.get("start") and row.get("count"):
            jobs=[job_view(row,now,en)]
        main=jobs[0] if jobs else {}
        count=row.get("count",0)
        phase=main.get("phase","idle") if row.get("ok") else "unknown"
        if not count and phase in ("completed","interrupted"):
            phase="idle"
        if count:
            status=main.get("status",tr("运行中","Running"))
            if count>1:
                status+=" ×"+str(count)
        else:
            status={"unknown":tr("未知","Unknown"),"quiet":tr("无更新","Quiet"),
                    "failed":tr("上次失败","Last failed")}.get(phase,tr("空闲","Idle"))
        outcomes=row.get("outcomes",[])
        cards.append(dict(alias=alias,identity=email or alias,plan=row.get("plan",""),ok=bool(row.get("ok")),
                          phase=phase,status=status,count=count,jobs=jobs,model=main.get("model",""),
                          elapsed=main.get("elapsed","") if count else "",outcomes=outcomes,
                          complete=outcomes.count("completed"),failures=outcomes.count("failed"),
                          interrupted=outcomes.count("interrupted"),median=duration(row.get("median")),
                          checked=_time(row.get("checked"),"%H:%M"),stale=bool(row.get("stale")),
                          trend=row.get("trend",{}),
                          five=row.get("five",-1),weekly=row.get("weekly",-1),
                          fiveReset=_time(row.get("five_reset"),"%m/%d %H:%M"),
                          weeklyReset=_time(row.get("weekly_reset"),"%m/%d %H:%M")))
    focus=next((i for i,c in enumerate(cards) if c["phase"] in ("overload","retry")),None)
    if focus is None:
        focus=next((i for i,c in enumerate(cards) if c["count"]),0)
    return dict(accounts=cards,focus=focus,total=sum(c["count"] for c in cards),en=en)


def support_text(row, job, now):
    """Only user-initiated clipboard export, no chat text, paths, tokens or credentials."""
    fields=["Codex   "+_time(now,"%Y-%m-%d %H:%M:%S %z"),row.get("email","—"),
            "Client  "+job.get("client","Codex")+"  "+job.get("version",""),
            "Model  "+job.get("model","—")+"  "+job.get("effort",""),
            "Thread  "+job.get("thread","—"),"Turn  "+job.get("turn","—")]
    view=job_view(job,now,True)
    fields+=["Status  "+view["status"],"Start  "+_time(job.get("start"),"%Y-%m-%d %H:%M:%S %z"),
             "Duration  "+view["elapsed"],"Last event  "+view["lastEvent"]+"  "+view["lastTime"]]
    return "\n".join(fields)
