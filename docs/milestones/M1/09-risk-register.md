# Risk register

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

Initial qualitative estimates for DR#1. High impact means potential disclosure, incorrect official guidance or loss of trust. Medium impact means recoverable delay or rework. Likelihood reflects expected exposure before controls and requires pilot validation. All risks remain open.

| ID | Risk | Likelihood / impact | Warning signal and immediate response | Owner and closure evidence |
|---|---|---|---|---|
| R1 | Superseded policy or stale cache | Medium / High | Retired source appears. Suspend it and invalidate affected answers. | Knowledge owner verifies replacement on fresh and repeated queries. |
| R2 | Plausible answer omits an exception | High / High | Specialist finds a missing condition. Withhold the conclusion and refer. | Specialist adds a contrasting case and verifies both outcomes. |
| R3 | Incorrect OCR or table extraction | Medium / High | Amount differs from the page image. Quarantine affected pages. | Administrator corrects extraction and specialist checks the original. |
| R4 | Question contains personal data | Medium / High | Identifier appears in logs or exports. Restrict access and activate incident review. | Privacy reviewer confirms sanitized traces and access tests. |
| R5 | Corpus and benchmark diverge | High / High | Expected filenames do not resolve. Stop score publication. | Evaluation owner verifies the manifest, source mapping and negative suite. |
| R6 | Instructions embedded in a document influence the answer | Medium / High | Output departs from the policy task. Isolate the source. | Administrator demonstrates safe handling of a controlled test document. |
| R7 | Provider unavailable or too slow | Medium / Medium | Timeouts or p95 breach. Discard partial output and use manual lookup. | Administrator records recovery and verifies a complete cited response. |
| R8 | Staff accept citations without checking claims | Medium / High | Valid IDs accompany unsupported answers. Require page verification. | Supervisor observes correct verification on sampled tasks. |
| R9 | Efficiency gains fail to justify cost | Medium / Medium | Time savings miss target or spending exceeds budget. Pause expansion. | Sponsor reviews matched timings, costs and a narrower pilot. |

The supervisor maintains the register weekly. Record the incident or test ID, residual risk, review date and owner before closing an item. Reopen on corpus, model or access changes that invalidate the prior evidence.
