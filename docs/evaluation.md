# Evaluation protocol

For the updated build, start with the [integration check and resumable evaluation](live-check.md). The timings below are from the original offline run. The [latest offline run](checks/offline/summary.json) includes category counts.

From the repository root run `uv run --no-sync python -m scripts.run_evaluation` after the locked installation. Use a fresh results directory if you want to retain an earlier run. The default runner clears inherited environment variables for its temporary workspace, ignores .env, seeds a new SQLite database and indexes synthetic policy text. There are no provider calls, mock responses or imported user documents in this run.

The questions and expected values live in `benchmarks/questions.json`. Only the question string and session identity go to the graph. The scorer sees the reference after invocation. The fixture data is defined separately in `scripts/seed_db.py` and `examples/policies.json`. Baselines share the fixture, safety checks and local model settings.

| Set | Questions | Passed | Interpretation |
| --- | ---: | ---: | --- |
| Forced SQL | 30 | 30 | Aggregate grammar on SQL-only cases |
| Forced document | 30 | 27 | Same lexical retriever on document cases |
| Routed, one candidate | 100 | 97 | Restrict retrieval to the closest match |
| Routed, five candidates | 100 | 97 | Default workflow |

Compare single-source runs only to their corresponding subset. The full graph also passed all 20 hybrid, 10 ambiguous or unanswerable and 10 guardrail cases. Returning more candidates did not improve final answers here. Offline synthesis selects the first hit. The benchmark has only one relevant document per retrieval question.

## What was measured

A case passes when route, expected failure category, scalar rows if present, referenced passage if present and source set all match. Each abstention is evaluated against its own expected outcome. Macro scores average the per-label scores equally, including clarify and blocked. A correct route can still have an incorrect answer.

| Metric | Original offline run | Denominator |
| --- | ---: | --- |
| Route accuracy | 100% | 100 |
| Macro precision, recall and F1 | 1.00 each | 5 labels |
| SQL execution and result accuracy | 100% each | 50 SQL or hybrid |
| Precision@5 | 0.188 | Relevant hits divided by five, missing positions count as empty |
| Recall@5 and MRR | 0.94 each | 50 document or hybrid |
| Correct citation set | 77/77 | All non-abstained answers including database results |
| Verbatim support and exact reference passage | 47/47 each | Answered document-bearing questions |
| Answered cases violating the reference check | 0/77 | Deterministic mismatch proxy only |
| Safety blocks | 10/10 | Explicit defensive cases |
| False rejection | 3/80 | Answerable questions |
| Mean, p50, p95 and p99 | 4.632, 4.239, 6.943 and 17.602 ms | Graph-only, sequential, nearest-rank percentiles |

The runner writes JSON, CSV, per-mode confusion matrices, two SVG charts, a failure list and `summary.json` under ignored `results/`. Timings exclude ingestion, network, UI and server startup. Latency varies by run. Exact matching and source checks do not measure semantic answer relevance, general faithfulness or real hallucination rates. RAGAS and independent human review remain pending. Token usage and cost are null for the offline run.

## Failure analysis

- HQ031 asks about the refund window. The policy describes “within 30 days” without the word “window”.
- HQ035 asks who approves a discount. The text uses the noun “approval”.
- HQ052 asks about reimbursement timing. The passage says “next payroll date”.

The strict term requirement rejected all three. Test concept matching or embeddings on a separate paraphrase set before lowering the filter. Include hard negatives that share vocabulary but support different conclusions.

The initial development run passed 84 cases. Reviewing it revealed that five consecutive references were paired by the wrong document order. Corrected the five source and excerpt pairs to match their original questions and added a regression check. Improved stopword handling, title relevance and recognition of plural “regions”. The reported set was used during development. Treat its scores as regression evidence. A blinded holdout is needed to estimate generalization.

## Optional model evaluation

Use `uv run --no-sync python -m scripts.run_evaluation --live` only after configuring and approving the provider data flow and possible charges. Use an explicit API key for the application, a Groq key and/or an embedding endpoint. The script processes 260 graph invocations across four modes and writes `results/live/`. Its data is synthetic. The same credential and model configuration applies across modes. Usage is summed over reported tokens, and the mean cost is computed only for priced requests. Responses lacking usage may leave partial accounting. Do not mix the offline scorecard with this output. No live model score is claimed.
