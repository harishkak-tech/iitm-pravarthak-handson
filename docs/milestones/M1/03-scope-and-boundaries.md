# Scope and decision boundaries

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

**Pilot objective** — Help a staff member find and verify a policy rule during a fictional service desk enquiry. The user sees the conclusion, relevant qualifications and supporting pages before deciding how to respond.

## Operating rules

| Enquiry | In scope | Boundary or fallback |
|---|---|---|
| Direct lookup | Explain a published rule in English with a page reference | No support in the approved snapshot means no factual answer |
| Conditional or numerical question | Preserve category, threshold, units, exceptions and date | Ask which category applies without collecting personal records |
| Cross-document comparison | Attribute each claim separately and identify different effective periods | Withhold a disputed conclusion if authority is unclear |
| Ambiguous wording | Ask a focused clarification or present clearly labeled alternatives | Never silently choose a stage that changes the result |
| Live status, personal eligibility or transactions | Explain the document limitation and identify a referral route | No case lookup, benefit decision, filing, payment or external action |

## End-to-end walkthrough

1. An officer asks which deadline applies to a CPGRAMS enquiry. The question omits the stage.
2. The assistant asks whether this is the original grievance or an appeal. In a stateless interface the officer restates the complete question.
3. The assistant retrieves guidance from the approved snapshot and returns the applicable passage and conditions. The officer opens the cited page before communicating the answer.
4. If the citation is missing, the officer falls back to manual search. If the source is disputed, the supervisor routes the relevant passages to a specialist.

## Constraints and change control

The initial design assumes a single staff access group, English questions, one approved collection and no persistent conversation memory. Web browsing, automated actions, public access, translations and private records require separate review. The [inventory](04-corpus-inventory.md) lists candidate sources. Approval is pending.

For each requested expansion, record the user need, affected sources, new data exposure, owner, evaluation cases and rollback path. The service manager authorizes scope changes after specialist and privacy review. Revisit the [framing decision](../../adr/0001-capstone-framing.md) before adding any write action.
