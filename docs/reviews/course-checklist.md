# Capstone submission checklist · M1–M4

**Assessment basis** — All four *Capstone Milestone N* project documents and their four *Learner Guides*, supplied on 18 December 2026. The project deliverables and submission trees define the paths below. Guide examples are guidance. This checklist replaces the earlier percentage estimates. An unchecked item includes partial implementations where the complete requirement is still open.

## M1 · Week 5 · Scope and contract need revision

The instructor approved the government-policy domain according to the learner. Public-source eligibility remains unconfirmed. The [corpus verification](m1-corpus-verification.md) found only 3 of 36 searchable files within the word range. Selecting a subset of whole files cannot satisfy the minimum.

- [ ] **Scope and rights.** Document permission, internal owner, topic and word count for each of 10–30 documents, 500–3,000 words apiece. Use multiple clusters with at least five documents per major topic. Confirm 16 specific answerable tasks before locking scope.
- [ ] **Framing.** Revise [ADR 0001](../adr/0001-capstone-framing.md) with the learner's context, problem, scope, stakeholders, technology, at least two rejected alternatives and trade-offs. Provide three sponsor KPIs with numeric baselines, targets and business reasoning. The current proposals lack measured baselines.
- [ ] **Stakeholders.** Complete the [stakeholder map](../stakeholder-map.md) with 3–5 named personas. M1 guide FAQ permits AI help with structure and phrasing only for the map and ADR substance.
- [ ] **API.** Complete [ADR 0002](../adr/0002-api-contract.md). The existing [batch ADR](../adr/0002-pipeline-foundation.md) covers a separate decision. [api/main.py](../../api/main.py) streams plain text on POST /ask. Its Answer model lacks confidence and schema_version. Add the required src/api/main.py, bearer authentication, request logging and cost middleware, placeholder mode and src/pipeline/models.py. Extend [API tests](../../tests/test_api.py) for authentication, the JSON schema, middleware and failures. Preserve existing clients during migration.
- [ ] **Golden set.** Supply data/golden_set_full.jsonl with 20 human-authored rows containing id, question, ideal_answer, tags and difficulty. Eight easy single-document, eight medium cross-document, four deliberately unsupported hard cases. Write ideal answers from scratch and verify them personally. The guide excludes edited AI drafts. Neither the legacy 126 nor the 400 answerable rows substitutes for this file.
- [ ] **Baseline.** Implement scripts/run_rag_eval.py and save the result of `python scripts/run_rag_eval.py --fake --label baseline` on the 20 cases. This checks the harness, not answer quality or sponsor baselines.
- [ ] **DR1_OnePager.pdf.** Write 400–500 words covering product, users, architecture, KPI targets, trade-offs and uncertainties. The [planning sheet](../milestones/M1/DR1-planning-sheet.pdf) and [walkthrough](../milestones/M1/10-design-review.md) are preparation aids only.

## M2 · Week 12 · Reuse the pipeline and close specification gaps

- [x] Found retrieval, context injection, source references, configurable chunking, sentence transformers, BM25, dense fusion, reranking, Qdrant snapshot handling and semantic answer caching in [pipeline code](../../src/pipeline/pipeline.py) and related modules.
- [ ] **M2 deliverables 1–5.** Provide src/rag/naive_rag.py, chunker.py, embeddings.py, store.py and retriever.py with tests. Verify sentence boundaries, metadata, overlap and top-k. Add OpenAI embeddings with fallback and cost tracking. Compare cost against hit rate. The project specifies Chroma while the guide calls it the default. Implement the Chroma path or confirm a Qdrant substitution with the instructor. Keep the existing implementation available.
- [ ] **Lifecycle.** Provide src/rag/cache.py and scripts/kb_add.py, kb_update.py, kb_delete.py. Verify query embedding reuse, expiry and invalidation after each operation. The [answer cache](../adr/0004-semantic-answer-cache.md) stores a different result.
- [ ] **Evaluation.** Reuse M1's corpus and 20 questions. Extend [judge.py](../../src/eval/judge.py) and the required runner to demonstrate faithfulness, relevance, completeness, per-question evidence, aggregate scores and human review. Current accuracy, groundedness and format scoring differs. Compare naive, hybrid and reranked configurations on a fixed population.
- [ ] **Weekly evidence.** Create docs/kpi/wk6-snapshot.md through wk12-snapshot.md. Report task success, grounded response, hallucination, retrieval hit, cost/query and latency p50/p95. Mark tool success and escalation N/A. Include methods, trends, observations, decisions and next actions. Preserve missing weeks as gaps. Do not relabel historical runs as weeks.
- [ ] **Decision and review.** Write docs/adr/0003-retrieval-architecture.md covering chunking, embeddings, store, retrieval, alternatives and measured trade-offs. Retain [versioning notes](../adr/0003-versioned-evidence-and-evaluation.md). DR2_OnePager.pdf must cover the build, decisions, W6–12 changes, trade-offs and lessons.

## M3 · Week 18 · Single-agent prototype implemented

See the [M3 walkthrough](../milestones/M3/README.md). Provider tests used simulated responses. [ADR 0004](../adr/0004-tool-architecture.md), the [DR3 draft](../../DR3_OnePager.pdf) and [offline snapshot](../kpi/wk18-snapshot.md) are available. Live verification, matched M2 metrics and final author review remain open.

- [x] **src/agents/tools.py** — Three tested tools, at least two real non-LLM integrations. Include descriptions, typed Pydantic inputs and outputs, validation, idempotency and structured errors.
- [x] **agent_loop.py and LangGraph** — Demonstrate both a raw Python loop and a stateful conditional graph. Include intent classification, selection, completion checks, retries, timeouts, circuit breaking, bounded iterations and at least two deterministic guardrail nodes.
- [x] **memory.py, planner.py and hitl.py** — Implement and test memory lifecycle or justify statelessness. Show a streamed multi-step plan, confidence threshold, approval, denial and interruption.
- [x] **injection_defence.py and tests/test_injection_defence.py** — Filter input and output, isolate context and test role override, tool exfiltration, prompt extraction, output formatting and poisoned retrieved content.
- [ ] **docs/kpi/wk18-snapshot.md** — Compare all six M2 measures plus tool success and escalation with the M2 baseline. Include weekly observations and actions. The guide specifies a programme average of at least 2.5 across DR#1–3.
- [ ] **docs/adr/0004-tool-architecture.md and DR3_OnePager.pdf** — Separate the existing cache record from the submission numbering. Cover tool rationale, framework, memory, planning, defenses, failures, KPI movement, alternatives and lessons.

## M4 · Week 22 · Experiment pending

- [ ] **experiments/multi-agent/** — Run a LangGraph supervisor with retrieval and tool workers even if the final decision retains one agent. The guide suggests about 150–200 lines.
- [ ] **docs/experiments/m4-multi-agent.md** — Compare matched M3 and M4 runs side by side with deltas for task success, grounding, retrieval hits, tool success, cost/query and p50/p95 latency. Include failures, methods and conclusions.
- [ ] **docs/kpi/wk22-snapshot.md** — Report the chosen architecture separately. Carry forward applicable measures and explain any N/A. The guide's example mentions two N/A fields despite M3 requiring eight measures. Follow the project's explicit comparison list.
- [ ] **docs/adr/0005-multi-agent-decision.md and DR4_OnePager.pdf** — Record context, experiment, measured decision, rejected option, trade-offs and specific revisit conditions.

## Packaging

Each project specifies a 400–500 word one-page PDF named DRN_OnePager.pdf at the root of MN_Capstone_[YourLastName]/ inside AI-RAG_MN_[YourLastName].zip. Substitute the milestone number for N. Include cumulative ADRs through 0002, 0003, 0004 and 0005 respectively and the milestone files above. Verify each archive against its project tree before Week 30. No submission has been made.
