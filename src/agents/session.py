"""Bounded, owner-scoped conversation state for the local M3 console."""
import json
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from decimal import Decimal
from uuid import uuid4

from .catalogue import ROOT
from .injection_defence import safe

DB = ROOT / "data/agent_sessions.db"
SCHEME = re.compile(r"\b(?:PM-?[A-Z]{2,12}(?:-[UG])?|ADIP|AMRUT|CPGRAMS|Mission Shakti|Khelo India)\b", re.I)
PRIVATE = re.compile(r"\b(?:aadhaar|aadhar|account number|passport number|pan number|otp|private key|token|secret)\b|(?:\d[\s.-]*){10}", re.I)
AMOUNT = re.compile(r"(?:₹|rs\.?|inr|cost(?: is| of)?|amount(?: is)?|of)\s*([\d,]+(?:\.\d+)?)\s*(lakhs?|crores?)?\b(?!%)", re.I)
RATE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.I)


def fields(question, previous):
    context = dict(previous)
    scheme = SCHEME.search(question)
    if scheme and scheme[0].upper() != context.get("scheme"):
        context = {"scheme": scheme[0].upper()}
    for key, pattern in (("geography", r"\b(urban|rural)\b"),
                         ("beneficiary", r"\b(women entrepreneurs?|women|woman|farmers?|youth|students?|msmes?|men)\b")):
        matches = re.findall(pattern, question.lower())
        if matches:
            if context.get(key) != matches[-1]:
                context.pop("percent", None)
            context[key] = matches[-1]
    amount = AMOUNT.search(question) or re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*(lakhs?|crores?)\s*", question, re.I)
    if amount and not re.search(r"\b(?:near|nearby|office|pin)\b", question, re.I):
        number = amount[1].replace(",", "")
        unit = (amount[2] or "").lower()
        if number and len(number) < 15:
            value = Decimal(number) * (100000 if unit.startswith("lakh") else 10000000 if unit else 1)
            context["amount"] = str(value)
    rate = RATE.search(question)
    if rate:
        context["percent"] = rate[1]
    return context


class Session:
    def __init__(self, owner, session_id=None, path=DB, ttl=1800, clock=time.time):
        if not owner or ttl <= 0:
            raise ValueError("Owner and positive TTL required")
        self.id = session_id or uuid4().hex
        self.key = (owner, self.id)
        self.path, self.clock, self.ttl = path, clock, ttl
        with self.connection() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS agent_sessions(
                owner TEXT, sid TEXT, expires REAL, PRIMARY KEY(owner,sid));
            CREATE TABLE IF NOT EXISTS agent_messages(
                owner TEXT, sid TEXT, question TEXT, answer TEXT,
                FOREIGN KEY(owner,sid) REFERENCES agent_sessions ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS agent_session_context(
                owner TEXT, sid TEXT, summary TEXT, PRIMARY KEY(owner,sid),
                FOREIGN KEY(owner,sid) REFERENCES agent_sessions ON DELETE CASCADE);
            """)
        self.read()

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def read(self):
        with self.connection() as db:
            db.execute("DELETE FROM agent_sessions WHERE expires<=?", (self.clock(),))
            row = db.execute("SELECT summary FROM agent_session_context WHERE owner=? AND sid=?", self.key).fetchone()
            history = db.execute("SELECT question,answer FROM agent_messages WHERE owner=? AND sid=? ORDER BY rowid", self.key).fetchall()
        return json.loads(row[0]) if row else {}, history

    def clear(self):
        with self.connection() as db:
            db.execute("DELETE FROM agent_sessions WHERE owner=? AND sid=?", self.key)

    def save(self, question, answer, context):
        if not safe(question) or PRIVATE.search(question):
            return
        question = re.sub(r"\b[1-9]\d{5}\b", "[number]", question) if re.search(r"near|office|pin", question, re.I) else question
        if not safe(answer) or PRIVATE.search(answer):
            answer = "[withheld]"
        with self.connection() as db:
            db.execute("""INSERT INTO agent_sessions VALUES(?,?,?) ON CONFLICT(owner,sid)
                          DO UPDATE SET expires=excluded.expires""", (*self.key, self.clock()+self.ttl))
            db.execute("INSERT OR REPLACE INTO agent_session_context VALUES(?,?,?)",
                       (*self.key, json.dumps(context)))
            db.execute("INSERT INTO agent_messages VALUES(?,?,?,?)", (*self.key, question, answer[:800]))
            db.execute("""DELETE FROM agent_messages WHERE owner=? AND sid=? AND rowid NOT IN
                        (SELECT rowid FROM agent_messages WHERE owner=? AND sid=? ORDER BY rowid DESC LIMIT 10)""",
                       self.key*2)


def context_payload(context, history):
    # Conservative upper bound for byte-level BPE. No tokenizer download needed.
    payload = {"summary": context, "history": []}
    for pair in reversed(history):
        payload["history"].insert(0, pair)
        if len(json.dumps(payload).encode()) > 2000:
            payload["history"].pop(0)
            break
    return payload
