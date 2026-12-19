# DR#1 · Review briefing

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

**Decision requested** — Authorize a controlled evaluation of staff policy lookup using fictional enquiries. Defer operational rollout until source approval, access checks and measured business results are available.

## Five-minute walkthrough

| Time | Talking point | Evidence to show |
|---|---|---|
| 0–1 min | A question about a CPGRAMS deadline can refer to two different stages. Ask reviewers what an officer should verify first. | [Problem statement](01-business-problem.md) |
| 1–2 min | Show how the officer, supervisor and specialist handle uncertainty. Explain the read-only boundary. | [Personas](02-stakeholders-personas.md) and [scope](03-scope-and-boundaries.md) |
| 2–3 min | Trace the question through retrieval and citation review. Contrast manual search, an FAQ and retrieval. | [ADR 0001](../../adr/0001-capstone-framing.md), [ADR 0002](../../adr/0002-pipeline-foundation.md) and [API](05-api-contract.md) |
| 3–4 min | Explain how matched tasks test time savings and correctness. Identify the missing negative cases. | [Evaluation strategy](06-evaluation-strategy.md) and [KPIs](07-kpi-framework.md) |
| 4–5 min | Walk through a withdrawn source and a failed citation. Ask for agreement on owners and pilot gates. | [Governance](08-governance-plan.md) and [risks](09-risk-register.md) |

## Questions to defend

**Why use public documents for an enterprise assistant?** The internal task is controlled interpretation of an approved snapshot. Public documents let the team test that workflow without importing personal case files. The pilot cannot establish readiness for confidential data.

**Why use retrieval if staff can already search?** A comparison may require several clauses and exceptions. Retrieval can present them together, but verification still takes time. Retain manual search if the complete task does not improve.

**Can 400 questions prove the assistant knows when to refuse?** No. All 400 are answerable. Evaluate reviewed negative, ambiguous and mixed requests separately before drawing that conclusion.

**What happens when two sources disagree?** Identify the conflict and withhold the disputed conclusion. The specialist interprets the guidance and the knowledge owner verifies which edition governs.

**What would stop expansion?** An unresolved disclosure, unsafe answer, inconsistent source approval or reduced verified accuracy blocks expansion. If staff see little time saving, investigate the workflow before increasing scope.

## Decision log for the review

| Open decision | Proposed reviewer | Status | Evidence to record |
|---|---|---|---|
| Confirm users, enquiry types and baseline method | Service manager | Pending | Interview notes and task mix |
| Confirm approved sources and revision ownership | Knowledge owner | Pending | Signed [inventory](04-corpus-inventory.md) with authority metadata |
| Agree refusal rules and KPI thresholds | Specialist and sponsor | Pending | Reviewed examples and target rationale |
| Approve access and retention controls | Privacy reviewer | Pending | Access tests and deletion procedure |

After the session, record date, attendees, decisions, dissent, action owners and due dates. Preserve the reviewed revision and link any superseding ADR.
