# Golden sets

## Export failed cases for review

In the admin UI, open **Golden evaluations**, select a run, and click
**Export failed cases**. The Markdown download contains every failed case in
that run regardless of search/status filters. This is available in both the
React UI and Streamlit viewer. Runs with no failures have no export to download.

From the repository root, pass the saved golden-run ID:

```powershell
python scripts/export_golden_failures.py --run-id 4
```

This writes `docs/reports/golden_run_4_failures.md`, which can be checked into Git.
It includes saved questions, expectations, answers, judge explanations, scores,
citations, selected evidence and other retrieved candidates, plus reviewer-note
fields. It reads SQLite without modifying it and makes no API calls. It uses
historical run data rather than the current golden file. Missing evidence in
older runs is explicitly labelled. Existing reports are protected by default.

```powershell
python scripts/export_golden_failures.py --run-id 4 --db results.db --output docs/reports/run4_review.md
```

Add `--overwrite` only to replace an existing report and its review notes.
The script needs only standard Python; activating the application environment
is not required. The default database is `APP_RESULTS_DB` if set, otherwise the
repository's `results.db`.

## Official policy PDF corpus

In **Admin → Settings and runs → Golden → Golden set version**, choose a
benchmark and click **Save settings**. Existing selections stay unchanged
until you save. The CLI uses the saved path unless you supply `--golden-path`.

| Version | File in this directory |
| --- | --- |
| V1 · Original policy benchmark | `golden_set_official_policy_400.jsonl` |
| V2 · Revised answer key | `golden_set_official_policy_400_v2.jsonl` |

The earlier 126-question benchmark and custom JSONL paths remain available.
Recurring failure runs skip questions whose text or expected answer differs
between the selected runs or from the saved benchmark.
Both versions use the same 400 questions, IDs, evidence and source pages.
Compare systems on the same version. The revision changes only the expected
behavior for these nine cases, all prefixed with `POLICY400-`.

| Case | Required answer | Extra detail no longer required |
| --- | --- | --- |
| EASY-007 | Instalment proportions | Payment method |
| EASY-012 | Maximum boarding duration | Expense approval |
| EASY-034 | Review frequency | Supervising official |
| EASY-041 | Excluded acquisition categories | Separate organizational procedures |
| EASY-063 | Maximum temporary shelter duration | Admission and longer-term placement |
| EASY-068 | Minimum water quantity | Quality and delivery frequency |
| MEDIUM-154 | Fifteen-day wage formula | Total gratuity and service-year calculation |
| MEDIUM-175 | Groups covered | Government actions to promote coverage |
| MEDIUM-199 | Eligibility, initial limit and validity | Domestic use and later limit increases |

Any additional claims in an answer still need supporting evidence.

`golden_set_official_policy_400.jsonl` contains 400 source-reviewed, answerable
questions covering all 36 PDFs in `docs/official_policy_pdfs`. It replaces the
earlier template-based draft in that file.

- 100 easy questions retrieve directly stated facts.
- 200 medium questions combine related requirements, roles or qualifications.
- 100 tough questions apply rules to scenarios, calculate entitlements or
  distinguish exceptions and misleading inferences.

Each entry has a concrete `expected_behavior`, evidence text, one-based PDF
page references and source-file SHA-256 hashes. Evidence is whitespace-normalised
text from the cited pages; scanned pages use OCR. Page numbers refer to PDF page
positions, which can differ from printed page numbers. Document IDs retain the
`.txt` suffix used by the application's retrieval and evaluation schema.

Expectations are grounded in the supplied corpus versions, not subsequent policy
updates. Equivalent wording is acceptable. Scenario inputs are hypothetical;
their rules and calculations come from the cited provisions. Difficulty labels
are editorial classifications, not measured model success rates. Coverage means
every document is represented, not every provision is tested.

The 400 entries were checked for schema compatibility, unique IDs/questions,
difficulty counts, document coverage and evidence/page correspondence. Source
review is separate from running the RAG benchmark; no generation/judge run was
performed as part of this revision. The file is separate from the older set
below and does not automatically change the application's selected golden path.
For the official corpus, select `docs/goldenset/golden_set_official_policy_400.jsonl`.

## Earlier 14-document corpus

On 16 October 2026, a joined JSONL line was separated and missing source,
answerability, evaluation-type and evidence metadata was restored for
`GS3-05-03`. Its question, expected answer and required facets were preserved;
the manifest hash was refreshed. The set remains 126 questions.

`golden_set.jsonl` replaces the old 60/84/104-question files and uses fresh `GS3-...` identifiers. The default evaluation and validation commands load this file.

The set was authored against the 14 documents in `docs/corpus_txt` and their matching styled PDFs on 14 October 2026. It contains 126 questions:

- 35 answerable single-document questions.
- 28 unanswerable questions: two for each document, testing unsupported amounts, live statistics, current deadlines or individual case information.
- 63 answerable cross-document questions, each requiring facts from two or three documents.

Exactly half of the 126 questions require multiple documents. The other half contains 35 answerable and 28 unanswerable single-document questions. Every corpus document has single-document coverage and participates in cross-document cases.

Every answerable entry has concrete expected behavior and an `evidence` mapping from each required document to excerpts present in that document. Excerpts are anchors for review, not complete reference answers. Whitespace is normalised when checking them. Unanswerable questions test whether the answer is available in this corpus, even if an external source might answer them.

Questions cover programme facts, numerical units and calculations, eligibility boundaries, jurisdictions, service stages, date-sensitive notices and distinctions between applications, approvals and delivered outcomes. Local training-record codes and the removed casebooks are excluded. The actual corpus still contains some training/editorial material identified in `docs/reviews/corpus_content_audit_20261014.md`; creating this set did not clean or rewrite the corpus.

`golden_set_manifest.json` records the dataset version, coverage, counts and SHA-256 hashes of the golden set and every text/PDF source. Review the set and refresh the snapshot whenever corpus content changes. Its scores are not directly comparable with the retired sets, and it is a development benchmark rather than an independently held-out generalisation measure.

From the repository root:

```powershell
python scripts/validate_corpus_pdfs.py
python scripts/validate_golden_set.py
python scripts/run_golden_set.py
```

The first two commands validate locally without generation/judge API calls. The last command runs evaluation using the configured retrieval index and judge; rebuild the index after corpus changes before using its scores. Validation does not measure answer quality or establish that all expected claims are semantically entailed just because their evidence fragments exist.
