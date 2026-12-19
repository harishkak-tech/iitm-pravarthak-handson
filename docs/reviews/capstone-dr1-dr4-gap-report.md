# Enterprise Knowledge Assistant | Engineering evidence and open work

**M3 update, 19 December 2026** ? The [new agent implementation](../milestones/M3/README.md) supersedes the initial DR#3 findings below. See the [KPI limitations](../kpi/wk18-snapshot.md).

**Updated after reviewing all eight course files.** Use the [M1?M4 submission checklist](course-checklist.md) for required artifacts and statuses. This companion report describes engineering evidence from the working tree based on a0443af. Previous readiness percentages and the assumption that an employee audience alone qualifies public documents are withdrawn.

| Review | Current finding |
|---|---|
| DR#1 | Revisit internal ownership and scope. Supply the human-authored benchmark, API contract implementation, fake baseline and final one-pager. |
| DR#2 | Existing RAG components are reusable. Demonstrate the specified stack or approved alternatives, evaluate the same 20 M1 cases and supply seven weekly snapshots. |
| DR#3 | Both raw and graph-based agents, tested tools, defenses and approval evidence remain open. |
| DR#4 | Run the required supervisor-worker comparison before deciding whether to adopt it. |

## DR#1 | Course scope differs from the engineering prototype

The [M1 materials](../milestones/M1/README.md) describe a public-policy demonstration. Its 36 searchable PDF checksums match the inventory. That check does not establish internal ownership, usage rights or compliance with the 10?30 document range. The existing 400 cases and six proposed edge cases cannot replace a personally authored and verified 8/8/4 set. The current API's streaming text and partial answer model also differ from the six-field JSON contract.

## DR#2 | What did retrieval actually improve?

The [settings](../../src/pipeline/settings.py), [ingestion script](../../scripts/ingest_qdrant.py), [pipeline](../../src/pipeline/pipeline.py) and [ADR 0003](../adr/0003-versioned-evidence-and-evaluation.md) cover chunk configuration, embeddings, versioned Qdrant publication, hybrid fusion, optional reranking, context budgets and citation checks. Hybrid is the code default, reranking is off by default. Persisted settings can differ. [ADR 0004](../adr/0004-semantic-answer-cache.md) supersedes the earlier cache decision. The [README](../../README.md) now records the change.

### High priority — establish the evaluation population

The [runner](../../scripts/run_golden_set.py) defaults to the [126-case set](../goldenset/golden_set.jsonl) for 14 topic documents. The README directs ingestion to 36 searchable official policy PDFs. The [official v2 set](../goldenset/golden_set_official_policy_400_v2.jsonl) contains 400 answerable rows and **no negative cases**. Its source references use text names and PDF page metadata. [Scoring](../../src/eval/golden.py) checks whether every expected source name occurs in the retrieved set. All v2 source_documents entries match the 36 PDF stems with the default .txt suffix. Verify the deployed index uses this configuration before scoring. Even a hit can contain the wrong passage.

1. Pin the PDF manifest, KB version, question file hash, source mapping, prompts, models and settings. Check every expected source against indexed names and sample the cited pages.
2. Add reviewed unanswerable, ambiguous and stale-policy cases for the official corpus. Reserve unseen cases before tuning. Keep development and holdout scores separate.
3. Run with a cold cache first. Measure warm-cache reuse and incorrect matches separately. Save raw rows, judge settings and a human review of disagreements. Report unavailable metrics explicitly.

### Historical evidence

All 22 completed local SQLite runs reference the filename golden_set.jsonl. The latest summary agrees with the tracked [summary](../runs/golden_eval_summary.json) and [rows](../runs/golden_eval_results.jsonl). These are run observations, not a Week 6–12 series.

| Run | Date in database | Answerable retrieval hits | Overall passes |
|---|---|---:|---:|
| 15 | 15 Oct 2026 | 95/98 | 114/126 (90.48%) |
| 16 | 16 Oct 2026 | 95/98 | 106/126 (84.13%) |
| 22 | 19 Oct 2026 | 95/98 | 114/126 (90.48%) |

The [regression investigation](weekly_changes_regression_20261016.md) found unchanged hit flags between runs 15 and 16. The 6.35 percentage point drop merits paired answer and judge review. Run 22 recovered the aggregate score. The totals alone cannot identify the cause.

Run 22 recorded 86/98 answerable passes, 28/28 correct abstentions, 3/98 false abstentions and 86/95 grounded responses. RAG latency was 9.47 s median and 13.54 s p95. Mean generation cost was USD 0.000316 per question, excluding evaluation. These figures do not establish official-corpus performance.

**All 12 failures were cross-document cases** (51/63 passed versus 35/35 single-document answerable). Grouping the saved rows by pass, hit and answer reason gives three distinct investigations.

| Failed cases | Observation | Next controlled check |
|---|---|---|
| X30, X36, X59 | Missing expected source, yet answered | Inspect ranks and evidence per source. Compare hybrid with and without reranking for source coverage and unsupported answers. |
| X06, X55, X28 | Hit followed by two citation rejections and one insufficient-evidence abstention | Trace selected chunks and allowed citation IDs. Retain fail-closed behavior while checking for avoidable rejections. |
| X08, X09, X18, X25, X43, X58 | Hit and answered, judge failed | Review claim support and omissions. For X08, verify the category before calculating the contribution. Compare human and judge labels. |

Case IDs above omit the GS3- prefix. These are diagnostic leads, not proven root causes.

**Remaining DR#2 evidence.** Compare chunk size/overlap and two embedding choices on the same snapshot, rebuilding indexes as needed. Then compare dense, lexical, hybrid and hybrid plus reranking with fixed budgets. Record passage relevance, source coverage, groundedness, abstention, latency and cost. Explain whether quality gains justify extra index size or reranking delay. Extend ADR 0003 with alternatives, measured results and a rollback rule. Build a Week 6–12 ledger with week, change, run ID, corpus, metrics and interpretation. Mark missing weeks unmeasured unless dated evidence supports them.

## DR#3 | Can an agent act safely?

The batch pipeline supplies retries and logging. Evidence checks and abstention address answer quality. The semantic cache reuses answers. I found no integrated EKA tool loop, LangGraph planner, approval workflow or injection evaluation in tracked application code and tests.

| Required capability | Proposed implementation and acceptance evidence |
|---|---|
| Tools and planning | Demonstrate a policy lookup followed by a read-only source-version check and a proposed internal review ticket in a sandbox. Use typed inputs, permission checks and validated results. Save a successful trace and an invalid-input trace. |
| Bounded execution | Route plan → validate → retrieve → check → approve if needed → execute → verify. Cap steps, retries and wall time. Test timeout, transient failure, open circuit, recovery and duplicate execution. |
| Memory | Compare stateless and session-only follow-ups. Specify expiry, deletion and user isolation. Test that another user cannot recall the session. |
| Human approval | Bind approval to actor and exact action arguments. Reject changed, expired or replayed approvals. Demonstrate denial and cancellation produce no write. |
| Injection resistance | Test direct instructions and instructions embedded in retrieved documents and tool output. Enforce permissions outside the model. Record blocked attempts, unauthorized effects and benign false positives with denominators. |
| Operational KPIs | For Weeks 13–18 record end-to-end success, valid tool calls per attempt, retries, timeouts, approval bypasses, p95 latency and total cost per completed task. Separate human waiting time. |

**ADR numbering conflict.** Preserve the cache rationale and links. Move it to a referenced M2 addendum when preparing the course submission, then use ADR 0004 for the agent decision. Explain the change from suggest-only scope, rejected alternatives, failure policy and rollback to read-only Q&A.

## DR#4 | Does delegation justify its overhead?

No tracked supervisor-worker experiment, paired single-agent comparison or ADR 0005 was located. The existing RAG run is a useful diagnostic reference. A comparable single-agent baseline depends on DR#3.

1. **Hypothesis.** Delegation may improve cross-source completeness while adding latency on straightforward lookups. Use the historical failures for development and fresh cases for the decision.
2. **Compare two arms.** Run the same tasks through the M3 agent and a LangGraph supervisor routing to source specialists with a final evidence check. Give both arms the same tools, permissions, corpus, model, cache policy and total budget. Keep approval rules identical.
3. **Pair the measurements.** Include single-source, cross-source, unsupported and approval-required tasks. Randomize execution order, repeat trials and blind the evaluator. Save paired wins/losses, grounded success, p95 latency, total cost, tool calls, handoffs and unauthorized effects by task class. Include failed runs.
4. **Exercise coordination failures.** Inject worker timeout, conflicting evidence, duplicate action requests and routing loops in the sandbox. Verify bounded retries, conflict escalation, idempotency and termination.
5. **Decide in ADR 0005.** Agree minimum worthwhile quality gain and cost/latency ceilings before testing. Require no approval bypasses. Adopt delegation only for task classes meeting those gates. Otherwise retain the baseline and revisit if source diversity, task volume or failure patterns change. Attach Week 19–22 measurements and limitations. No outcome is assumed here.

## Verification boundary

Rechecked the working tree, SQLite history in read-only mode, JSONL source IDs and inventory checksums. The primary virtual environment points to a missing Python 3.13 executable. Using tmp/runtime/python/python.exe with offline model access, 35 tests passed with one warning across test_hybrid_retrieval, test_rag_context, test_golden_metrics, test_semantic_cache and test_week10_12. These checks establish component behavior only. No fresh ingestion, paid evaluation or agent experiment was performed.

## Recommended order

1. Resolve internal corpus eligibility and complete the M1 checklist.
2. Establish a reproducible evaluation on the locked M1 corpus and 20 questions, then compare retrieval configurations and update ADR 0003.
3. Build and measure the single-agent workflow with safe test actions and capture the ADR 0004 decision.
4. Run the paired experiment and record the adoption decision in ADR 0005.
