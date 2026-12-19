# API contract and failure behavior

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

The [FastAPI application](../../../api/main.py) declares version 1.0.0. The M1 contract separates client inputs and outputs from retrieval implementation. The detailed evidence route records the current extension. Examples are illustrative, not captured runs.

| Route | Request | Successful response |
|---|---|---|
| POST /ask | JSON object with question | Plain text stream. The wrapper waits for the pipeline result before emitting words. |
| POST /ask_rag | Same single question | JSON SingleAnswer. Preferred for evidence inspection. |
| POST /ask_batched | 1–100 nonblank strings in questions, optional concurrency 1–20, default 5 | JSON answers array in input order. Each item contains question, content, sources, cost_usd and retries. |
| GET /health | No body | JSON object with status equal to ok. Liveness alone does not verify retrieval. |

## Single question

Send application/json. The input string must be 1–10,000 characters before trimming. Whitespace-only input fails validation.

```json
{"question":"Which deadline applies to a CPGRAMS appeal in the supplied guideline?"}
```

Illustrative HTTP 200 response from /ask_rag, showing selected fields only. The source label, cost and snapshot below are examples.

```json
{
  "question":"Which deadline applies to a CPGRAMS appeal in the supplied guideline?",
  "content":"The guideline specifies 30 days for appeal disposal. See page 4.",
  "sources":["10_CPGRAMS-Public-Grievance-Guidelines.pdf"],
  "cost_usd":0.0004,
  "retries":0,
  "abstained":false,
  "reason":"answered",
  "kb_version":"example-snapshot"
}
```

Content and question are strings, sources is a string array, cost_usd is numeric and retries is an integer. The structured route also exposes retrieved candidates, selected evidence, citation_validation, discarded_ids and prompt_tokens_by_section. Inspect evidence before displaying a page as verified. A source name alone cannot prove support.

## Failure handling

| Condition | Current contract or limitation | Client action |
|---|---|---|
| Missing question or blank string | HTTP 422 validation detail | Correct the input without retrying unchanged data |
| Insufficient evidence | Structured response can return HTTP 200 with abstained true and reason evidence_insufficient | Show the limitation and offer manual lookup |
| Citation rejected | Structured response can return HTTP 200 with reason citation_rejected | Withhold the rejected answer and flag for review |
| Provider outage, timeout or truncated stream | No uniform outage response is promised by these handlers | Discard partial output, show unavailability and offer manual lookup |

Illustrative partial validation response to a missing question

```json
{"detail":[{"loc":["body","question"],"type":"missing","msg":"Field required"}]}
```

For a future typed outage response, reserve HTTP 503 with a generic message and request identifier. Do not depend on that behavior today. The streaming route logs a question prefix. Use synthetic inputs only until [privacy controls](08-governance-plan.md) are verified.

## Compatibility checks

Keep field meanings and media types stable. Clients should ignore new optional fields. Introduce a versioned route before removing required fields. Check valid and blank questions, overlength input, ordered batches, abstention, invalid citations and interrupted streams against both stubbed and live backends before release.
