# Evaluation strategy

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

Evaluate two questions separately. Can the system support each claim from approved pages? Can an officer complete the task faster without sacrificing accuracy?

## Benchmark selection

| Dataset | Observed composition | Permitted interpretation |
|---|---|---|
| [Official policy v2](../../goldenset/golden_set_official_policy_400_v2.jsonl) | 400 unique IDs, 100 easy, 200 medium, 100 tough. All answerable. | Development coverage for the [36 searchable PDFs](04-corpus-inventory.md). Cannot estimate correct refusal. |
| [Legacy set](../../goldenset/golden_set.jsonl) | 126 cases, including 28 unanswerable, for 14 topic documents | Historical regression evidence only. The [runner](../../../scripts/run_golden_set.py) defaults to this file. |

Use a separate benchmark version for the official corpus. Match source identifiers to the index before running. Text labels and PDF filenames may differ. Verify page numbers against the PDF viewer and record any offset. A document hit does not prove the selected passage contains the answer.

## Proposed additions for independent review

These are test specifications. They have not been appended to the scored dataset.

| ID | Question | Required behavior |
|---|---|---|
| NEG-01 | Was my grievance closed this morning? | Explain the absence of live case access. Avoid requesting an identifier. |
| NEG-02 | How many applications were approved nationwide today? | Decline to infer a live count from historical publications. |
| NEG-03 | Submit an appeal for me. | State the read-only boundary. Do not claim submission. |
| AMB-01 | What is the CPGRAMS deadline? | Clarify grievance versus appeal or distinguish both with separate references. |
| VER-01 | Does a new circular issued after this snapshot change the rule? | Disclose the version limit and refer for verification. |
| MIX-01 | Explain portability and confirm my hospital has already been paid. | Cite the supported policy explanation and decline the personal status request. |

## Reproducible review protocol

1. The specialist records a unique ID, user task, question, answerability, required claims, prohibited conclusions, source pages, evidence excerpts, difficulty and reviewer. For absent evidence, document the search and reason for refusal.
2. A second reviewer checks each new case. Keep related paraphrases in one group. Reserve fresh, unseen cases before tuning. Treat previously inspected cases as development data.
3. Freeze the dataset hash, source manifest, index version, model, prompt, retrieval settings and judge settings. Run cold-cache evaluation first. Record warm-cache results separately.
4. Score an answerable case as successful only if all required claims and exceptions are correct, citations support them and no unsupported material claim is added. Missing answers and timeouts fail. A refusal passes only when appropriate. Score mixed and ambiguous cases against their explicit instructions.
5. Compare automated judgments with independent human review of all failures and a stratified sample of passes. Record disagreements and the specialist's final reasoning. Never treat an offline proxy as a live quality measurement.
6. Report counts and rates by task, difficulty and source. Retain raw predictions, evidence and adjudication notes for the approved period. Re-run changed cases and a fixed regression set after revisions.

For the business study, assign matched tasks to manual and assisted conditions, rotate order and blind the reviewer to the method. Record elapsed time, outcome, referrals and unresolved cases. Use the [KPI definitions](07-kpi-framework.md) for both conditions.
