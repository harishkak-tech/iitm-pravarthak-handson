# Week 18 · Single-agent evaluation

**Offline engineering run · 19 December 2026.** [Raw observations](m3-probes.json) from [ten scripted tasks](../../scripts/eval_m3.py) exercise SQLite discovery, arithmetic, default-denied provider requests and blocked input. No generation model, external provider or human judge participated. The historical [M2 result](../runs/golden_eval_summary.json) uses 126 different questions. No paired improvement can be inferred.

| KPI | Historical M2 | M3 offline observation | Measurement |
|---|---:|---:|---|
| Task success | 114/126 | 10/10 | Expected status, marker and applicable source check. Includes correct refusals. |
| Grounded responses | 86/95 | Unmeasured | Requires adjudication of generated claims |
| Hallucinations | 9/95 | Unmeasured | Requires independent review of unsupported claims |
| Retrieval hits | 95/98 | 6/6 catalogue probes | Checks one expected source prefix per probe. This is not vector recall or exhaustive scheme coverage. |
| Cost/query | USD 0.000316 generation | USD 0 provider spend | No provider calls. Local compute excluded. Unknown live provider prices remain null. |
| Latency p50 / p95 | 9.47 / 13.54 s | 0.022 / 0.046 s | Nearest rank for local graph execution, including construction. No human waiting. |
| Tool success | N/A | 8/8 | Successful logical executions divided by invoked tools. Excludes denied steps. |
| Escalation | N/A | 2/10 | Two requests required approval and were denied by the offline harness. |

## Interpretation and next measurements

The tests confirm the expected local paths. They cannot establish accuracy on real enquiries. In particular, a candidate page may mention urban residents and youth in different contexts. Keep candidate passages visually separate from tagged entries and measure false matches before broadening the catalogue.

Weeks 13–17 have no saved comparable agent runs. For a valid trend, run the same approved corpus, questions and judge on M2 and M3. Record tool selection, all attempts, actual provider charges, approvals, unsupported claims and human corrections. Separate waiting time from execution latency. Review all eight metrics before claiming a Week 18 improvement.
