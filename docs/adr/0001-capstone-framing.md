# ADR 0001 — Capstone Framing: Knowledge Assistant

- **Status:** Earlier prototype decision. Course scope remains open.
- **Date:** Week 1
- **Decision owner:** Capstone author (technical scope). Service manager approval of the proposed pilot is pending.

## Course revision required

The public-policy example below predates the M1 guide review. Replace its substantive decisions with your own before submission. Record the internal organization, authorized document set, employee problem, exclusions and [stakeholders](../stakeholder-map.md). Explain your technology choice, at least two rejected alternatives and the trade-offs.

| Sponsor measure | Baseline value and evidence | Target value | Business justification |
|---|---|---|---|
| 1 | Pending | Pending | Pending |
| 2 | Pending | Pending | Pending |
| 3 | Pending | Pending | Pending |

## Context
The [M1 service desk scenario](../milestones/M1/01-business-problem.md) narrows the original design to employees verifying policy rules. A grievance deadline and an appeal deadline can both match the same search. Officers need the applicable conditions and a page they can check.

We are building a Q&A assistant over a small document corpus. The knowledge lives in
documents that can change, answers must be trustworthy, and we must be able to show where
each answer came from. We are building it one piece at a time over 30 weeks.

## Decision
We will build a **Retrieval-Augmented Generation (RAG)** system, framed by the Solution
Framing Canvas:

| Field | Choice (v1) |
|-------|-------------|
| Inputs | Curated policy PDFs and English questions from staff |
| Tools | Retrieval + a single LLM call |
| Memory | None in v1 (added later) |
| Outputs | A grounded answer with citations |
| Autonomy | Suggest only — no destructive actions |
| Decision boundaries | Answer only from the provided documents |
| Success metrics | [Verified task success, time, grounding and abstention](../milestones/M1/07-kpi-framework.md) |

## Consequences
- Updates require source review and publication. Citations support verification. Privacy depends on the [data controls](../milestones/M1/08-governance-plan.md).
- v1 is deliberately small and safe: suggest-only, answers only from our documents.
- We are *not* fine-tuning (facts change) and *not* using long-context at scale (cost).

## Alternatives and review trigger

Manual PDF search remains the baseline and fallback. A curated FAQ is cheaper for stable, repetitive questions but duplicates maintenance across revisions. Retrieval introduces ranking errors and generation latency. Retain manual verification and revisit this choice if assisted lookup fails to improve verified time or reduces correctness. The original single-call design is the M1 baseline. Later retrieval options are documented separately in [ADR 0003](0003-versioned-evidence-and-evaluation.md).
