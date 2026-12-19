# ADR 0002 · API contract

**Status — Proposed course contract, pending learner decisions and implementation.**

## Context

Evaluation, cost reporting and clients need a stable response while the backend changes from a placeholder to retrieval. The current [implementation notes](../milestones/M1/05-api-contract.md) describe the existing streaming route. The [batch pipeline record](0002-pipeline-foundation.md) addresses execution separately.

## Required interface

POST /ask accepts a bearer token and a JSON body with a nonblank question string. The M1 placeholder and later RAG handler should return the same JSON object on success. Record request and cost metadata through middleware.

| Answer field | Required type | Meaning |
|---|---|---|
| content | str | Answer or explicit inability to answer |
| cost_usd | float | Query cost in US dollars |
| retries | int | Retry count |
| confidence | float | Confidence indicator, with calibration still to define |
| sources | list[str] | Supporting source references |
| schema_version | str | Defaults to v1 |

The guide requires a version increment for breaking changes and a parallel migration period. Preserve existing field meanings within v1. Test consumers against placeholder and retrieval responses.

## Decisions for the author

- How will the current plain-text stream coexist with JSON clients? Specify the migration period and retirement condition.
- Which error responses and confidence semantics should callers rely on?
- Compare at least two alternatives and record why you reject each. Identify the cost of the selected approach and what would trigger reconsideration.
