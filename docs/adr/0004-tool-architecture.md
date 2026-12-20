# ADR 0004 · M3 tool and agent architecture

**Status** — Implemented prototype, pending learner review. This is the agent decision. The earlier [semantic cache record](0004-semantic-answer-cache.md) belongs to the retrieval phase and remains at its historical path for compatibility.

## Context and decision

A top-k query can omit schemes. A text match can also suggest eligibility that the source never establishes. Use one decision maker and let employees inspect each result with its source. Keep the original policy path available and introduce four read-only integrations.

- SQLite combines page search with curated tags for people, households, groups, businesses, organizations and sectors. The register supports several entries per source and several tags per entry. Searching the whole index costs less than generating answers from each PDF but lexical matching misses synonyms and facts on separate pages.
- A decimal percentage calculator accepts explicit amounts and rates. It neither executes expressions nor decides eligibility.
- Tavily returns government-domain search leads. Google Places accepts a service and a PIN. Their results can change over time. Repeat calls have no intended write effects but may incur charges.

## Execution and review

We rejected keyword routing because it required maintaining phrase lists for each tool and handled unfamiliar wording poorly. A raw Python loop demonstrates bounded execution. LangGraph adds visible state transitions, interruption and resumption. Both share validation, one tool registry and error handling. A failed step stops subsequent work except when a policy-only plan returns insufficient evidence for one independent search. The remaining schemes still receive separate searches. The console presents results separately so that search titles cannot silently override policy evidence.

A plan contains at most five steps. Transient transport errors, timeouts, rate limits and server errors can trigger two retries for read-only tools. Three consecutive exhausted invocations open the circuit for 30 seconds. One trial tests recovery. Timeouts bound the coroutine wait, not work already running in another thread. Production use would need provider-specific budgets and persistent telemetry.

External lookups and route confidence below 0.7 require explicit local review. Confidence is a routing heuristic, not a probability that the answer is true. Missing evidence stops the workflow for specialist review. LangGraph resumes a single pending step within the same local turn. No cross-process checkpoint sharing is permitted.

## Memory and security

The console now uses a 30-minute SQLite session with a ten-turn history and a compact structured summary. This replaces acronym-only memory. Session keys combine local username and session ID. A new scheme resets calculation parameters. Stateless mode and explicit clearing are available. Local plaintext storage is suitable only for fictional demonstrations.

The OpenAI planner proposes structured steps using the latest message and bounded session context. Local code validates tool names, schemas, confidence, external intent and calculation inputs. A failed request or invalid plan stops the turn before any tool runs. This keeps live routing consistent at the cost of provider dependency, latency and paid requests. Offline regression checks replay fixed tool calls to isolate validation, approvals and execution. No tool output can directly dispatch another tool.

Input screening precedes planning. Retrieved policy chunks pass a guard before prompt construction and the guarded path skips answer reuse. Existing prompt delimiters and citation checks separate evidence from instructions. Retrieved content cannot alter the execution plan. Tool results are screened before display. Pattern filters can miss obfuscation and reject legitimate documents containing contact details. Do not treat them as an authorization system.

## Browser integration

The protected admin workspace runs the same graph with a separate conversation namespace for each login. The public Q&A interface remains stateless. A short-lived opaque ticket identifies the precise server-side checkpoint. Resume accepts a boolean decision only. One process owns the pending graphs, so deployments with multiple workers need shared checkpoint storage before serving this workflow. The dashboard separates operational measurements, manual judgments and offline probes.

## Revisit

Expand the register after specialist validation. Consider more flexible planning if routing tests reveal missed intents. Require authenticated review, privacy review and live provider evaluation before organizational use. Keep the existing RAG endpoint as the fallback for read-only policy questions.
