"""Bounded Python execution loop and shared W14 reliability policies."""
import asyncio
import time
from dataclasses import dataclass
from typing import TypedDict

import httpx

from .hitl import approval
from .injection_defence import safe, UnsafeEvidence
from .planner import Step, plan
from .tools import TOOLS, Result


class State(TypedDict, total=False):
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
    def __init__(self, tools=None, timeout=30, clock=time.monotonic):
        self.tools = tools if tools is not None else TOOLS
        self.timeout = timeout
        self.clock = clock
        self.circuits = {name: Circuit() for name in self.tools}

    @staticmethod
    def prepare(state):
        try:
            steps = plan(state["question"])
        except ValueError as exc:
            message = str(exc) if type(exc) is ValueError else "Invalid tool parameters."
            return {"steps": [], "results": [], "status": "blocked", "answer": message}
        return {"steps": steps, "results": [], "status": "running"}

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
                try:
                    result = await asyncio.wait_for(tool.call(step.args), self.timeout)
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
        result = await self.call(step) if state["allowed"] else failure("denied")
        status = "running"
        if result.error:
            status = "escalated"
        elif len(results) + 1 == len(state["steps"]):
            status = "completed"
        return {"results": results + [result], "status": status}

    @staticmethod
    def finish(state):
        if state["status"] == "blocked":
            return {"answer": state["answer"]}
        parts = []
        for step, result in zip(state["steps"], state["results"]):
            if not safe(result.text):
                return {"status": "blocked", "answer": "Unsafe output withheld."}
            parts.append(f"{step.tool}: {result.text}")
        if state["status"] == "escalated":
            parts.append("Stopped. Review the unresolved step with a specialist.")
        return {"answer": "\n\n".join(parts)}

    async def run(self, question, approve=lambda request: False):
        state = State(question=question)
        state.update(self.prepare(state))
        for _ in state["steps"]:
            request = self.review(state)["approval"]
            state["allowed"] = request is None or approve(request) is True
            state.update(await self.execute(state))
            if state["status"] != "running":
                break
        state.update(self.finish(state))
        return state


def failure(reason):
    return Result(text=f"Step unavailable ({reason}).", error=reason, confidence=0, cost_usd=None)
