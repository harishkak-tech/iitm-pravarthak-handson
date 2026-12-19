# Enterprise Policy Knowledge Assistant for Government Service Delivery

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

**Milestone 1 · Week 5 · Problem statement for Design Review #1**

**Status — Proposed pilot.** The service desk and its workflow are a design scenario. The project uses real policy documents. Staff interviews, operational baselines and stakeholder approval are still pending.

## Business problem

Government service desk officers need to answer policy questions while handling a citizen enquiry. They must identify the right scheme or process, locate the applicable guidance and show a colleague where the answer came from. A keyword search can find several plausible passages without explaining which one applies to the enquiry.

**The problem is the time and effort required to produce a verifiable answer without losing the conditions that make it correct.** An officer who cannot distinguish two similar rules may quote the wrong deadline, ask a specialist to repeat a routine lookup or leave the enquiry unresolved. The pilot will measure how often these problems occur and whether assisted lookup reduces them.

## A representative enquiry

An officer receives the question, “How long do we have to respond on CPGRAMS?” The question leaves out whether the citizen is following up on an original grievance or an appeal.

In the supplied [CPGRAMS guidelines](../../searchable_pdfs/official_policy_pdfs/10_CPGRAMS-Public-Grievance-Guidelines.pdf), page 3 advises a 21-day timeframe for grievance redressal and describes an interim reply if more time is needed. Page 4 gives a 30-day disposal period for an appeal. Both passages match the topic. Quoting either number alone could mislead the officer.

The assistant should ask which stage applies or explain both possibilities with separate page references. If the officer asks whether a particular appeal has already been resolved, the assistant should explain that the policy documents cannot establish case status and direct the officer to the authorized case system.

This example uses the project snapshot and [evaluation cases POLICY400-EASY-032 and 033](../../goldenset/golden_set_official_policy_400_v2.jsonl). It illustrates the verification task. Staff must check the applicable policy version before using guidance operationally.

## Who needs a better outcome?

| Stakeholder | Decision or task | Evidence of improvement |
|---|---|---|
| Service desk officer, primary user | Find the applicable rule and verify it before replying | Less time to a correct, source-backed answer |
| Supervisor | Review disputed responses and identify recurring errors | Consistent answers to equivalent enquiries, with traceable sources |
| Policy specialist | Resolve exceptions and conflicting guidance | Fewer routine lookups escalated, with difficult cases still referred |
| Knowledge owner | Decide which documents staff may rely on | Each answer identifies a document version that can be reviewed or withdrawn |
| Service manager, proposed sponsor | Decide whether to expand the pilot | Verified time savings without a decline in answer quality |

Citizens benefit indirectly through the responses officers provide. Employees remain accountable for those responses.

See [Stakeholders and personas](02-stakeholders-personas.md) for day-to-day tasks, information needs and escalation responsibilities.

## Pilot scope and decision boundaries

The proposed pilot gives employees read-only access to a curated collection of [36 searchable government policy PDFs](../../searchable_pdfs/official_policy_pdfs/). The documents are public. The enterprise use case is the internal process for selecting, verifying and communicating guidance.

| Situation | Expected behavior |
|---|---|
| An English-language question is supported by the collection | Summarize the relevant rule, preserve conditions and exceptions, and cite the document and page for each material claim. |
| The question spans documents or service stages | Distinguish the applicable rules. Ask for clarification when a missing detail changes the answer. |
| Evidence is absent, conflicting or too old to establish the requested fact | State the limitation, show any relevant sources and refer the unresolved issue to a policy specialist. |
| The request requires a personal record, a final eligibility ruling or a transaction | Explain the boundary and direct the officer to the appropriate authorized process. Do not request personal identifiers or perform an action. |

Live web updates, citizen-facing chat, multilingual support and case-system integration are outside the initial pilot. The knowledge owner must approve the document list and update process before operational use. Pilot testing will use fictional enquiries without personal records.

## How the pilot will measure value

First observe officers using their usual PDF search workflow. Then compare manual and assisted lookup using matched tasks of similar difficulty. Rotate task order across participants to reduce learning effects. Include routine lookups, cross-document comparisons, ambiguous questions and questions the collection cannot answer. A policy specialist should review responses without knowing which method produced them.

The following are **proposed targets for DR#1**, pending a manual baseline and sponsor agreement.

| Measure | Proposed target | Reason |
|---|---|---|
| Median time from receiving a question to a correct answer with verified citations | At least 20% below manual lookup on comparable successful tasks | Savings should justify the extra step of checking the assistant’s citations. Report unsuccessful tasks and timeouts separately. |
| Verified task success, counting every answerable task including timeouts | At least 90% and no lower than the manual baseline | A faster response counts only when the conclusion, conditions and citations are correct. |
| Unsupported answers on reviewed unanswerable cases | Zero in the pilot test set | An invented answer can be passed on to a citizen. Report the number tested and review every failure. |
| Routine referrals per 100 answerable enquiries | Below the manual baseline, with no increase in missed required referrals | Reduce repetitive specialist work while preserving escalation for genuine uncertainty. |

The [400-question policy set](../../goldenset/golden_set_official_policy_400_v2.jsonl) supplies answerable examples. Add independently reviewed negative and ambiguous cases before assessing refusal or clarification. Historical retrieval scores cannot establish staff time savings or the manual baseline.

## Why test a retrieval-based assistant?

Improved PDF search is the simplest alternative and should remain the comparison point. A maintained FAQ could answer common questions quickly but would require separate updates as guidance changes. A retrieval-based assistant can bring relevant passages together for comparison, at the cost of additional latency and the risk of omitting a qualification. The pilot therefore measures the complete task through source verification. [ADR 0001](../../adr/0001-capstone-framing.md) records the initial architecture decision.

## Decision requested at DR#1

Approve a limited, read-only evaluation of officer-assisted policy lookup. Before starting, confirm three points with the proposed owners.

1. **Service manager** — Which enquiry types account for the most repeat searches, and what time saving would justify adoption?
2. **Knowledge owner** — Which document versions are authoritative, and who withdraws superseded guidance?
3. **Policy specialist** — Which conditions must a correct response preserve, and which cases always require escalation?

Expand the pilot only if the measured efficiency gain meets the agreed target and the quality and escalation checks pass. If officers still spend most of their time resolving conflicting versions, prioritize document governance before expanding the assistant.
