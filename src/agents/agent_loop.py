"""LangGraph nodes for a single agent with bounded, evidence-driven retrieval."""
import asyncio
import time
from dataclasses import dataclass, replace
from uuid import uuid4
from typing import TypedDict

import httpx
from pydantic import ValidationError

from src import retrieval_trace as audit
from src.agent_prompts import SCOPE_REPLY
from .hitl import approval
from .injection_defence import safe, UnsafeEvidence
from .planner import Step
from .dynamic import EvidenceAssessment, RetrieveMore, PlanningError, prepare_turn, PlannerMeter, validate, validation_fields
from . import retrieval
from .tools import TOOLS, Result, RetrievalQuery


class State(TypedDict, total=False):
    context: dict
    history: list
    planner: str
    question: str
    steps: list[Step]
    results: list[Result]
    approval: dict | None
    allowed: bool
    status: str
    rounds: int
    final: dict
    assessments: list[dict]
    suggestions: list[dict]
    answer: str


@dataclass
class Circuit:
    failures: int = 0
    until: float = 0
    probing: bool = False


def answer_sources(state):
    """Only expose references for content included in the final answer."""
    if state["status"] != "completed":
        return []
    refs = list(state.get("final", {}).get("sources", []))
    for step, result in zip(state["steps"], state["results"]):
        if step.tool == "policy" or (step.tool == "discover_schemes" and state.get("final")):
            continue
        refs.extend(result.sources)
    return list(dict.fromkeys(refs))


class Agent:
    def __init__(self, tools=None, timeout=30, clock=time.monotonic, *, session=None, provider=None, settings=None,
                 progress=None):
        # Public progress carries only stage names and counts, never diagnostic traces.
        self.progress = progress or (lambda stage, passages=None: None)
        self.trace = []
        self.planning = {}
        self.log_context = {"id": str(uuid4())}
        self.attempts = 0
        from src.settings_store import load_settings
        self.settings = settings or load_settings()
        self.limits = self.settings.agent
        self.hyde_draft = None
        self.snapshot = None
        self.intervals = []
        self.timings = []
        self.session, self.provider = session, provider or PlannerMeter()
        self.tools = dict(TOOLS if tools is None else tools)
        if self.tools.get("policy") is TOOLS["policy"]:
            self.tools["policy"] = replace(TOOLS["policy"], run=lambda args: retrieval.search(args,self))
        self.timeout = timeout
        self.clock = clock
        self.circuits = {name: Circuit() for name in self.tools}

    @property
    def hyde_available(self):
        return self.settings.rag.retrieval.hypothetical_retrieval_enabled and not self.settings.use_fake

    def remaining(self):
        return max(0., self.deadline - time.monotonic())

    def exhausted(self, extra_cost=0.):
        cap = self.limits.max_cost_usd
        costs = [extra_cost, getattr(self.provider,"cost",0)] + [t.get("cost_usd",0) for t in self.trace]
        return not self.remaining() or (cap is not None and (None in costs or sum(costs) >= cap))

    def bounded(self, steps, previous=()):
        seen, result = set(), []
        for i, step in enumerate([*previous,*steps]):
            if step.tool == "policy":
                args = RetrievalQuery.model_validate(step.args)
                args.top_k = min(args.top_k, self.limits.max_top_k)
                args.query = " ".join(args.query.split())
                # Only replanning extends a prior plan. Enforce this for custom
                # providers too, including every search in a multi-call first round.
                if not previous or not self.hyde_available or args.strategy == "lexical":
                    args.use_hyde = False
                step = step.model_copy(update={"args": args.model_dump(exclude_none=True)})
                signature = args.model_dump_json().casefold()
                if signature in seen:
                    continue
                seen.add(signature)
            if i >= len(previous):
                result.append(step)
        return result[:self.limits.max_calls-len(previous)]

    @audit.timed_node("Planning")
    async def prepare(self, state):
        self.timings.clear()
        self.progress("planning")
        self.trace.clear()
        self.intervals.clear()
        self.deadline = time.monotonic() + self.limits.deadline_seconds
        self.snapshot = None
        self.log_context = {"id": str(uuid4())}
        self.planning = {}
        if isinstance(self.provider, PlannerMeter):
            self.provider.cost, self.provider.usage = 0., None
            self.provider.planner_prompt = self.limits.planner_system_prompt
            self.provider.assessment_prompt = self.limits.assessment_system_prompt
            self.provider.planning = self.planning
            self.provider.log_context = self.log_context
        try:
            steps, context, history, planner, response = await asyncio.wait_for(
                prepare_turn(state["question"], self.session, self.provider, self.tools, self.limits),
                self.remaining())
            if planner == "out_of_scope":
                return {"steps": [], "results": [], "status": "completed", "planner": "model",
                        "answer": SCOPE_REPLY, "final": {"reason": "out_of_scope", "sources": []}}
            steps = self.bounded(steps)
            audit.plan(steps, planner)
            if any(step.tool not in self.tools for step in steps):
                raise ValueError("A required tool is disabled. Check the agent settings.")
            if response:
                return {"steps": [], "results": [], "status": "clarify" if planner == "clarify" else "completed",
                        "answer": response, "context": context, "planner": planner}
        except TimeoutError:
            return {"steps": [], "results": [], "status": "blocked", "answer": "Planning timed out."}
        except PlanningError as exc:
            cause = exc.__cause__
            failure = dict(error=type(cause).__name__,
                           fields=validation_fields(cause, self.planning.get("proposals", [])))
            if type(cause) is ValueError and str(cause) in {
                "Unsafe arguments", "Unexpected calculation", "Unconfirmed numbers",
                "Unexpected search", "Missing explicit PIN", "Invalid step", "Invalid plan",
            }:
                failure["reason"] = str(cause)
            self.planning["failure"] = failure
            audit.agent_event("Planning failed", self.log_context, **failure)
            return {"steps": [], "results": [], "status": "blocked", "planner": "model",
                    "answer": str(exc)}
        except ValueError as exc:
            message = str(exc) if type(exc) is ValueError else "Invalid tool parameters."
            return {"steps": [], "results": [], "status": "blocked", "answer": message}
        return {"rounds": 1, "context": context, "history": history, "planner": planner, "steps": steps, "results": [], "status": "running"}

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
            for retry in range(self.limits.max_retries+1):
                if self.exhausted():
                    return failure("budget_exhausted")
                self.attempts = retry + 1
                if step.tool == "policy":
                    self.progress("retrying" if retry else "searching")
                try:
                    result = await audit.invoke(step.tool, step.args,
                        lambda: asyncio.wait_for(tool.call(step.args), min(self.timeout, self.remaining())),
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
                if not tool.idempotent or retry == self.limits.max_retries:
                    break
                with audit.measure("Retry delay"):
                    await asyncio.sleep(0.1 * 2**retry)
            breaker.failures += 1
            if breaker.failures >= 3:
                breaker.until = self.clock() + 30
            return failure("unavailable")
        finally:
            breaker.probing = False

    @audit.timed_node("Tool")
    async def execute(self, state):
        results = state["results"]
        step = state["steps"][len(results)]
        self.attempts = 0
        started = time.perf_counter()
        # One draft per policy step, even if a transient search failure triggers a retry.
        self.hyde_draft = None
        # Keep follow-ups and multi-part plans focused on their individual subqueries.
        self.original_query = (state["question"] if state["rounds"] == 1 and
                               len(state["steps"]) == 1 and step.tool == "policy" else None)
        try:
            result = await self.call(step) if state["allowed"] else failure("denied")
            if self.hyde_draft and not result.hyde:
                # Preserve draft diagnostics even when retrieval subsequently fails.
                result.hyde = self.hyde_draft[1]
                result.cost_usd = result.hyde["cost_usd"]
        finally:
            self.hyde_draft = None
        ended = time.perf_counter()
        if step.tool == "policy" and self.attempts:
            self.intervals.append(("retrieval", started, ended))
        self.trace.append(dict(tool=step.tool, elapsed=round(ended-started, 4),
                               attempts=self.attempts, outcome=result.error or "ok",
                               cost_usd=result.cost_usd, sources=len(result.sources),
                               confidence=step.confidence))
        if step.tool == "policy":
            self.trace[-1].update(
                quarantined=result.quarantined, hyde=result.hyde,
                retrieved_ids=[audit.clean(h["chunk_id"]) for h in result.hits],
                selected_ids=[audit.clean(h["chunk_id"]) for h in result.evidence],
            )
        audit.event("Tool result", **self.trace[-1])
        status = "running"
        catalogue_miss = (step.tool == "discover_schemes" and result.error == "no_match"
                          and "policy" in self.tools)
        if result.error and not catalogue_miss:
            status = "escalated"
        elif len(results) + 1 == len(state["steps"]):
            status = "completed"
        return {"results": results + [result], "status": status}

    @audit.timed_node("Evidence assessment")
    async def assess(self, state):
        """Week 16 observation loop with Week 17 bounded reflection."""
        steps = state["steps"]
        remaining = self.limits.max_calls - len(steps)
        failures = []
        details = {"retries": 0}
        def decision(action, **fields):
            item = dict(round=state["rounds"], decision=action, **fields)
            item.update(details, failures=failures)
            audit.agent_event("Assessment", self.log_context, **item)
            return {"status":"completed", "assessments":[*state.get("assessments", []), item]}

        if not remaining or state["rounds"] >= self.limits.max_rounds or self.exhausted():
            return decision("stop at limit")
        evidence = retrieval.collect(state["results"], self.limits.evidence_chars)
        self.progress("assessing", len(evidence))
        payload = dict(phase="assess", round=state["rounds"], question=state["question"], enabled_tools=["policy"],
                       summary=state["context"], history=state["history"], remaining_calls=min(5,remaining),
                       max_top_k=self.limits.max_top_k, hyde_available=False,
                       searches=[dict(args=s.args, retrieved=len(r.hits), hyde_used=r.hyde.get("used", False),
                                      passage_ids=[h["chunk_id"] for h in r.evidence])
                                 for s,r in zip(steps,state["results"]) if s.tool=="policy"],
                       catalogue=[r.text[:2500] for s,r in zip(steps,state["results"])
                                  if s.tool=="discover_schemes"],
                       evidence=[{"id":h["chunk_id"], "source":h["source"],
                                  "page":(h.get("metadata") or {}).get("page"),
                                  "text":h["text"]} for h in evidence])
        payload["require_recovery"] = state["rounds"] == 1 and bool(payload["searches"])
        details["require_recovery"] = payload["require_recovery"]
        retries = min(1, self.limits.max_retries)
        for attempt in range(retries + 1):
            try:
                with audit.measure("Assessment attempt", attempt=attempt + 1):
                    raw = await asyncio.wait_for(self.provider(payload), self.remaining())
                if isinstance(raw, EvidenceAssessment):
                    requests = raw.decision.retrieve_more if isinstance(raw.decision, RetrieveMore) else []
                    details.update(coverage="retrieve_more" if requests else raw.decision,
                                   requested_searches=len(requests),
                                   missing_information=[audit.clean(x) for x in raw.missing_information])
                    if raw.decision == "insufficient":
                        return {**decision("insufficient", passages=len(evidence)),
                                "status": "replan", "suggestions": []}
                    if raw.decision == "unsafe_or_out_of_scope":
                        result = decision("insufficient", passages=len(evidence))
                        result.update(answer=SCOPE_REPLY,
                                      final={"reason":"unsafe_or_out_of_scope", "sources":[]})
                        return result
                    raw = [dict(tool="policy", **r.model_dump(exclude_none=True))
                           for r in requests]
                if isinstance(raw, list) and any(
                        isinstance(x, dict) and x.get("tool") != "policy" for x in raw):
                    raise ValueError("Only policy searches allowed")
                extra = validate(raw, state["question"], state["context"]) if raw != [] else []
                break
            except Exception as exc:
                fields = validation_fields(exc)
                error = dict(attempt=attempt + 1, error=type(exc).__name__, fields=fields)
                failures.append(error)
                audit.agent_event("Assessment failed", self.log_context, **error)
                if isinstance(exc, ValidationError) and not self.exhausted():
                    if attempt < retries:
                        details["retries"] += 1
                        payload["validation_errors"] = fields
                        audit.agent_event("Assessment retry", self.log_context, attempt=attempt + 2)
                        continue
                    if evidence and any(s.tool == "policy" for s in steps):
                        return decision("fallback", passages=len(evidence))
                return {**decision("blocked", passages=len(evidence)), "status":"blocked",
                        "answer":"Evidence assessment failed. Please retry."}
        if not extra:
            if not evidence and payload["searches"] and not any(r.quarantined for r in state["results"]):
                return {**decision("empty evidence", passages=0), "status":"replan", "suggestions":[]}
            return decision("finalize", passages=len(evidence))
        return {**decision("retrieve", passages=len(evidence)), "status":"replan",
                "suggestions":[{k: v for k, v in step.args.items() if k != "use_hyde"} for step in extra]}

    @audit.timed_node("Replanning")
    async def replan(self, state):
        """Call the same planner without resetting the turn, deadline or evidence."""
        previous = state["steps"]
        remaining = self.limits.max_calls - len(previous)
        assessment = state["assessments"][-1]
        final = state.get("final") or {}
        reason = final.get("reason", "assessment_" + assessment["decision"])
        # Only completed searches in separate rounds count as a retry.
        retried = state["rounds"] > 1 and sum(
            s.tool == "policy" and not r.error for s, r in zip(previous, state["results"])
        ) >= 2

        def stop(outcome, error=None):
            audit.agent_event("Replan stopped", self.log_context, outcome=outcome, error=error)
            if error:
                return {"status":"blocked", "answer":"Retrieval replanning failed. Please retry.",
                        "final":{"reason":"replan_failed", "sources":[]}}
            if not retried:
                return {"status":"escalated", "answer":"I couldn't complete a follow-up search. Please retry.",
                        "final":{"reason":"recovery_incomplete", "sources":[]}}
            return {"status":"completed", "answer": "I don't know.",
                    "final":final or {"reason":"evidence_insufficient", "sources":[]}}

        if ("policy" not in self.tools or remaining <= 0 or
                state["rounds"] >= self.limits.max_rounds or self.exhausted()):
            return stop("limit")
        self.progress("replanning")
        payload = dict(
            phase="replan", question=state["question"], summary=state["context"],
            history=state["history"], enabled_tools=["policy"], round=state["rounds"]+1,
            remaining_calls=min(remaining, 5), remaining_rounds=self.limits.max_rounds-state["rounds"],
            remaining_seconds=round(self.remaining(), 2), max_top_k=self.limits.max_top_k,
            hyde_available=self.hyde_available, reason=reason,
            evidence_ids=[audit.clean(h["chunk_id"]) for h in
                          retrieval.collect(state["results"], self.limits.evidence_chars)],
            missing_information=assessment.get("missing_information", []),
            suggestions=state.get("suggestions", []),
            searches=[dict(args=s.args, passage_ids=[audit.clean(h["chunk_id"]) for h in r.hits],
                           hyde_used=r.hyde.get("used", False))
                      for s,r in zip(previous, state["results"]) if s.tool == "policy"])
        audit.agent_event("Replan", self.log_context, reason=reason, round=payload["round"],
                          remaining_calls=remaining, remaining_rounds=payload["remaining_rounds"])
        try:
            raw = await asyncio.wait_for(self.provider(payload), self.remaining())
            proposed = [] if raw == [] else validate(raw, state["question"], state["context"])
            if any(step.tool != "policy" for step in proposed):
                raise ValueError("Recovery only allows policy searches")
            extra = self.bounded(proposed, previous)
            if not extra and not retried:
                # A duplicate or empty plan is not a search. Prefer the assessor's
                # targeted suggestion, then try unfiltered original wording.
                candidates = list(payload["suggestions"])
                for strategy in ("lexical", "hybrid"):
                    candidates.append(dict(query=state["question"], strategy=strategy,
                                           rerank=False, top_k=self.limits.max_top_k))
                for args in candidates:
                    query = args["query"]
                    if len(query.strip()) < 2:
                        continue
                    fallback = dict(tool="policy", confidence=1., args=args)
                    extra = self.bounded(validate([fallback], state["question"], state["context"]), previous)
                    if extra:
                        break
        except Exception as exc:
            return stop("failed", type(exc).__name__)
        if not extra:
            return stop("duplicate")
        if self.exhausted():
            return stop("limit")
        audit.plan(extra, "replan")
        update = {"status":"running", "steps":previous+extra, "rounds":state["rounds"]+1,
                  "suggestions":[]}
        if final:
            update.update(answer="", final={})
        return update

    @audit.timed_node("Answer synthesis")
    async def synthesize(self, state):
        evidence = retrieval.collect(state["results"], self.limits.evidence_chars)
        queries = [s.args["query"] for s in state["steps"] if s.tool=="policy"]
        if not evidence and not any(r.hits for r in state["results"]) and any(r.quarantined for r in state["results"]):
            return {"status":"blocked", "answer":"No safe passages available."}
        if state["assessments"][-1].get("coverage") == "unsafe_or_out_of_scope":
            return {}
        if not evidence or state["assessments"][-1]["decision"] == "insufficient":
            return {"status":"replan", "final":{"reason":"evidence_insufficient","sources":[]}}
        if self.exhausted():
            return {"status":"escalated", "answer":"Execution budget exhausted before synthesis."}
        self.progress("generating")
        try:
            started = time.perf_counter()
            final = await asyncio.wait_for(retrieval.synthesize(
                state["question"],queries,evidence,self.settings),self.remaining())
        except Exception as exc:
            audit.event("Synthesis failed", error=type(exc).__name__)
            return {"status":"escalated","answer":"Answer generation failed. Please retry."}
        self.intervals.append(("generation",started,time.perf_counter()))
        final["evidence"] = evidence
        self.trace.append(dict(tool="synthesis",cost_usd=final["cost"],elapsed=final["elapsed"],
                               outcome=final["reason"]))
        audit.agent_event("Synthesis", self.log_context, outcome=final["reason"],cost_usd=final["cost"],
                    evidence=[audit.clean(h["chunk_id"]) for h in evidence],
                    citations=[audit.clean(ref) for ref in final["sources"]])
        result = {"answer":final["content"], "final":final}
        if final["reason"] == "unsafe_output":
            result["answer"] = "Unsafe output withheld."
        if final["reason"] in ("evidence_insufficient", "citation_rejected"):
            result["status"] = "replan"
        return result

    @audit.timed_node("Output checks")
    async def finish(self, state):
        if not state["steps"] or (state.get("answer") and state["status"]!="completed"):
            return {"answer": state["answer"]}
        parts = []
        if state.get("final"):
            parts.append(state["answer"])
        for step, result in zip(state["steps"], state["results"]):
            if step.tool=="policy" or (step.tool=="discover_schemes" and state.get("final")):
                continue
            if not safe(result.text):
                return {"status":"blocked","answer":"Unsafe output withheld."}
            parts.append(f"{step.tool}: {result.text}")
        if state["status"]=="escalated":
            parts.append("Stopped. Review the unresolved step with a specialist.")
        return {"answer":"\n\n".join(parts)}

    async def run(self, question, approve=lambda request: False):
        from .workflow import run_graph
        return await run_graph(question, self, approve)

    def record(self, state):
        if (self.session and state["status"] in ("completed", "clarify")
                and state.get("final", {}).get("reason") not in ("out_of_scope", "unsafe_or_out_of_scope")):
            context = state["context"]
            if state["steps"]:
                context["intent"] = state["steps"][-1].tool
            self.session.save(state["question"], state["answer"], context)
        return state


def failure(reason):
    return Result(text=f"Step unavailable ({reason}).", error=reason, confidence=0, cost_usd=None)
