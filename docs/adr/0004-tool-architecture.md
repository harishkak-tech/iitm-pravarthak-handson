# ADR 0004 · M3 tool and agent architecture

**Status** — Implemented prototype, pending learner review. This is the agent decision. The earlier [semantic cache record](0004-semantic-answer-cache.md) belongs to the retrieval phase and remains at its historical path for compatibility.

## Context and decision

A top-k query can omit schemes. A text match can also suggest eligibility that the source never establishes. Use one decision maker and let employees inspect each result with its source. Keep the original policy path available and introduce four read-only integrations.

- SQLite combines page search with curated tags for people, households, groups, businesses, organizations and sectors. The register supports several entries per source and several tags per entry. Searching the whole index costs less than generating answers from each PDF but lexical matching misses synonyms and facts on separate pages.
- A decimal percentage calculator accepts explicit amounts and rates. It neither executes expressions nor decides eligibility.
- Tavily returns government-domain search leads. Google Places accepts a service and a PIN. Their results can change over time. Repeat calls have no intended write effects but may incur charges.

## Execution and review

One LangGraph agent serves the CLI, Agent chat, public chat and M3 golden runs. The OpenAI planner chooses tools. The policy tool returns ranked chunks and scores. A model that receives a finished answer per tool call cannot reliably identify gaps in the selected passages or coordinate citations across multiple searches. We retained the complete M2 pipeline as the baseline and for the isolated extraction test.

1. Plan up to five independent steps per round. For each policy search require a query, semantic, lexical or hybrid strategy, top-k and a rerank choice. Exact page and source filters may narrow configured scope. Top-k bounds returned chunks. Hybrid fusion and optional cross-encoder reranking can examine more candidates internally.
2. Validate each call. Require approval of the exact arguments for government web search (Tavily) and nearby services (Google Places) because these tools send data to external services. Policy retrieval, scheme discovery and benefit calculations run after validation at any routing confidence. Run 25 recorded 33 denied policy searches under the former confidence threshold, including 27 follow-ups. Removing this interruption allows uncertain searches to consume part of the bounded tool budget. Keep confidence in traces for evaluation. Unattended runs deny external requests. A refusal stops execution.
3. After a batch of policy or catalogue calls, present bounded observations to the planner. Its decision is either a terminal value (sufficient or insufficient) or an object containing one or more policy searches. The structured response schema enforces this choice so the model cannot send a terminal decision with searches or a retrieval decision without searches. A catalogue miss or empty retrieval can be retried with different parameters. A follow-up plan cannot dispatch external actions. Repeated identical searches are suppressed.
4. Interleave evidence by rank across searches and deduplicate by chunk ID. Generate once from the selected passages. Check citation IDs against the exact evidence shown. Return an abstention for missing evidence or rejected citations. Citation validity alone cannot establish factual accuracy. Keep independent calculator and external results separate.

Defaults allow 10 tool steps across five rounds, 20 returned chunks per search, 32,000 evidence characters and 120 seconds of active processing. Human approval time is excluded. The optional USD threshold applies between calls, including before synthesis. Unknown pricing stops further work when a threshold is set. In-flight requests can exceed it. Planner and synthesis requests are additional to tool counts. Read-only tools allow two transient retries. Three consecutive exhausted invocations open the circuit for 30 seconds before a single recovery probe. Timeouts bound the wait and cannot cancel work already running on another thread.

A PM-KISAN trace showed that assessment can declare coverage sufficient while synthesis still lacks the requested exclusion. LangGraph therefore routes missing evidence, generation abstention and citation rejection back to the same planner for policy-only searches within the original turn limits. The assessor can suggest searches. Only validated planner output can schedule them. This adds model calls and latency on recovery paths. Compare recovered answers, cost and latency on the same questions before changing budgets. Unsafe content and user denials never authorize a new external action.

The existing retrieval setting permits optional HyDE only on replanned M3 semantic and hybrid calls. Initial searches skip the additional model call. A model-generated passage can improve vocabulary alignment but can also bias retrieval. Keep BM25 and reranking on the original search query so exact terms survive. Keep the draft out of assessment evidence and answer generation. Use the per-search records to compare coverage, cost and latency against an unexpanded control. No external lookup tool is invoked by this option.

The trade-off is extra inference cost and latency for another opportunity to recover missing evidence. The same model can misjudge coverage repeatedly. Use the paired evaluation to measure whether these extra calls help. Record strategy changes, incomplete costs, abstentions and failed approvals alongside retrieval hits and judge results. No live improvement is assumed.

## Memory and security

The console now uses a 30-minute SQLite session with a ten-turn history and a compact structured summary. This replaces acronym-only memory. Session keys combine local username and session ID. A new scheme resets calculation parameters. Stateless mode and explicit clearing are available. Local plaintext storage is suitable only for fictional demonstrations.

The OpenAI planner proposes structured steps using the latest message and bounded session context. Local code validates tool names, schemas, confidence, external intent and calculation inputs. A failed request or invalid plan stops the turn before any tool runs. This keeps live routing consistent at the cost of provider dependency, latency and paid requests. Offline regression checks replay fixed tool calls to isolate validation, approvals and execution. No tool output can directly dispatch another tool.

Input screening precedes planning. Retrieved policy chunks pass a guard before prompt construction and the guarded path skips answer reuse. Existing prompt delimiters and citation checks separate evidence from instructions. Passages can inform the next retrieval proposal. Every new proposal passes the same schema, screening and approval checks. Tool results are screened before display. Pattern filters can miss obfuscation and reject legitimate documents containing contact details. Do not treat them as an authorization system.

## Browser integration

The protected admin workspace runs the same graph with a separate conversation namespace for each login. Public chat supplies bounded history from the browser and only enables policy retrieval. The single-turn /ask_rag endpoint remains available. A short-lived opaque ticket identifies the precise server-side checkpoint. Resume accepts a boolean decision only. One process owns the pending graphs, so deployments with multiple workers need shared checkpoint storage before serving this workflow. The dashboard separates operational measurements, manual judgments and offline probes.

## Revisit

Expand the register after specialist validation. Revisit the round and evidence limits when paired runs show missed sources, rising cost or high tail latency. Require authenticated review, privacy review and live provider evaluation before organizational use. Keep the existing RAG endpoint as the fallback for read-only policy questions.
