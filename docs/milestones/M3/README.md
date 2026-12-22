# Week 18 · Single-agent policy assistant

Run the following commands from the repository root using Python 3.12 with SQLite FTS5. M2 remains available through /ask_rag. Public chat uses the M3 graph with only corpus retrieval enabled. M3 supports the interactive console and an authenticated React workspace. Use fictional data only.

```powershell
python -m pip install -r requirements.txt
python -m src.agents.catalogue
python -m src.agents "List schemes for urban youth; calculate 15% of 200000"
python -m src.agents --raw "List schemes for industries"
python -m src.agents
```

See [automatic scheme extraction](scheme-metadata.md) for the three hierarchy levels, standalone job and review queries.

The first command installs LangGraph along with the application dependencies. Building the catalogue indexes the configured corpus, normally docs/searchable_pdfs/official_policy_pdfs. By default, metadata enrichment sends PDF text to OpenAI and requires OPENAI_API_KEY. Set M3_METADATA_MODE=local for offline extraction. Rebuild when the PDFs or [tag register](../../../data/m3_schemes.tsv) change. The database is generated locally. Build failure leaves the last published file intact. The build skips seed rows when their page anchor is absent. Page matches cannot establish eligibility.

## Agent chat in the web app

Build the React client with `npm run build` inside frontend. From the repository root start `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000` with a single worker. Sign in with an existing administrator account and open **Workspace ? Agent chat**.

- **Conversation** lets you start, switch or delete chats. Try ?My project cost is 10 lakh?, ?Rate is 15%?, then ?Calculate my subsidy?. The tools panel shows key presence only. Memory and tool switches apply to requests from this panel and reset on remount. They are preferences, not server-wide permissions.
- Type `clear history` or `/clear` as a standalone message to remove the active conversation and its context. Type `new chat` or `/new` to open an empty conversation. Admin conversations remain separately selectable until deleted or expired. Public chat keeps one transcript per tab, so starting a new conversation replaces it. These controls bypass model calls and leave evaluation metrics unchanged.
- **Review** shows exact arguments before external calls or uncertain routing. Approve or reject one step at a time. The operator who starts a request can also approve it. Each ticket expires in five minutes and is consumed once. Refresh after an expired request. One active turn per login is supported. Restarting the API drops pending approvals.
- **Run metrics** summarizes up to 100 turns for this login. Use ?Review this response? before moving to the next question to label success, grounding, unsupported claims and retrieval hits. Each rate excludes its own unrated rows. Execution time omits approval waiting. Cost stays unavailable if any model planner or unpriced tool call prevents a full estimate. A recorded escalation is a stopped workflow, not a ticket sent to a specialist. Offline evaluation runs ten independent checks against the local catalogue.
- **Workspace > Metadata review** lets the administrator verify flagged proposals against the indexed page, request a new draft, publish a correction or reject it. See [review workflow and persistence](scheme-metadata.md#reviewing-proposals).
- **Workspace > Extraction test** compares one name against SQLite scheme names, parents, umbrellas and indexed page text. Check catalogue is local and read-only. Test retrieval runs an independent policy question with cache disabled and citation checks enabled. It may incur API costs. Inspect retrieved passages and answer evidence even on abstention. Neither test uses conversation memory or writes agent metrics.
- **Scheme catalogue** filters names, levels and evidence. Rebuild replaces the default SQLite snapshot from the configured corpus. Keep other ingestion jobs idle while rebuilding.

Routes are under `/admin/agent` and `/api/admin/agent`. They require an admin bearer token. GET the root for history, settings indicators and metrics. POST /ask with question, conversation UUID, memory and enabled tool names. POST /review/{ticket} with a boolean approve. GET or DELETE /sessions/{uuid}, PUT /runs/{uuid} for ratings, POST /evaluate for offline checks and GET or POST /catalogue for inspection or rebuild.

Browser conversations are scoped to the login token and stored in the local session database. A fresh login cannot resume earlier chats. Inactive messages expire after 30 minutes and are removed on session access. Run records have no prompt text and are pruned on dashboard access after eight hours. Use only fictional data. The browser shows the completed plan or pending approval, while the CLI streams step events.

## Conversation and model planning

Run `python -m src.agents --session demo` for a named conversation. The planner uses OPENAI_API_KEY and M3_PLANNER_MODEL (default gpt-4o-mini) and may incur charges. It sends the current request, structured summary and recent history to OpenAI before reviewing proposed tool calls. Use fictional inputs only. Process variables take precedence over the project .env file. OpenAI selects tools in Agent Chat, the CLI and live M3 evaluation. Missing credentials, provider errors and invalid plans stop execution. The offline checks use a deterministic fixture and do not measure LLM routing accuracy. The --raw flag only hides graph events. All turns run through LangGraph.

Try ?My project cost is 10 lakh?, ?Rate is 15%? and ?Calculate my subsidy? as separate turns. Changing scheme resets the profile. Geography or beneficiary corrections discard the previous rate. Reconfirm the applicable rate before calculating. Structured extraction handles common English patterns and is not a general eligibility engine.

- /context and /history display the summary and recent turns. /clear deletes this session. /quit exits without deleting unexpired history.
- Reuse --session demo to resume, choose a new name to start fresh, or pass --no-memory for stateless mode. An unnamed session gets a random ID.
- The local SQLite database data/agent_sessions.db stores up to ten turns and a structured summary per OS username and session. Answers are truncated to 800 characters. The planner receives a bounded history (2,000 serialized bytes including the summary). Expired sessions are purged on the next session read after 30 minutes of inactivity.
- The local username is a namespace, not authenticated application access. The database is plaintext. Input checks are best effort. Do not enter private or sensitive information. Only completed turns and clarification requests are saved. Approval decisions are never reused.

## Try these tasks

| Input | What happens |
|---|---|
| List all schemes | Enumerates primary and component candidates together with the tag register, including separately marked components and sector provisions. |
| List schemes for common people | Looks for the individual tag. Household and group entries are separate. |
| List schemes for industries | Returns sector references. Use discover business for enterprise support. |
| discover urban youth | Filters tags with AND, then searches all indexed pages for both terms. |
| discover disability | Checks targeted support. Try alternate terms if the document vocabulary differs. |
| Explain PMEGP eligibility | Searches for policy passages and checks coverage before generating a cited answer. Follow with “Is it available in cities?” in the same console. |
| Calculate 15% of 200000 | Calculates a supplied percentage using decimal arithmetic. The user must verify the applicable rate. |
| Latest PMEGP notification | Shows the Tavily search arguments before sending. Only HTTPS results on gov.in or nic.in subdomains are shown. |
| Nearest post office 600001 | Shows the Google Places request before sending. Results are text matches, not a distance ranking or proof of authorization. |

Describe independent steps in natural language. The planner proposes up to five calls per round. It does not derive a rate from policy wording or automatically turn search results into actions. Only government web search (Tavily) and nearby services (Google Places) require approval. Policy searches, including follow-ups, scheme discovery and benefit calculations run automatically after validation regardless of routing confidence. Type yes to approve a displayed request. Refusal or EOF stops the remaining plan. A local operator controls this demonstration. There is no authenticated remote reviewer or durable approval queue. Use /clear to drop the remembered identifier and /quit to exit.

For external tools, supply TAVILY_API_KEY and GOOGLE_PLACES_API_KEY via the process environment. Consult the [Tavily search contract](https://docs.tavily.com/documentation/api-reference/endpoint/search) and [Google Places Text Search](https://developers.google.com/maps/documentation/places/web-service/text-search). External requests may incur fees. An ordinary policy question uses the existing application configuration and may call a paid model. Keep identifiers and private facts out of prompts. PIN input is manual. No GPS tracking occurs.

## What discovery can establish

The [candidate review file](../../reviews/m3-scheme-mentions.tsv) includes all 36 PDFs. Run `python scripts/review_m3_catalogue.py` to export a fresh m3-review.tsv in the current directory. The scanner finds title patterns, including references to programmes described elsewhere. Expect duplicates, historical mentions, OCR errors, generic phrases and omissions. A row without a candidate means the pattern found none.

For each candidate, verify the administering authority, exact scheme, direct versus indirect beneficiaries, geography, relevant exclusions, period and pages. Separate a scheme from a component or a policy provision. Add a row per supported entry with a two-digit document ID, PDF page, lowercase anchor and space-separated tags, then rebuild. Never treat a co-mention as an entitlement. A fully reviewed scheme inventory is still outstanding.

## Lab adaptation

| Local notebooks reviewed | Applied pattern |
|---|---|
| W12 notebooks 1–2 | Trace plan and execution events, retain raw measurement rows |
| W13 notebooks 1–2 | Typed tool boundary and fixed tool-call tests |
| W14 notebooks 1–2 | Bounded execution, transient versus permanent errors and circuit breaker |
| W15 notebook 2 | Scoped memory with expiry and explicit clearing |
| W16 notebook 2 | Typed StateGraph, tool observations, conditional routing and budget checks |
| W17 notebooks 1–2 | Plan, execute, reflect, revise and resume an approved step from a checkpoint |
| W18 notebooks 1–2 | Screen prompts, retrieved context, tool parameters and output |

The weekly notebooks remain unchanged. OpenAI is the sole tool planner. Offline checks replay fixed responses without selecting tools. Worker agents and corpus partitioning are outside this milestone.

## Verification

```powershell
python -m pytest -q tests/test_m3.py tests/test_injection_defence.py tests/test_agent_retrieval.py tests/test_public_chat.py tests/test_web_agent.py
python scripts/eval_m3.py
```

See [ADR 0004](../../adr/0004-tool-architecture.md), [Week 18 measurements](../../kpi/wk18-snapshot.md) and [DR3 draft](../../../DR3_OnePager.pdf).


## Agent-controlled retrieval

For a follow-up such as "Give me more details about these schemes", the planner uses recent history to identify the schemes. It proposes a separate query per scheme. The policy tool returns passages. The assessor checks passage text and identifies gaps. The planner uses that feedback to choose new searches. For instance, an initial semantic search might find a benefit but omit required documents. A second query can search for the document checklist by keyword on a specific page. The graph generates one answer from the combined evidence and checks citation IDs. Previous answers cannot supply evidence.

Every search specifies strategy (semantic, lexical BM25 or hybrid fusion), top_k and rerank. The agent selects 1 through `max_top_k` passages per search (default cap 20, configurable up to 40). Source and page are optional. With versioned Qdrant, the agent pins one published version per turn and loads text for BM25 when needed. The graph bypasses the semantic answer cache. A catalogue-only list, independent calculation or approved external lookup can finish without corpus generation.

**Settings and runs > Agent** controls the limits. Defaults allow five rounds, ten tool calls, two transient retries, 20 returned passages per search, 32,000 evidence characters and 120 active seconds. A normalized duplicate does not consume another search. The optional cost gate checks known charges before continuing. A call already in progress may exceed it. See [ADR 0004](../../adr/0004-tool-architecture.md) for trade-offs.

## Separate M2 and M3 golden runs

In **Admin > Settings and runs > Golden > Evaluation mode**, select **M2 - Standard RAG** or **M3 - LangGraph agent**. Save and launch a new run. Rejudging an older run only rescores its stored answer. Older runs without an explicit mode remain unlabelled. Each M3 question starts with a fresh graph and no chat history. Full tool selection is enabled. Unattended runs deny approval requests. Use public chat separately for policy-only and conversational tests.

The examples below can incur OpenAI charges. M3 requires live answer generation and OPENAI_API_KEY. Start small and select the same corpus, question file, judge, generation model and grounding rubric. Disable the M2 answer cache for comparisons. Each command saves a separate run in the configured results database. Use distinct export paths to retain both files.

```bash
python scripts/run_golden_set.py --mode standard --limit 5 --rows-out docs/runs/m2.jsonl --summary-out docs/runs/m2-summary.json
python scripts/run_golden_set.py --mode agentic --limit 5 --rows-out docs/runs/m3.jsonl --summary-out docs/runs/m3-summary.json
```

For a paired live report on the official policy set, run the command below with a new output path. It alternates arm order, disables answer caching and requires live judging. This separate JSON report does not populate Admin run history.

```bash
python scripts/eval_agent_golden.py --live --limit 5 --output docs/runs/paired-m2-m3.json
```

Compare source coverage, groundedness, pass rate, latency, retries, calls and cost. Inspect individual failures before increasing the sample. A retrieval hit requires all expected source documents among the retrieved chunks. Check the selected evidence and actual citations separately. M3 diagnostics include the plan, execution order, per-search IDs, assessment decisions, planner usage and incomplete-cost flag. Treat incomplete totals as lower bounds. Judge charges are separate. Offline fixtures test routing and enforcement, and provide no live quality estimate.

## Inspect a retrieval

Planning and evidence assessment use separate strict JSON schemas. An assessment can indicate sufficient coverage, flag an unsafe or unrelated request, or suggest follow-up searches. Later rounds can also report insufficient coverage. The graph returns gaps and proposed queries to the same planner. Only the planner selects the next policy calls. Each passes validation, duplicate suppression and the usual review path.

If synthesis abstains for insufficient evidence or citation validation rejects the answer, the graph returns to the planner even after a positive assessment. The planner receives the original question, recent context, prior searches, passage IDs, missing information, failure reason and remaining budget. It can change the search terms, depth, strategy, reranking or HyDE. Recovery cannot invoke external tools. Unsafe output stops the turn. A duplicate-only plan or exhausted budget ends recovery.

In **Retrieval traces**, look for **Replan**, **Proposed replan**, then a **Plan** with mode **replan** and the next tool call. **Replan stopped** records the stop reason. A successful turn can have multiple synthesis attempts. Their elapsed times and costs count toward the turn totals.

A malformed assessment receives one retry when retries and budgets permit. The service log and Admin trace show the field paths and validation codes. If validation still fails, safe evidence can proceed through the usual synthesis and citation checks. Refusals, tool authorization failures and exhausted budgets do not trigger that fallback.

For new agentic evaluations, false abstention counts evidence-based abstentions on answerable questions. Execution failures include blocked or escalated turns, citation rejection and unsafe outputs. They fail task success. Unanswered counts both failures and abstentions on answerable questions. Compare this combined rate when checking coverage against older runs. Saved KPI snapshots stay unchanged until explicitly recomputed.

The planner and evidence assessor use the same suggested search depths. A simple lookup starts at 3–5 passages, eligibility or benefits at 5–8, multi-part questions at 8–12 and cross-policy comparisons at 12–20. The model can adjust these ranges within the configured cap. Follow-up searches target only missing facts. Each search in a split comparison is sized independently.

### Diagnosing lost terms in a rewritten search

For a single initial policy search, the agent preserves the original question
alongside a different planner query. Hybrid and lexical searches add BM25
candidates from the same filtered snapshot. This pass can match a compound
word across two adjacent words in a PDF. Reranking uses the original question
on deduplicated safe candidates. Without reranking, reciprocal rank fusion
combines the lists. The extra local scoring increases CPU work and may increase
reranking latency. A single initial semantic search embeds both wordings
together. Multi-step plans and later searches keep their
own targeted queries.

In **Admin > Retrieval traces**, compare **Query preservation**, **Retrieval**
and **Assessment**. The first assessment after a policy search with budget left
requires complete support, a targeted follow-up, or an unsafe or out-of-scope
stop. Later assessments can report insufficient evidence. This response contract
is appended to the editable assessment prompt. Limits, duplicate searches and
invalid responses can still stop recovery. Check **Synthesis** separately for
abstention after the model judged the evidence sufficient.

### Editing prompts in Admin

Open **Admin > Settings and runs**. Under **Agent**, edit the planner for initial tool
selection, evidence assessment for follow-up searches and stopping decisions, or
HyDE for the optional M3 search draft. The application supplies tool descriptions
and validates structured responses. **RAG > Generation > Generation system prompt**
controls final answers for both M2 and M3. Existing saved generation text is preserved.

**Restore default** replaces only the selected draft. Choose **Save settings** to
apply edits to new requests. Running evaluations keep their original settings.
For a controlled comparison, change one prompt at a time and compare the same
questions in fresh chats. Check the trace for changed queries, evidence coverage
and citations. A retry depends on the model decision and remaining budget.

### Selective hypothetical retrieval (HyDE)

In Admin settings, switch on `rag.retrieval.hypothetical_retrieval_enabled` to let the M3 planner opt into HyDE during replanning. All initial searches run without HyDE. Only a replanned hybrid or semantic search can request a draft. The default is off. Standard M2 behaviour is unchanged. Lexical-only searches and offline mode skip drafting. No reindexing is required.

The agent favours hybrid search with reranking for named schemes, exact terminology and eligibility criteria. A hypothetical passage can help bridge wording differences in complex scenarios. When the first search misses evidence, the assessor is prompted to try a different search if feasible. This is guidance, so the model may still abstain. Only the dense embedding uses the draft. BM25 and the reranker use the original tool query. Only retrieved passages support the answer.

Check the proposal, the actual tool arguments and the HyDE event under Retrieval traces. A generated draft adds a model call. Logs include a screened preview, model, time and cost. Use fictional inputs. Unsafe, empty or unavailable drafts fall back to ordinary retrieval within budget. Unknown pricing marks cost incomplete and stops work when a cost cap applies. A transient search retry reuses the same draft. Golden history reports searches using a draft over searches with a recorded HyDE decision. Earlier runs lack this count.

### Tool selection

The planner uses policy retrieval directly for facts within a named scheme, including its verticals, eligibility rules and benefits. Keep the full name and version in the search query. Use scheme discovery for cross-scheme searches such as `["urban", "youth"]`. Each keyword must contain 2 to 32 ASCII letters or digits. For an explicit catalogue relationship lookup, pass the exact parent name in `umbrella`, select `component` or `reference`, and set `terms` to `["all"]`. The hierarchy lookup ignores the keywords. The assessment can request policy passages for facts missing from catalogue results.

### Inspect a rejected plan

Open **Admin > Answer diagnostics** and select **Inspect** for the question. Agent chat also displays the proposal with the current response. The **Proposed plan** event lists enabled tools and the model's proposed steps before Pydantic validation. A **Planning failed** event shows the field path and validation code when available. For example, `steps.0.discover_schemes.terms` identifies the first proposed step. Check **TOOL_CALL** to establish which tools actually ran. An enabled tool alone is no evidence of a call.

The service log uses the same trace ID for the proposal and failure. The preview is bounded to five steps and recognized fields. Amounts and PINs are withheld, free text is screened and shortened, and malformed JSON is identified without saving raw output. Use fictional inputs. New golden evaluations save the preview under `agent_diagnostics.planning` in individual results and failure exports. Older runs cannot reconstruct the original proposal.

Open **Admin > Workspace > Retrieval traces**, refresh and select **Inspect**. Public chat uses the planner even on the first question. Look for Plan, Retrieval, Assessment and Synthesis events. Agent Chat supports the full tool registry. The plan lists proposed steps. The call list contains actual executions, including retries. A denied tool has no call entry. Each call shares its trace ID and order with its response, even when concurrent searches finish in a different order. The timeline shows up to 50 ranked hits and their evidence selection status. M2 cache hits can omit retrieval.

The UI displays up to 100 recent traces across public chat, the single-question policy API, M3 golden runs and the current admin session. SQLite keeps at most 500 traces and prunes entries older than eight hours on access. Clearing a chat does not clear diagnostics. Service and file log retention are configured separately. Use fictional data. Redaction is best effort. PINs and amount parameters are masked and response previews stop at 1,000 characters.

From the OCI project root, follow actual tool calls and responses with either command.

    sudo journalctl -u rag-assistant -f -o cat | grep --line-buffered -E 'TOOL_CALL|TOOL_RESPONSE'
    tail -F logs/pipeline.log | grep --line-buffered -E 'TOOL_CALL|TOOL_RESPONSE'
