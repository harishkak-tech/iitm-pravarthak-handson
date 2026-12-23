"""Authenticated single-worker M3 console. Pending graphs never leave the server."""
import json
import hashlib
import threading
import os
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from src import retrieval_trace as audit
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field, StrictBool

from api.web_admin import require_admin
from api.metadata_review import router as review_router
from src.agents import catalogue, session
from src.agents.agent_loop import Agent, answer_sources
from src.agents.dynamic import PlannerMeter
from src.agents.metrics import summarize
from src.agents.tools import TOOLS, PolicyQuestion
from src.agents.workflow import workflow

load_dotenv(catalogue.ROOT / ".env")
router = APIRouter(prefix="/admin/agent", tags=["agent"])
router.include_router(review_router)


def identity(token: str = Depends(require_admin)):
    return "web-" + hashlib.sha256(token.encode()).hexdigest()


class Preferences(BaseModel):
    memory: StrictBool = True
    enabled: list[str] = Field(default_factory=lambda: list(TOOLS))
    timeout: int = Field(default=30, ge=1, le=90)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation: UUID
    memory: bool | None = None
    enabled: list[str] | None = None


class Decision(BaseModel):
    approve: StrictBool


class Rating(BaseModel):
    passed: StrictBool
    grounded: StrictBool | None = None
    hallucinated: StrictBool | None = None
    hit: StrictBool | None = None


@dataclass
class Turn:
    conversation: str
    agent: Agent
    graph: object
    config: dict
    elapsed: float = 0
    pending: dict | None = None
    ticket: str | None = None
    expires: float = 0
    waiting_since: float = 0
    diagnostic: dict = field(default_factory=dict)


turns = {}
catalogue_lock = threading.Lock()
circuits = Agent().circuits


def current(owner):
    for key, turn in list(turns.items()):
        if turn.ticket and turn.expires <= time.monotonic():
            turns.pop(key, None)
    return turns.get(owner)


def database():
    db = sqlite3.connect(session.DB)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS agent_runs(
        id TEXT PRIMARY KEY, owner TEXT, created REAL, status TEXT, planner TEXT,
        elapsed REAL, calls INTEGER, ok INTEGER, cost REAL, escalated INTEGER,
        passed INTEGER, grounded INTEGER, hallucinated INTEGER, hit INTEGER)""")
    db.execute("CREATE TABLE IF NOT EXISTS agent_preferences (id INTEGER PRIMARY KEY, config TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS agent_traces (run TEXT PRIMARY KEY, trace TEXT)")
    return db


def preferences():
    with closing(database()) as db:
        row = db.execute("SELECT config FROM agent_preferences WHERE id=1").fetchone()
    return Preferences.model_validate_json(row[0]) if row else Preferences()


@router.put("/settings")
def save_preferences(body: Preferences, owner=Depends(identity)):
    if set(body.enabled) - TOOLS.keys():
        raise HTTPException(422, "Unknown tool.")
    with closing(database()) as db, db:
        db.execute("INSERT OR REPLACE INTO agent_preferences VALUES(1,?)", (body.model_dump_json(),))
    return body


def review(turn):
    return dict(conversation=turn.conversation, ticket=turn.ticket, request=turn.pending)


@router.get("")
async def dashboard(owner=Depends(identity)):
    active = current(owner)
    session.Session(owner, path=session.DB)
    with closing(database()) as db, db:
        db.execute("DELETE FROM agent_runs WHERE created < ?", (time.time() - 8*3600,))
        db.execute("DELETE FROM agent_traces WHERE run NOT IN (SELECT id FROM agent_runs)")
        chats = db.execute("""SELECT sid,expires,(SELECT question FROM agent_messages m
            WHERE m.owner=s.owner AND m.sid=s.sid ORDER BY rowid LIMIT 1) AS title
            FROM agent_sessions s WHERE owner=? ORDER BY expires DESC""", (owner,)).fetchall()
        rows = [dict(row) for row in db.execute(
            "SELECT agent_runs.*,trace FROM agent_runs LEFT JOIN agent_traces ON id=run WHERE owner=? ORDER BY created DESC LIMIT 100", (owner,))]
    for row in rows:
        row["trace"] = json.loads(row["trace"] or "[]")
    return dict(settings=preferences(), conversations=[dict(c) for c in chats], tools=list(TOOLS),
                providers={name: bool(os.getenv(key)) for name,key in (
                    ("OpenAI","OPENAI_API_KEY"), ("Tavily","TAVILY_API_KEY"), ("Places","GOOGLE_PLACES_API_KEY"))},
                pending=review(active) if active and active.ticket else None,
                runs=[{k:v for k,v in r.items() if k != "owner"} for r in rows],
                metrics=summarize(rows))


@router.get("/sessions/{sid}")
def history(sid: UUID, owner=Depends(identity)):
    context, messages = session.Session(owner, str(sid), path=session.DB).read()
    return dict(context=context, messages=messages)


@router.delete("/sessions/{sid}")
async def clear(sid: UUID, owner=Depends(identity)):
    turn = current(owner)
    if turn and turn.conversation == str(sid):
        if not turn.ticket:
            raise HTTPException(409, "Turn still running.")
        turns.pop(owner)
    session.Session(owner, str(sid), path=session.DB).clear()
    return {"cleared": True}


async def advance(owner, turn, payload):
    with audit.capture("Agent chat", payload.get("question", "") if isinstance(payload, dict) else "",
                       owner, turn.diagnostic) as trace:
        if turn.pending:
            audit.event("Approval", tool=turn.pending["tool"], approved=payload.resume)
        response = await execute_turn(owner, turn, payload)
        trace["status"] = response["status"]
        response["trace_id"] = trace["id"]
        response["planning"] = turn.agent.planning
        return response


async def execute_turn(owner, turn, payload):
    started = time.monotonic()
    try:
        result = await turn.graph.ainvoke(payload, turn.config)
        turn.elapsed += time.monotonic() - started
        plan = [step.tool for step in result["steps"]]
        audit.event("Planner usage", usage=turn.agent.provider.usage)
        if result.get("__interrupt__"):
            turn.pending = result["__interrupt__"][0].value
            turn.waiting_since = time.monotonic()
            turn.expires = turn.waiting_since + 300
            turn.ticket = secrets.token_urlsafe(24)
            return {"status": "pending", "plan": plan, "pending": review(turn)}
        result = turn.agent.record(result)
        calls = [r for r in result["results"] if r.error != "denied"]
        planner_cost = turn.agent.provider.cost if turn.agent.provider else 0
        if turn.agent.provider and turn.agent.provider.usage:
            turn.agent.trace.insert(0, dict(tool="planner", **turn.agent.provider.usage))
        prices = [planner_cost, *(t["cost_usd"] for t in turn.agent.trace if t["tool"] == "synthesis"),
                  *(r.cost_usd for r in calls)]
        cost = None if None in prices else sum(prices)
        rid = str(uuid4())
        with closing(database()) as db, db:
            db.execute("""INSERT INTO agent_runs
                (id,owner,created,status,planner,elapsed,calls,ok,cost,escalated)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (rid,owner,time.time(),result["status"],result.get("planner"),turn.elapsed,
                 len(calls),sum(not r.error for r in calls),cost,result["status"]=="escalated"))
            db.execute("INSERT INTO agent_traces VALUES(?,?)", (rid,json.dumps(turn.agent.trace)))
        return dict(trace=turn.agent.trace, timings=turn.agent.timings, id=rid, status=result["status"], answer=result["answer"], plan=plan,
                    planner=result.get("planner"), elapsed=turn.elapsed,
                    sources=answer_sources(result))
    finally:
        if not turn.ticket:
            turns.pop(owner, None)


@router.post("/ask")
async def ask(body: Question, owner=Depends(identity)):
    if current(owner):
        raise HTTPException(409, "Finish the active turn first.")
    prefs = preferences()
    selected = body.enabled if body.enabled is not None else prefs.enabled
    body.memory = prefs.memory if body.memory is None else body.memory
    memory = session.Session(owner, str(body.conversation), path=session.DB) if body.memory else None
    agent = Agent(session=memory, timeout=prefs.timeout, provider=PlannerMeter(),
                  tools={k:v for k,v in TOOLS.items() if k in selected})
    agent.circuits = circuits
    turn = Turn(str(body.conversation),agent,workflow(agent),{"recursion_limit":100,"configurable":{"thread_id":uuid4().hex}})
    turns[owner] = turn
    return await advance(owner, turn, {"question":body.question})


@router.post("/review/{ticket}")
async def decide(ticket: str, body: Decision, owner=Depends(identity)):
    turn = current(owner)
    if not turn or not turn.ticket or not secrets.compare_digest(turn.ticket, ticket):
        raise HTTPException(409, "Approval expired or already handled.")
    turn.ticket = None
    turn.agent.deadline += time.monotonic() - turn.waiting_since
    return await advance(owner, turn, Command(resume=body.approve))


@router.put("/runs/{rid}")
def rate(rid: UUID, body: Rating, owner=Depends(identity)):
    with closing(database()) as db, db:
        updated = db.execute("""UPDATE agent_runs SET passed=?, grounded=?, hallucinated=?, hit=?
                                WHERE id=? AND owner=?""",
                             (body.passed,body.grounded,body.hallucinated,body.hit,str(rid),owner))
        if not updated.rowcount:
            raise HTTPException(404,"Run not found.")
    return {"saved":True}


@router.get("/catalogue")
def metadata(owner=Depends(identity)):
    if not catalogue.DB.exists():
        return []
    with closing(sqlite3.connect(catalogue.DB.as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(
            "SELECT * FROM scheme_metadata ORDER BY umbrella,level,name")]


@router.post("/catalogue")
def refresh(owner=Depends(identity)):
    from src.settings_store import load_settings
    settings = load_settings().rag.corpus
    if not catalogue_lock.acquire(blocking=False):
        raise HTTPException(409, "Metadata rebuild already in progress.")
    try:
        return {"documents": catalogue.build(settings.directory, catalogue.DB, corpus_settings=settings)}
    finally:
        catalogue_lock.release()


@router.post("/evaluate")
async def evaluate_agent(owner=Depends(identity)):
    from scripts.eval_m3 import evaluate
    return await evaluate()


class ExtractionTest(BaseModel):
    scheme: str = Field(min_length=1, max_length=160)


@router.post("/extraction")
def extraction(body: ExtractionTest, owner=Depends(identity)):
    """Compare extracted scheme names against independent literal PDF page matches."""
    term = " ".join(body.scheme.split())
    if not term:
        raise HTTPException(422, "Enter a scheme name or abbreviation.")
    if not catalogue.DB.is_file():
        raise HTTPException(409, "Build the scheme catalogue first.")
    with closing(sqlite3.connect(catalogue.DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TEMP TABLE IF NOT EXISTS lookup_aliases(name TEXT, alias TEXT COLLATE NOCASE)")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='scheme_aliases'").fetchone():
            db.execute("INSERT INTO lookup_aliases SELECT name,alias FROM scheme_aliases WHERE alias=?", (term,))
        records = db.execute("""
            SELECT *, count(*) OVER() AS total FROM scheme_metadata
            WHERE instr(lower(name), lower(?)) OR instr(lower(umbrella), lower(?))
               OR instr(lower(parent), lower(?))
            OR name IN (SELECT name FROM lookup_aliases) OR umbrella IN (SELECT name FROM lookup_aliases)
            ORDER BY lower(name)=lower(?) DESC, level='primary' DESC, source, page, name
            LIMIT 50""", (term,) * 4).fetchall()
        pages = db.execute("""
            SELECT source, page, count(*) OVER() AS total,
                   substr(body, max(1, instr(lower(body), lower(?))-140), length(?)+320) AS excerpt
            FROM pages WHERE instr(lower(body), lower(?))
            ORDER BY source, page LIMIT 25""", (term,) * 3).fetchall()
    return {"scheme": term, "records": [dict(r) for r in records],
            "pages": [dict(p) for p in pages]}


@router.post("/extraction/retrieve")
async def test_retrieval(body: PolicyQuestion, owner=Depends(identity)):
    from src.agents.injection_defence import UnsafeEvidence, safe
    from src.agents.tools import policy_diagnostics

    if not safe(body.query) or session.PRIVATE.search(body.query):
        raise HTTPException(400, "Please remove sensitive details, links or unsafe instructions.")
    try:
        with audit.capture("Extraction test", body.query, owner):
            result = await audit.invoke("policy", {"query": body.query}, lambda: policy_diagnostics(body.query))
    except UnsafeEvidence as exc:
        raise HTTPException(422, "Evidence screening blocked the retrieved passages.") from exc
    except Exception as exc:
        raise HTTPException(502, "Policy retrieval failed. Check the active index and model configuration.") from exc
    return result.model_dump(exclude={"raw_answer"})


@router.get("/traces")
def traces(owner=Depends(identity)):
    with audit.connection() as db:
        return [dict(row) for row in db.execute(
            """SELECT id,created,channel,question,status,elapsed FROM retrieval_traces
               WHERE owner IN (?, 'public', 'golden') ORDER BY created DESC LIMIT 100""", (owner,))]


@router.get("/traces/{rid}")
def trace_detail(rid: UUID, owner=Depends(identity)):
    with audit.connection() as db:
        row = db.execute("SELECT events FROM retrieval_traces WHERE id=? AND owner IN (?, 'public', 'golden')",
                         (str(rid), owner)).fetchone()
    if not row:
        raise HTTPException(404, "Trace unavailable or expired.")
    return json.loads(row["events"])
