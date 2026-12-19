# Governance plan

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

Proposed controls for a staff pilot using public guidance and fictional enquiries. The controls below require verification before operational use.

## Authority and access

| Role | Permitted responsibility | Restriction |
|---|---|---|
| Officer | Read approved policy answers and citations | No source publication or access to other users' histories |
| Supervisor and specialist | Review minimized referrals and adjudicate cases | No unrestricted query export |
| Knowledge owner | Approve source inclusion, supersession and withdrawal | Publication requires recorded evidence of review |
| Administrator | Operate index, cache, backups and service recovery | Cannot declare a policy authoritative |
| Privacy reviewer and sponsor | Review access, retention and launch readiness | Use aggregate evidence wherever possible |

Verify authentication, role restrictions and denied access before inviting staff. Review membership monthly and revoke access when responsibilities change. A public source does not make a user's question public.

## Source lifecycle

1. Register issuer, official URL, publication and effective dates, file digest, replacement relationships and assigned owner. Quarantine incomplete submissions.
2. Compare searchable text with original pages, especially scanned tables, exceptions and numeric thresholds. Treat document instructions as untrusted content. The specialist signs off on interpretation.
3. The knowledge owner approves a dated manifest. The administrator stages a versioned index and tests source resolution, citations, known questions and withdrawn-source exclusions.
4. Publish only after checks pass. Record approver, timestamp, snapshot and test results. Invalidate affected cached answers and verify both fresh and repeated queries.
5. Review monthly and upon notification of a revision. Suspend disputed material immediately. Restore an earlier snapshot only if it remains authorized. Otherwise keep the affected scope unavailable until corrected.

## Data handling and incidents

Use fictional questions and exclude personal identifiers, private documents and secrets. Review what leaves the environment for generation and judging. Obtain provider and retention approval before any sensitive workflow. The [API](../../../api/main.py) logs a question prefix on /ask. Check application logs, SQLite records, cached answers, judge traces and exported reports for raw text before wider use.

Proposed pilot retention is 30 days for restricted synthetic diagnostic records to support regression review. Keep aggregate metrics and approved, sanitized submission evidence through Week 30. Review deletion and backup expiry with the privacy owner. These periods are design proposals and do not describe automatic deletion in the repository.

If private data or unsafe guidance appears, stop sharing the response, isolate the affected route or source and notify the designated reviewer. Preserve minimal incident evidence under restricted access. Record the cause, correction, regression result and authorization to resume. The [risk register](09-risk-register.md) lists specific checks.
