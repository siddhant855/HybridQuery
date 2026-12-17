# HybridQuery

Ask a question that spans a sales table and a policy document. HybridQuery routes it through a LangGraph workflow, validates SQL before execution and returns the numbers alongside a cited excerpt. A FastAPI service owns data access. Streamlit calls that service over HTTP.

**Try it locally.** The included SQLite demo generates 15 synthetic sales records and indexes 30 short synthetic policies. Its constrained aggregate parser and keyword retrieval run without accounts or model downloads. Groq SQL generation, optional passage review and an Ollama embedding endpoint are separate integrations.

![Hybrid question answered in the local Streamlit app](docs/screenshots/workspace.png)

## Verify the integrations

Use the [Windows live check](docs/live-check.md) for a three-question check and a resumable 100-question run. The [offline report](docs/checks/offline/summary.json) and [test log](docs/checks/pytest.txt) document the checks on this build. On Linux with Python 3.12, 73 tests passed with 93.65% statement coverage of src. The external PostgreSQL test was excluded. Provider tests used simulated replies. The offline benchmark passed 97/100, including 77/80 answerable cases. Live accuracy on this version is pending.

## Start here

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). If you received a source ZIP, extract it and start in the directory containing `pyproject.toml`. The clone command is for the upstream project once these changes are integrated.

```sh
git clone https://github.com/siddhant855/HybridQuery.git
cd HybridQuery
```

Run these commands from the project root on Linux or Windows PowerShell. No environment file is required for the local demo.

```sh
uv sync --locked --extra dev
uv run --no-sync uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

In a second terminal in the same folder run

```sh
uv run --no-sync streamlit run streamlit_app.py --server.address 127.0.0.1
```

Open [the workspace](http://127.0.0.1:8501) and select **Load demo**. Leave the token blank for this local configuration. The backend creates `data/demo.key`. Keep it private. After a reload, a new workspace opens. Use **Session details** with your original session ID and token to reopen indexed documents.

| Ask | Route | What to check |
| --- | --- | --- |
| Total revenue for North | SQL | 2,400 across three products |
| Explain the refund policy | Document | The 30-day rule and refund.txt |
| Total units for Atlas and the shipping policy | Hybrid | 35 units and four business days |
| Explain dental benefits | Document | Insufficient evidence |

For Docker, use `docker compose up --build` with a current Compose plugin. The two ports bind to localhost. See [deployment and secrets](docs/deployment.md) for private hosting, optional PostgreSQL and operational limits.

## Design

```mermaid
flowchart TD
 UI[Streamlit] --> API[FastAPI]
 API --> W[Session and authorization]
 W --> G[LangGraph]
 W --> I[Upload and indexing]
 G --> S[SQLGlot and SQLAlchemy]
 G --> R[Passage search]
 I --> V[(SQLite index)]
 R --> V
 S --> D[(SQLite, PostgreSQL or MySQL)]
 G -. optional .-> M[Groq]
```

The graph has **11 nodes**. Most run deterministic Python. SQL generation and passage selection can call a model. The happy paths are shown below. Guardrail blocks and downstream errors go to the output check.

```mermaid
flowchart TD
 A[Input guardrail] --> B[Router]
 B -->|SQL or hybrid| C[Schema retrieval]
 C --> D[SQL agent] --> E[SQL validator] --> F[SQL executor]
 B -->|Documents| G[Document retrieval]
 F -->|Hybrid| G
 G --> H[Groundedness critic] --> I[Synthesis]
 F -->|SQL only| I
 I --> J[Output guardrail] --> K[Cost logger]
 A -->|Blocked| J
 B -->|Clarify| J
```

[Architecture](docs/architecture.md) covers failure modes and trade-offs. [Audit](docs/audit.md) records the changes and migration boundaries.

## API

Open [Swagger UI](http://127.0.0.1:8000/docs). Use the same bearer token and optional `X-Session` for related requests. The first configured token can inspect schema and generated SQL. Each user needs a separate random token.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health, /ready | Process and index checks |
| POST | /api/v1/database/connect | Select demo or configured source |
| GET | /api/v1/database/schema | Approved columns |
| POST | /api/v1/documents/upload | Multipart field `file` for PDF, TXT, CSV, DOCX or XLSX |
| GET, DELETE | /api/v1/documents, /api/v1/documents/{id} | List or remove an owned file |
| POST | /api/v1/query | Submit a question |
| GET | /api/v1/metrics | Recent session observations |
| POST | /api/v1/feedback | Record request_id and vote of up or down |

This Python example runs after startup with the local demo settings.

```python
from pathlib import Path
import httpx

headers = {"Authorization": "Bearer " + Path("data/demo.key").read_text().strip()}
with httpx.Client(
    base_url="http://127.0.0.1:8000/api/v1/", headers=headers, timeout=30, trust_env=False
) as api:
    api.post("database/connect", json={"source": "demo"}).raise_for_status()
    response = api.post("query", json={"question": "Total revenue for North"})
    print(response.raise_for_status().json())
```

## Verification

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src scripts streamlit_app.py
uv run --no-sync pytest -m "not live" --cov=src --cov-report=term-missing --cov-fail-under=80
uv run --no-sync python -m scripts.run_evaluation
```

One offline development run passed **97 of 100** checks. The SQL result matched on 50/50 applicable questions. Retrieval found the reference source in the top five for 47/50 cases. Three paraphrases led to abstentions. These figures describe a small, template-heavy development set with known answers. Hosted model quality and unseen-domain performance remain unmeasured.

[Evaluation protocol](docs/evaluation.md) · [Evaluation screen](docs/screenshots/evaluation.png)

## Repository map

| Location | Role |
| --- | --- |
| `src/api`, `src/services` | HTTP schemas, session lifecycle, model and UI clients |
| `src/agents`, `src/guardrails` | Typed graph, routing, SQL policy and filtering |
| `src/db`, `src/ingestion` | Pooled connections, parsing and persistent retrieval |
| `src/evaluation`, `benchmarks` | Scoring and frozen question definitions |
| `scripts`, `examples` | Database fixtures, policies and benchmark runner |
| `tests`, `.github/workflows` | Unit, integration, evaluation and CI checks |
| `streamlit_app.py`, `config.yaml`, `.env.example` | Views, defaults and optional settings |

## Operating limits

Local files contain readable text. Use synthetic or approved data. The optional model sees the redacted question and allowed schema. Enabling `REVIEW_EXCERPTS` sends passages to the model. Configuring `EMBEDDING_URL` sends text to that endpoint. Pattern filters can miss personal data.

The SQL subset handles one approved table. The local grammar expects one aggregate and combines it with a document topic using “and”. The search scans a session's chunks. Session counters, feedback and connections live in one process. Next steps include independent human-written questions, external database integration tests and durable multi-worker session management.

**Project author** · [Siddhant Thete](https://github.com/siddhant855) · [LinkedIn](https://www.linkedin.com/in/siddhant-thete/)

The changes described in the audit were prepared with AI assistance and require author review.
