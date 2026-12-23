"""Request-scoped diagnostic events. Persist only explicitly selected fields."""
import json
import logging
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import wraps
from uuid import uuid4

_active = ContextVar("retrieval_trace", default=None)
_parts = ContextVar("agent_timing_parts", default=None)
_attempt = ContextVar("agent_timing_attempt", default=None)
log = logging.getLogger(__name__)


@contextmanager
def measure(name, *, attempt=None):
    """Record a substep inside the current agent node, including in to_thread workers."""
    parts = _parts.get()
    if parts is None:
        yield
        return
    token = _attempt.set(attempt) if attempt is not None else None
    started = time.perf_counter()
    try:
        yield
    finally:
        part = {"name": name, "elapsed_ms": round((time.perf_counter() - started) * 1000, 3)}
        if _attempt.get() is not None:
            part["attempt"] = _attempt.get()
        if token is not None:
            _attempt.reset(token)
        parts.append(part)


def timed_node(name):
    """Measure inclusive node latency without recording prompts or tool arguments."""
    def decorate(fn):
        @wraps(fn)
        async def wrapped(agent, state):
            parts = []
            timing = {"name": name, "round": state.get("rounds", 1)}
            if name == "Tool":
                index = len(state["results"])
                timing.update(name=state["steps"][index].tool, step=index + 1)
            token = _parts.set(parts)
            started = time.perf_counter()
            try:
                return await fn(agent, state)
            finally:
                _parts.reset(token)
                # A worker may still finish after a timeout. Freeze the observed parts.
                timing.update(elapsed_ms=round((time.perf_counter() - started) * 1000, 3),
                              parts=parts.copy())
                agent.timings.append(timing)
                event("Processing time", **timing)
        return wrapped
    return decorate


def active():
    return _active.get() is not None


def clean(value):
    from src.agents.injection_defence import safe
    from src.agents.session import PRIVATE
    text = str(value)
    if not safe(text) or PRIVATE.search(text) or re.search(
            r"(?i)\b(?:authorization|credential|api[ _-]?key|password|cookie)\b|\b(?:sk-|AIza|ghp_)", text):
        return "[withheld]"
    return re.sub(r"\b\d{6,}\b", "[number]", text)[:1000]


def event(stage, **fields):
    trace = _active.get()
    if trace is not None:
        trace["events"].append(dict(stage=stage, ms=round((time.perf_counter()-trace["start"])*1000), **fields))


def agent_event(stage, fallback, **fields):
    """Mirror sanitized agent decisions to the active timeline and service log."""
    from src.pipeline.logging_config import get_logger
    trace = _active.get() or fallback
    get_logger().info("%s %s", stage, json.dumps(dict(trace_id=trace["id"], **fields)))
    event(stage, **fields)


def arguments(args):
    fields = {}
    for key, value in args.items():
        if key not in {"query","terms","level","umbrella","service","percent","strategy","top_k","rerank","use_hyde","source","page","scheme"}:
            fields[key] = "[withheld]"
        elif isinstance(value, list):
            fields[key] = [clean(term) for term in value]
        elif value is None or isinstance(value, (int, float)):
            fields[key] = value
        else:
            fields[key] = clean(value)
    return fields


async def invoke(tool, args, operation, *, attempt=1, fallback=None):
    """Match every actual attempt to its result, including timeouts and retries."""
    from src.pipeline.logging_config import get_logger
    logger = get_logger()
    trace = _active.get() or fallback or {"id": str(uuid4())}
    trace["calls"] = trace.get("calls", 0) + 1
    common = dict(trace_id=trace["id"], order=trace["calls"], tool=tool, attempt=attempt)

    def emit(kind, **fields):
        details = {**common, **fields}
        logger.info("%s %s", kind, json.dumps(details, default=str))
        event(kind, **details)

    emit("TOOL_CALL", parameters=arguments(args))
    started = time.perf_counter()
    try:
        with measure("Tool attempt", attempt=attempt):
            result = await operation()
    except BaseException as exc:
        emit("TOOL_RESPONSE", outcome="error", error=type(exc).__name__,
             elapsed_ms=round((time.perf_counter()-started)*1000))
        raise
    output = getattr(result, "text", None) or getattr(result, "content", "")
    if tool == "calculate_benefit" and "amount" in args:
        output = output.replace("of " + str(args["amount"]) + " =", "of [withheld] =")
    outcome = getattr(result, "error", None) or getattr(result, "reason", "ok")
    emit("TOOL_RESPONSE", outcome=outcome, elapsed_ms=round((time.perf_counter()-started)*1000),
         response=clean(output), truncated=len(output)>1000,
         sources=[clean(x) for x in getattr(result, "sources", [])[:10]])
    return result


def plan(steps, mode):
    if _active.get() is not None:
        event("Plan", mode=mode, steps=[dict(tool=s.tool, confidence=s.confidence,
              arguments=arguments(s.args)) for s in steps])


def passages(query, retrieved, evidence, strategy, backend):
    if _active.get() is None:
        return
    selected = {h.get("chunk_id") for h in evidence}
    event("Retrieval", query=clean(query), strategy=strategy, backend=backend,
          retrieved=len(retrieved), selected=len(evidence),
          hits=[dict(rank=i, source=clean(h.get("source","")), chunk=clean(h.get("chunk_id","")),
                     page=(h.get("metadata") or {}).get("page"), score=h.get("score"),
                     rerank=h.get("rerank_score"), kept=h.get("chunk_id") in selected,
                     excerpt=clean(h.get("text","")[:240])) for i,h in enumerate(retrieved[:50],1)])


@contextmanager
def connection():
    from src.agents import session
    session.DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(session.DB, timeout=2)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS retrieval_traces(
            id TEXT PRIMARY KEY, owner TEXT, created REAL, channel TEXT,
            question TEXT, status TEXT, elapsed REAL, events TEXT)""")
        db.execute("DELETE FROM retrieval_traces WHERE created < ?", (time.time()-28800,))
        yield db


@contextmanager
def capture(channel, question, owner="public", record=None):
    if _active.get() is not None:
        yield _active.get()
        return
    trace = record if record is not None else {}
    if not trace:
        trace.update(id=str(uuid4()), start=time.perf_counter(), question=clean(question), events=[])
    trace["status"] = "completed"
    token = _active.set(trace)
    try:
        yield trace
    except BaseException as exc:
        trace["status"] = "failed"
        event("Failure", error=type(exc).__name__)
        raise
    finally:
        _active.reset(token)
        try:
            with connection() as db:
                db.execute("INSERT OR REPLACE INTO retrieval_traces VALUES(?,?,?,?,?,?,?,?)",
                           (trace["id"],owner,time.time(),channel,trace["question"],trace["status"],
                            time.perf_counter()-trace["start"],json.dumps(trace["events"],default=str)))
                db.execute("DELETE FROM retrieval_traces WHERE id IN (SELECT id FROM retrieval_traces ORDER BY created DESC LIMIT -1 OFFSET 500)")
            log.info("Retrieval trace %s channel=%s status=%s",trace["id"],channel,trace["status"])
        except Exception as exc:
            log.warning("Trace storage unavailable (%s)", type(exc).__name__)
