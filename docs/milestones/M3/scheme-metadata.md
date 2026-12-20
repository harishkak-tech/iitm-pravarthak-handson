# Scheme metadata ingestion

The Qdrant ingestion entry point now prepares a complete SQLite snapshot on each run. This includes unchanged Qdrant snapshots, so a rule change can take effect even when the PDFs are unchanged. The existing M3 agent reads the default database at `data/m3_catalogue.db`. The database is generated locally and excluded from Git.

## Commands

From the repository root, use the project Python environment.

```powershell
# Publish the vector index and catalogue together
python scripts/ingest_qdrant.py

# Rebuild just the catalogue from the configured PDFs
python scripts/extract_scheme_metadata.py

# Rebuild and export the relationships for inspection
python scripts/extract_scheme_metadata.py --export docs/reviews/m3-scheme-metadata.tsv

# Inspect the results from the agent console
python -m src.agents "components of Mission Shakti"
python -m src.agents "references for PMAY-U 2.0"
```

The standalone command skips embeddings and Qdrant. By default both jobs use OpenAI for scheme identification alongside local rules. This sends PDF text to the provider and may incur charges. Set OPENAI_API_KEY and optionally M3_METADATA_MODEL (default gpt-4o-mini). Use M3_METADATA_MODE=local for offline rule extraction only. A local-only rebuild replaces any prior LLM enrichment, so use a separate target for comparisons.

The staged database caches model responses in metadata_batches and reuses matching batches from the last published snapshot when the text, prompt, model and document context match. Evidence must appear on the cited page. Check scheme_aliases for printed abbreviations and scheme_review for unresolved or rejected proposals. Accepted rows retain review_required=1. A matching quote cannot prove the classification. Invalid response structure or provider failure stops publication.

Both commands accept --corpus-dir. For a separate snapshot use --db with the standalone job or --catalogue-db with ingestion. Use a dedicated database per corpus. The default destination is shared regardless of the Qdrant collection name. Use searchable PDFs or configure the existing OCR fallback for scans.

## Document-level checks during generation

The model returns a strict JSON schema through OpenAI Structured Outputs. The extractor validates each proposal locally after receiving the batch. Rebuilds reuse matching cached responses and apply the current checks without an additional model pass.

The extractor collects proposals across each PDF before resolving scheme names and parents. A printed long form followed by an acronym in parentheses can support acronym-only passages elsewhere in that PDF. Competing expansions, including some OCR errors, prevent automatic linking. Repeated mentions share one relationship record and retain their supporting passages in `scheme_evidence`. The Admin review screen groups repeated proposals by document, scheme, reason and relationship. Each decision remains specific to its proposal.

For quotation matching, the extractor tolerates case differences, whitespace and common typographic dashes and quotation marks. It stores the actual indexed passage. If the cited page fails, a quote of at least 24 characters can be relocated when it matches exactly one page after normalization. Paraphrases, unsupported names and ambiguous page matches still require review. The metadata rebuild summary compares proposals before and after the rebuild. A cleared proposal may have been resolved or dropped, so inspect published records separately.

## Shared retrieval chunks

For an existing versioned Qdrant collection, start with the following command from the repository root. Use the same database and collection as the running application. Keep ingestion idle.

```bash
python scripts/extract_scheme_metadata.py --map-only
```

This reads the published text and version without fetching vectors. It replaces only the SQLite `scheme_chunks` links in a transaction. It requires matching document names, maps unambiguous evidence on the same page to overlapping chunks, and prints the number of catalogue rows with at least one link. It makes no model calls and leaves the review queue, answers, existing metadata and Qdrant unchanged. An unmapped record can still be found through regular search. Mapping does not revalidate rejected proposals or reduce the Pending count.

For a fresh ingestion using shared chunks, opt in explicitly. New LLM calls can incur charges. The existing quotes and passages modes remain available.

```bash
M3_METADATA_MODE=llm M3_EVIDENCE_MODE=chunks python scripts/ingest_qdrant.py
```

This parses the PDFs once using the saved corpus settings, generates the configured chunks once and sends groups of the same chunks to the extractor. The model selects actual chunk IDs. The validator checks page text so an inherited heading alone cannot supply the evidence. Publication retains the original chunk IDs, source, page and version. The standalone extraction command with the same environment variables reconstructs chunks from local PDFs without writing vectors. A local snapshot different from the published version cannot supply retrieval hints. Re-run mapping after a legacy rebuild or a manual correction.

The planner can supply the exact scheme name or an alias in the policy tool's optional `scheme` field. Hybrid and lexical searches with reranking always run their normal search first. Up to five additional mapped candidates can join the reranking pool under the same metadata filters. Missing links, outdated versions, or an inaccessible catalogue leave the original search intact. Semantic-only and non-reranked searches do not use the links. Restart the backend after deploying the new code.

## Passage-ID pilot

Both extraction and vector ingestion accept the environment setting `M3_EVIDENCE_MODE=passages`. The default remains `quotes`. Page-level re-extraction in Admin still uses quotes. Switching formats requires new paid calls because the response schema and cache key change. Use a separate database to protect the production cache and review history.

Run from the repository root on the VM. The first command compares one batch per PDF in memory. The second example processes the entire configured corpus in a separate database and can be substantially more expensive.

```bash
python scripts/pilot_scheme_metadata.py --live
M3_METADATA_MODE=llm M3_EVIDENCE_MODE=passages python scripts/extract_scheme_metadata.py --db data/passage-trial.db
```

The extractor splits normalized page text into overlapping slices of up to 480 characters. Each ID identifies a page and character offset within that document. Pydantic defines the response fields. The strict schema limits evidence IDs to the current batch. Python validates the IDs again, checks the name or a verified acronym, checks parent resolution and requires the immediate parent to appear in a component passage. The saved text comes directly from the indexed page. These checks do not prove a relationship is semantically correct.

### Initial live comparison

Six gpt-4o-mini calls used the same 23 PDF pages across both formats. See the [initial results](../../reviews/m3-passage-pilot.jsonl). Relationships count distinct source, umbrella and name combinations in scheme_evidence, including matches to existing rule-based entries. Review rows can exceed proposals because one proposal can cite several passages.

| PDF and pages | Quotes accepted | Passage IDs accepted | Quote review rows | Passage review rows |
|---|---:|---:|---:|---:|
| PMFBY and RWBCIS 1-9 | 0 | 4 | 2 | 0 |
| Jal Jeevan Mission 34-37 | 0 | 3 | 4 | 5 |
| Defence Acquisition Procedure 1-10 | 1 | 2 | 2 | 7 |
| Total | 1 | 9 | 8 | 12 |

The pilot produced nine quote proposals and thirteen passage proposals. Eleven passage review rows lacked a matching scheme name and one contained an unknown ID. The batch-specific ID restriction, stricter component check and grouping of repeated failures were added after this comparison and tested offline. The numbers above describe the initial version. Before switching the default, rerun the comparison, check relationships manually and compare review workload on a larger representative sample.

## SQLite records

| Object | Purpose |
|---|---|
| documents, pages | File hashes, page numbers and full-text search |
| schemes | Legacy tags seeded only when a page anchor matches |
| entities | Unique names across documents |
| scheme_metadata | Source-specific primary, component and reference records with umbrella, immediate parent, evidence, page, extraction method, suggested tags and review flag |
| scheme_passages | Verified passage IDs, page text excerpts and relationship keys |
| passage_notes | Unsupported individual citations and informational mentions of an existing primary |
| scheme_evidence | Distinct source passages and tags for verified LLM proposals, including repeated mentions |
| primary_schemes | View of main subjects, including Acts, policies and schemes |
| scheme_components | View of subordinate schemes, entitlements and programme components |
| referenced_schemes | View of mentions outside the parent hierarchy |
| candidate_mentions | Unclassified title-like strings with their page occurrences, including ambiguous matches |

A scheme can be primary in its own PDF and a reference elsewhere. Reference rows are excluded from beneficiary discovery. The keyword fallback can still show a passage mentioning another programme. A mention does not establish an administrative link, eligibility, version or current status.

```sql
SELECT umbrella, parent, name, source, page, evidence
FROM scheme_components
WHERE umbrella = 'Mission Shakti'
ORDER BY parent, name;

SELECT level, COUNT(*) AS records, COUNT(DISTINCT name) AS distinct_names
FROM scheme_metadata GROUP BY level;

SELECT source FROM documents EXCEPT SELECT source FROM primary_schemes;
```

## Adding documents and improving extraction

1. Add the PDF to the configured directory and run either command. The job reads the configured file pattern and indexes every extractable page.
2. Inspect the [relationship export](../../reviews/m3-scheme-metadata.tsv). New documents can be recognized from a title such as “Green Jobs Scheme” or a labeled primary scheme. Explicit headings such as “Components: Training, Wage Support” and “Linked schemes: Transit Scheme” can produce rows without manual registration. A title pattern scan records other possible mentions for inspection. Run `python scripts/review_m3_catalogue.py` for the grouped review file.
3. Review unknown documents, OCR variants, lists that span pages and ambiguous references. Add aliases, document ID prefixes and parent relationships in [scheme_rules.json](../../../data/scheme_rules.json) for formats the generic rules miss. Each configured relationship still requires a matching name or alias in the document. A multi-primary publication does not automatically assign ambiguous references to both roots.
4. Check the underlying text before accepting a benefit or beneficiary category. Use [m3_schemes.tsv](../../../data/m3_schemes.tsv) for stable page-anchored tags. Generated tags are vocabulary hints from local context. The current extractor marks every generated row for review. Use the Admin review queue to correct flagged extraction proposals. Ordinary generated metadata with review_required=1 is separate from this queue.

## Reviewing proposals

Each successful extraction replaces the Pending queue for that catalogue. Unapproved proposals from the previous build disappear unless the current extraction flags them again. A failed build leaves the published queue and its last rebuild summary unchanged. Cleanup creates no rejection decisions.

After a CLI extraction, select **Refresh** in **Admin > Metadata review**. The latest rebuild summary compares distinct proposals with the queue immediately before publication. **Cleared** means a previous proposal is absent, **flagged again** means the same issue still exists and **new** means it was absent from the previous queue. Matching uses the document name and hash, page, reason and proposal. Cached results can flag the same issue again. Reject a proposal to suppress that exact issue on future builds of the same PDF.

The Pending count reflects later review decisions. The rebuild counts stay fixed until the next successful extraction. Older catalogues show the counts after their next rebuild.

Open **Admin > Workspace > Metadata review** after running extraction. Filter by proposal, document or reason. Check the indexed page text against the original PDF when OCR or formatting is uncertain. Select another indexed page if the proposed page was incorrect. Use an exact passage containing the corrected name and any printed aliases.

- **Approve and publish** writes to the active SQLite catalogue immediately with method manual and review_required=0. An approval for an existing source, umbrella and name updates that row. Approve parent schemes before their components. Choose beneficiary tags supported by the evidence.
- **Reject** removes this proposal from the queue. It does not delete a separately extracted scheme.
- **Re-extract this page** sends the selected text and proposal to OpenAI after confirmation and may incur charges. Choosing a suggestion updates the form. Explicit approval is required to publish.
- **Decision history** records the original proposal, reason, correction, optional note and timestamp. The application has one shared administrator account, so it cannot distinguish individuals.

Back up data/m3_catalogue.db.reviews.db alongside data/m3_catalogue.db. This separate SQLite file stores the decision history. All rebuild paths replay approvals for matching filenames and PDF hashes, and suppress identical resolved proposals. Changed documents and new proposals require fresh review. An approval with missing evidence or an unresolved parent returns to the queue. Decision history is shared only by builds targeting the same catalogue path. Qdrant vectors are unchanged.

## Failure handling

Run a single writer at a time. The job builds a temporary database, validates text availability and stages all records before vector publication. A PDF failure or failed Qdrant call leaves the prior catalogue intact. A successful replacement drops superseded and removed documents. SQLite file replacement and Qdrant publication are separate operations. If the final file replacement fails, close any application holding the file and rerun the standalone command against the same corpus. Avoid changing source files during ingestion.

Run `python -m pytest -q tests/test_scheme_metadata.py` for new-document detection, nested parent relationships, repeated builds, deleted files and rollback with a simulated Qdrant publisher.

### Resuming a model extraction

The job requests strict JSON output with primary, component and reference levels. It also normalizes common synonyms in returned records. Unknown levels, ambiguous primary relationships and malformed individual proposals go to scheme_review. Invalid batch envelopes and interrupted provider calls still stop publication.

Validated batches are checkpointed beside the catalogue in a .progress.db file. Rerun the same command with the same target after an interruption. Matching batches are reused and checkpoint rows are cleared after successful publication. Keep this file private because it contains model outputs with source excerpts. Runs before checkpoint support cannot be resumed.
