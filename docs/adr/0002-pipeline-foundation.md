# ADR 0002 — Async Batch Pipeline as the Foundation

- **Status:** Accepted
- **Date:** Week 2
- **Decision owner:** Capstone author (pipeline and client contract)

## Context
Before retrieval, we need to make many LLM calls reliably, fast, and observably. This same
capability becomes the document-ingestion engine in Week 8.

## Decision
Build a minimal, production-shaped async pipeline in `src/pipeline/`:
typed `Settings` (Pydantic), JSON logging, CSV-driven input, **async batched** parallel calls
(`asyncio.gather` in paced chunks), **retry with exponential backoff**, a `RunSummary` per run,
and **SQLite** persistence. Fake/real LLM is switchable via `Settings.use_fake`.

## Consequences
- Many calls run in parallel (minutes, not hours) and survive transient failures.
- Structured JSON logs become the raw data for the KPI scoreboard from Week 6.
- We deliberately avoid heavier orchestration (job queues / DAGs) — the simple stack is
  genuinely production-shaped for our scale.

## Client boundary and trade-offs

Keep the [question and response contract](../milestones/M1/05-api-contract.md) stable as the pipeline changes. Preserve the plain text stream for existing clients and use structured responses when reviewers need evidence.

Serial execution makes failures easy to isolate but delays batch evaluation. A durable queue supports restart and multiple workers at the cost of deployment and monitoring. In-process concurrency can exhaust provider quotas and loses in-flight work on restart. Limit parallelism, retry transient failures within budget and preserve completed evaluation records. Reconsider a durable queue when interrupted runs must resume automatically or several hosts need shared scheduling.
