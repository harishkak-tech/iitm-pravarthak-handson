"""Bounded Python execution loop and shared W14 reliability policies."""
import asyncio
import time
from dataclasses import dataclass
from uuid import uuid4
from typing import TypedDict

import httpx

from src import retrieval_trace as audit
from .hitl import approval
from .injection_defence import safe, UnsafeEvidence
from .planner import Step
from .dynamic import PlanningError, prepare_turn, propose
from .tools import TOOLS, Result


class State(TypedDict, total=False):
    context: dict
    planner: str
    question: str
    steps: list[Step]
    results: list[Result]
    approval: dict | None
    allowed: bool
    status: str
    answer: str


@dataclass
class Circuit:
    failures: int = 0
    until: float = 0
    probing: bool = False


class Agent:
    def __init__(self, tools=None, timeout=30, clock=time.monotonic, *, session=None, provider=propose):
        self.trace = []
        self.log_context = {"id": str(uuid4())}
        self.attempts = 0
        self.session, self.provider = session, provider
        self.tools = tools if tools is not None else TOOLS
        self.timeout = timeout
        self.clock = clock
        self.circuits = {name: Circuit() for name in self.tools}

    async def prepare(self, state):
        self.trace.clear()
        self.log_context = {"id": str(uuid4())}
        try:
            steps, context, planner, response = await prepare_turn(state["question"], self.session, self.provider, self.tools)
            audit.plan(steps, planner)
            if any(step.tool not in self.tools for step in steps):
                raise ValueError("A required tool is disabled. Check the agent settings.")
            if response:
                return {"steps": [], "results": [], "status": "clarify" if planner == "clarify" else "completed",
                        "answer": response, "context": context, "planner": planner}
        except PlanningError as exc:
            return {"steps": [], "results": [], "status": "blocked", "planner": "model",
                    "answer": str(exc)}
        except ValueError as exc:
            message = str(exc) if type(exc) is ValueError else "Invalid tool parameters."
            return {"steps": [], "results": [], "status": "blocked", "answer": message}
        return {"context": context, "planner": planner, "steps": steps, "results": [], "status": "running"}

    def review(self, state):
        step = state["steps"][len(state["results"])]
        return {"approval": approval(step, self.tools[step.tool])}

    async def call(self, step):
        tool = self.tools[step.tool]
        breaker = self.circuits[step.tool]
        if self.clock() < breaker.until or breaker.probing:
            return failure("circuit_open")
        breaker.probing = bool(breaker.until)
        try:
            for retry in range(3):
                self.attempts = retry + 1
                try:
                    result = await audit.invoke(step.tool, step.args,
                        lambda: asyncio.wait_for(tool.call(step.args), self.timeout),
                        attempt=self.attempts, fallback=self.log_context)
                    breaker.failures = breaker.until = 0
                    return result
                except UnsafeEvidence:
                    return failure("unsafe_content")
                except KeyError:
                    return failure("configuration_or_response")
                except FileNotFoundError:
                    return failure("index_missing")
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code < 500 and exc.response.status_code != 429:
                        return failure("provider_rejected")
                except (TimeoutError, httpx.TransportError):
                    pass
                except Exception:
                    return failure("execution_failed")
                if not tool.idempotent or retry == 2:
                    break
                await asyncio.sleep(0.1 * 2**retry)
            breaker.failures += 1
            if breaker.failures >= 3:
                breaker.until = self.clock() + 30
            return failure("unavailable")
        finally:
            breaker.probing = False

    async def execute(self, state):
        results = state["results"]
        step = state["steps"][len(results)]
        self.attempts = 0
        started = time.perf_counter()
        result = await self.call(step) if state["allowed"] else failure("denied")
        self.trace.append(dict(tool=step.tool, elapsed=round(time.perf_counter()-started, 4),
                               attempts=self.attempts, outcome=result.error or "ok",
                               cost_usd=result.cost_usd, sources=len(result.sources),
                               confidence=step.confidence))
        audit.event("Tool result", **self.trace[-1])
        status = "running"
        if (result.error == "insufficient_evidence" and len(state["steps"]) > 1
                and all(s.tool == "policy" for s in state["steps"])):
            if len(results) + 1 == len(state["steps"]):
                status = "completed" if any(not r.error for r in results) else "escalated"
        elif result.error:
            status = "escalated"
        elif len(results) + 1 == len(state["steps"]):
            status = "completed"
        return {"results": results + [result], "status": status}

    @staticmethod
    def finish(state):
        if not state["steps"]:
            return {"answer": state["answer"]}
        parts = []
        for step, result in zip(state["steps"], state["results"]):
            if not safe(result.text):
                return {"status": "blocked", "answer": "Unsafe output withheld."}
            label = step.args["query"] if step.tool == "policy" and len(state["steps"]) > 1 else step.tool
            parts.append(f"{label}: {result.text}")
        if state["status"] == "escalated":
            parts.append("Stopped. Review the unresolved step with a specialist.")
        return {"answer": "\n\n".join(parts)}

    async def run(self, question, approve=lambda request: False):
        state = State(question=question)
        state.update(await self.prepare(state))
        for _ in state["steps"]:
            request = self.review(state)["approval"]
            state["allowed"] = request is None or approve(request) is True
            state.update(await self.execute(state))
            if state["status"] != "running":
                break
        state.update(self.finish(state))
        return self.record(state)

    def record(self, state):
        if self.session and state["status"] in ("completed", "clarify"):
            context = state["context"]
            if state["steps"]:
                context["intent"] = state["steps"][-1].tool
            self.session.save(state["question"], state["answer"], context)
        return state


def failure(reason):
    return Result(text=f"Step unavailable ({reason}).", error=reason, confidence=0, cost_usd=None)
