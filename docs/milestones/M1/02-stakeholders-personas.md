# Stakeholders and personas

> Public-policy prototype only. See the [course checklist](../../reviews/course-checklist.md) before using this example for M1.

**Milestone 1 · Enterprise Policy Knowledge Assistant · DR#1**

These proposed roles and fictional personas illustrate the [business problem](01-business-problem.md). They are hypotheses for a government service desk pilot. Interviews and assignment of responsibilities are pending.

## Stakeholder responsibilities

| Stakeholder | Information needed | Decision or responsibility |
|---|---|---|
| Service desk officer | Applicable rule, exceptions, document version and page | Verify guidance before replying or refer the enquiry |
| Supervisor | Disputed answers, supporting passages and referral reasons | Review inconsistent replies and route unresolved cases |
| Policy specialist | Full clauses, definitions and conflicting interpretations | Resolve policy questions and approve evaluation answers |
| Knowledge owner | Issuer, effective date, revision history and superseded documents | Approve, replace or withdraw sources |
| Platform administrator | Index version, failed updates, access records and service errors | Restore service and confirm approved updates are searchable |
| Privacy and security reviewer | Data collected, retention period, permissions and incident records | Review safeguards before staff use and investigate exposure |
| Service manager, proposed sponsor | Verified task success, lookup time, referral rates and operating cost | Agree targets and decide whether to expand the pilot |
| Citizen, indirect beneficiary | Clear guidance and an appropriate next step | Receive a verified response from an officer and seek clarification if needed |

## Personas and acceptance scenarios

### Meera · Service desk officer · Primary user

Meera handles successive enquiries while callers wait. She can search PDFs but may not know which term the policy uses. Her priority is to verify the right rule quickly without asking for personal details.

**Example request** — “How long does a CPGRAMS response take?”

**Successful outcome** — The assistant distinguishes an original grievance from an appeal, provides separate page references and preserves the interim-reply condition. Meera confirms the stage before responding. For a personal status request, she directs the caller to the authorized channel.

**Measure** — Median verified lookup time and correct responses across all answerable tasks.

### Arjun · Service desk supervisor · Reviewer

Two officers have given different explanations of an interstate treatment claim. Arjun needs to see whether they confused the applicable package rate with responsibility for payment. A single summary makes that distinction hard to audit.

**Example request** — “Under the PM-JAY portability guideline, whose rates apply and who pays the hospital?”

**Successful outcome** — Each conclusion has a supporting passage. If only one is supported, the assistant flags the unresolved part. Arjun sends the precise question and cited passages to the policy specialist without including patient details.

**Measure** — Proportion of multi-part answers with every required claim supported and number of missed mandatory referrals.

### Farah · Policy specialist · Escalation reviewer

Farah handles exceptions that officers cannot resolve. Reconstructing an enquiry from a paraphrased answer takes time. She needs the original policy question, the relevant clauses and the point of uncertainty.

**Example request** — “Which exclusion and exception did the officer rely on when explaining PM-KISAN eligibility?”

**Successful outcome** — Farah can compare the cited wording with the explanation, correct an omitted qualification and add a reviewed test case. The assistant does not decide an individual's eligibility.

**Measure** — Routine referrals per 100 answerable enquiries and the proportion of referrals containing enough evidence for review.

### Dev · Knowledge owner · Corpus steward

Dev receives a revised guideline. Similar file names make it difficult for staff to tell which edition applies. He needs a record of source approval and proof that withdrawn guidance no longer appears in new answers.

**Example task** — Approve a replacement guideline and ask the administrator to verify publication.

**Successful outcome** — Dev checks the new source and page against a known question. The administrator confirms that fresh and cached responses no longer cite the withdrawn version. If verification fails, Dev suspends use of the affected guidance pending correction.

**Measure** — Time from approval to verified publication and count of stale citations after replacement.

## Escalation and ownership

| Trigger | First action | Who resolves it |
|---|---|---|
| Question could refer to several processes | Officer asks for the missing distinction | Officer once the stage is clear |
| Two approved sources appear to conflict | Officer withholds a definitive answer and shares both passages with the supervisor | Specialist interprets the rule and knowledge owner confirms source authority |
| Approved source is missing from search | Supervisor reports the source and query without citizen identifiers | Administrator checks publication and knowledge owner verifies the result |
| Personal data appears in a response | Officer stops sharing the response and follows incident reporting procedures | Privacy and security reviewer coordinates the investigation |

## Validation before DR#1

1. Ask officers to demonstrate a routine lookup and a difficult referral using fictional enquiries. Record search steps, elapsed time and what they check before replying.
2. Ask supervisors and specialists to score the same sample answers independently. Resolve disagreements about required qualifications and escalation criteria.
3. Walk through a document replacement with the knowledge owner and administrator. Confirm who may approve publication and who can suspend a source.
4. Ask the privacy reviewer and sponsor to confirm data boundaries and the [pilot measures](01-business-problem.md#how-the-pilot-will-measure-value). Record decisions, owners and unresolved questions.

The examples draw on the [official policy evaluation set](../../goldenset/golden_set_official_policy_400_v2.jsonl), particularly POLICY400-EASY-032, POLICY400-EASY-033, POLICY400-MEDIUM-007 and POLICY400-EASY-001. The replacement and incident scenarios are proposed operational checks.
