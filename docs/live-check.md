# Checking the Groq and Ollama workflows

Start in a fresh extraction of the corrected project. Keep the old folder for comparison. Copy your existing private `.env` file into the folder containing `pyproject.toml`. Keep it out of version control. Confirm your non-secret settings match the following values and that `API_KEYS` and `GROQ_API_KEY` are still populated.

```dotenv
DEMO=true
SQL_MODEL=openai/gpt-oss-120b
EMBEDDING_URL=http://localhost:11434
EMBEDDING_MODEL=all-minilm
REVIEW_EXCERPTS=true
```

Keep Ollama running with the embedding model installed. Run the following commands in PowerShell. Both live commands use a temporary demo database and the bundled synthetic policies. They send questions and schema or candidate passages to Groq and text to the configured embedding server. Check your [account limits](https://console.groq.com/settings/organization/limits) and billing first. Each live call may consume quota or incur charges. The runner needs neither a user database nor a web server.

## First check

```powershell
uv sync --locked --extra dev
uv run --no-sync python -m scripts.run_evaluation --live --smoke
```

Look for three PASS lines. This normally makes four Groq requests before retries.

| ID | What the evaluator checks |
| --- | --- |
| HQ001 | North revenue equals 2,400 and cites the database |
| HQ032 | The shipping excerpt states four business days and cites shipping.txt |
| HQ061 | Atlas totals 35 units and the refund excerpt gives the 30-day rule, with both sources |

If any check fails, read the terminal messages and `results/smoke/failures.md`. A mismatch means the answer or sources failed a benchmark check. Inspect `results/smoke/full.json` for that ID. Avoid sharing your credentials or unfiltered provider logs.

## Full benchmark

After the three checks pass, run the following once.

```powershell
uv run --no-sync python -m scripts.run_evaluation --live --full-only
```

This runs just the 100 routed cases. Up to 50 SQL calls and 55 evidence reviews are possible before retries. The default interval between Groq request starts is seven seconds. This includes the two calls within a hybrid question. Actual limits vary. With the default interval, allow roughly 12 minutes plus ingestion, retries and any quota reset.

The command writes to `results/live_v3/`. A checkpoint records the completed questions. On a persistent rate limit, authorization failure or selected transport errors the program pauses and saves the interrupted attempt separately. After the provider recovers, continue with the same settings.

```powershell
uv run --no-sync python -m scripts.run_evaluation --live --full-only --resume
```

The interrupted question is rerun, which can repeat a billable operation. Completed failures stay in the score. An interruption during a question can leave that attempt unrecorded. Checkpoint compatibility covers the code, questions, fixture, lockfile and non-secret settings. To start a fresh experiment, move the entire previous live_v3 folder elsewhere. The original four-mode command remains available as `--live` alone and uses the older `results/live/` destination. It consumes more quota and lacks resume support.

## Diagnose failed checks

| Code | What to check |
| --- | --- |
| http_429 | Review the account's request and token limits. Wait for the relevant quota to refresh. |
| http_401, http_403, http_404 | Check the key, permissions and selected model for that service. |
| http_400 | Inspect compatibility of the request and model settings. |
| timeout, transport_error | Check the service named by the failed node. Document retrieval uses Ollama. SQL and evidence selection use Groq. |
| completion_truncated, empty_content | The provider ended before returning usable structured content. |
| sql_schema_mismatch, evidence_schema_mismatch | The model output failed local validation. |
| sql_validator_failed | Inspect the query policy. Keep validation enabled. |
| insufficient_evidence | No suitable passage was found or selected. This is expected for some questions. |

## Interpret results

Use `summary.json` for the main score and the category counts. Read `full.csv`, `failures.md` and `interruptions.json` together. Report interruptions and any repeated attempts. The accuracy on completed cases and operational reliability are separate measures. Request attempts and HTTP 429 counters include recorded interruptions. Tokens from interrupted attempts have a separate field. Token usage may be missing on errors. The estimated cost is a mean for priced results only.

The 100 cases include 80 answerable questions, 10 ambiguity or unknown cases and 10 guardrail tests. SQL correctness covers 50 SQL-dependent cases. Recall@5 covers all 50 document-dependent questions, including hybrid cases that stopped before reaching retrieval. The retrieval_attempts field counts how many of those reached the search node. Routing is deterministic. The scorer checks exact references and passages. These checks cannot establish general faithfulness or hallucination rates. The benchmark uses synthetic development data. Do not compare a three-case check against the full score or present offline accuracy as live inference quality. Wall-clock graph latencies include benchmark pacing and retries. They cannot be presented as application response times.

## What changed

A 384-dimensional simulated embedding response reproduced an UnboundLocalError in VectorStore.search. The title boost read query terms that only the keyword branch initialized. Query terms are now initialized for both paths. The lexical subset filter remains exclusive to keyword mode.

The V2 run recorded 43 SQL agent errors without the underlying causes. The patch adds sanitized diagnostic codes, retries with bounded delays, separate subquestions for the SQL and document stages and schema-constrained GPT-OSS output. SQL still passes through validation and read-only execution. The original questions, reference values, SQL protection and pass rules are unchanged. See [structured outputs](https://console.groq.com/docs/structured-outputs) and [rate limits](https://console.groq.com/docs/rate-limits) for provider details.

The uploaded source subset was combined with the matching project archive to restore the policy fixtures, UI, documentation and build files. The user's 180-second embedding timeout is retained. The new tests simulate network responses while exercising the graph and SQLite. No provider-backed score is bundled.
