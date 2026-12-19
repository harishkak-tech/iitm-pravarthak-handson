# KPI framework

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

All targets are proposals for DR#1. No manual baseline or approved operating budget is available. Collect a baseline before deciding whether the pilot meets expectations. Report numerator, denominator, sample size, collection window and dataset version. Use “unavailable” for an empty denominator.

## Business outcomes

| Measure and calculation | Proposed target and rationale | Accountable reviewer |
|---|---|---|
| Median seconds from question receipt through source verification on matched successful tasks | At least 20% faster than manual search. A meaningful saving must remain after citation checks. | Service manager |
| Verified successes divided by all answerable tasks, including timeouts | At least 90% and no worse than manual performance. Limit unsuccessful tasks to one in ten. | Supervisor |
| Routine referrals per 100 answerable tasks | Below manual baseline, with no increase in missed required referrals. Avoid shifting risk to officers. | Specialist |
| Unsupported answers divided by reviewed unanswerable tasks | Zero observed. Any invented case fact warrants investigation. A finite test cannot prove zero future risk. | Specialist |

Calculate time saved as 100 × (manual median − assisted median) / manual median. Use comparable tasks completed correctly in both conditions and report the excluded count. Report timeouts separately to expose selection bias.

## Technical diagnostics

| Measure | Proposed threshold | Interpretation and owner |
|---|---|---|
| Answerable cases with all expected source names in top k / answerable cases | At least 95% at a fixed, reported k | Administrator investigates missing sources before generation tuning. A hit is necessary for most grounded answers but insufficient for correctness. |
| Substantive answers with every material claim supported / substantive answers | At least 95% | Specialist checks claim support against pages. This allows at most one unsupported response in twenty during development. |
| Valid cited identifiers / all cited identifiers | 100% | Administrator investigates any unknown ID. Missing citations separately fail verified task success. |
| Answerable tasks refused / all answerable tasks | At most 5% | Supervisor limits unnecessary refusals to half the proposed 10% failure allowance. |
| p95 seconds from request to complete RAG answer | Provisional ceiling of 15 seconds | Administrator checks slow cases against officer tolerance. Track timeouts separately. This excludes human verification. |
| Total generation spend / submitted questions | Provisional ceiling of USD 0.001 | Service manager assesses an illustrative USD 10 generation allowance per 10,000 requests. Report indexing, judging and hosting separately. |

## Reporting and decisions

Record each evaluation run and review changes weekly during development. Compare only matched populations and settings, explicitly identifying the variable under test. The [historic summary](../../runs/golden_eval_summary.json) belongs to a different collection and cannot establish pilot performance.

| Window | Method | Completed / assigned | Verified success | Median verified time | Routine / missed referrals | Reviewer |
|---|---|---|---|---|---|---|
| Baseline pending | Manual PDF lookup | — | — | — | — | Supervisor |
| Pilot pending | Assisted lookup | — | — | — | — | Supervisor |

Investigate missed safety checks before expanding. If quality passes but time savings fall short, inspect retrieval delay and verification effort separately. Record target changes with the sponsor's rationale before evaluating a new holdout.
