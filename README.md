# HybridQuery

**An AI-powered hybrid query engine for intelligent querying across structured databases and unstructured documents.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-1C3C3C)
![Streamlit](https://img.shields.io/badge/Streamlit-Frontend-FF4B4B?logo=streamlit&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Supported-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-73%20Passed-brightgreen)
![Coverage](https://img.shields.io/badge/Coverage-93.65%25-brightgreen)
![Offline Benchmark](https://img.shields.io/badge/Offline%20Benchmark-97%25-brightgreen)

## Overview

HybridQuery combines **Text-to-SQL, Retrieval-Augmented Generation (RAG), and agentic workflow orchestration** to answer natural-language questions spanning relational databases and unstructured documents through a unified interface.

Traditional Text-to-SQL systems primarily operate on structured databases, while conventional RAG systems retrieve information from documents. HybridQuery integrates both approaches, enabling users to retrieve numerical insights and supporting textual evidence within a single query.

The system implements an **11-node LangGraph workflow**, a **FastAPI backend**, secure SQL validation, persistent document retrieval, and source-grounded responses.

It supports a fully local demonstration without external API credentials, alongside optional live LLM and semantic embedding integrations.

## Performance Highlights

| Metric | Verified Result |
|---|---:|
| Controlled offline benchmark success | **97%** |
| Offline routing accuracy | **100%** |
| Offline SQL correctness | **100%** |
| Offline retrieval Recall@5 | **94%** |
| Offline hybrid query success | **100%** |
| Automated tests passed | **73/73** |
| Source code statement coverage | **93.65%** |
| Live integration smoke tests | **3/3 passed** |

Offline results use deterministic model substitutes and a controlled development dataset. Live smoke tests use GPT-OSS-120B via Groq and All-MiniLM via Ollama.

Full live benchmark results are pending.

## Application Preview

![Hybrid question answered in the local Streamlit app](docs/screenshots/workspace.png)

HybridQuery provides a unified workspace for querying databases, uploading documents, inspecting answers, reviewing source citations, and monitoring execution traces.

The included demo generates 15 synthetic sales records and indexes 30 short synthetic policies, allowing users to explore the application without connecting an external database.

## Key Features

### Hybrid AI Query Processing

- Natural-language querying across structured and unstructured data.
- Automatic routing between SQL, document retrieval, and hybrid workflows.
- Combined numerical results and cited document evidence.
- Clarification and abstention when information is insufficient.

### Agentic Workflow Orchestration

- Eleven-node LangGraph workflow.
- Typed workflow state and conditional execution.
- Schema retrieval and SQL generation.
- Document retrieval and groundedness checking.
- Answer synthesis and output validation.

### Secure Text-to-SQL

- Optional LLM-powered SQL generation.
- SQL parsing and validation using SQLGlot.
- Approved-table and approved-column restrictions.
- Read-only query execution.
- SQLAlchemy-based database connectivity.
- Support for SQLite and configured PostgreSQL or MySQL sources.

### Retrieval-Augmented Generation

- Document ingestion for PDF, TXT, CSV, DOCX, and XLSX.
- Persistent, session-isolated document indexing.
- Keyword retrieval for the account-free local demo.
- Optional semantic retrieval using Ollama embeddings.
- Source citations and evidence-grounded answers.
- Optional LLM-assisted passage selection.

### Backend Engineering

- FastAPI REST service.
- Ten API operations for database access, document management, querying, metrics, and feedback.
- Authentication and session isolation.
- Request and response validation.
- Reusable database connections.
- Health and readiness checks.

### Security and Reliability

- Input and output guardrails.
- SQL policy enforcement.
- Document ownership validation.
- Sensitive-data pattern filtering.
- Provider error diagnostics.
- Rate-limit handling and retry mechanisms.
- Resumable benchmark execution.

### Evaluation and Observability

- Reproducible 100-question evaluation benchmark.
- Automated unit and integration tests.
- SQL correctness and retrieval quality measurements.
- Execution traces and latency measurements.
- LLM token usage tracking.
- Baseline and ablation evaluation configurations.
- Structured JSON and CSV evaluation reports.

## Technology Stack

| Layer | Technologies |
|---|---|
| Programming Language | Python |
| Backend | FastAPI, Pydantic, Uvicorn |
| AI Orchestration | LangGraph |
| Large Language Model | GPT-OSS-120B via Groq |
| Embedding Model | All-MiniLM via Ollama |
| Retrieval | Semantic search, keyword retrieval |
| Document Index | Persistent SQLite index |
| Databases | SQLite, PostgreSQL, MySQL |
| SQL Validation | SQLGlot |
| Database Connectivity | SQLAlchemy |
| Frontend | Streamlit |
| Testing | Pytest |
| Code Quality | Ruff, MyPy |
| Dependency Management | uv |
| DevOps | Docker, Docker Compose, GitHub Actions |

## System Architecture

```mermaid
flowchart TD
    UI[Streamlit Frontend] --> API[FastAPI Backend]
    API --> W[Session and Authorization]

    W --> G[LangGraph Workflow]
    W --> I[Document Upload and Indexing]

    G --> S[SQLGlot and SQLAlchemy]
    G --> R[Document Passage Search]

    I --> V[(Persistent SQLite Index)]
    R --> V

    S --> D[(SQLite / PostgreSQL / MySQL)]

    G -. Optional LLM Integration .-> M[Groq]
```

### Architecture Overview

The Streamlit frontend communicates with the FastAPI backend over HTTP.

FastAPI manages authentication, session ownership, database connections, document ingestion, and query execution.

LangGraph coordinates the SQL and document retrieval pipelines. SQLGlot validates generated SQL before SQLAlchemy executes it against an approved database source.

The document retrieval pipeline searches a persistent session-isolated index and returns relevant passages for grounded answer synthesis.

Optional model integrations enable live SQL generation, passage review, and semantic embeddings.

## LangGraph Workflow

HybridQuery implements an eleven-node workflow with conditional routing and validation.

```mermaid
flowchart TD
    A[1. Input Guardrail] --> B[2. Router]

    B -->|SQL or Hybrid| C[3. Schema Retrieval]
    C --> D[4. SQL Agent]
    D --> E[5. SQL Validator]
    E --> F[6. SQL Executor]

    B -->|Documents| G[7. Document Retrieval]
    F -->|Hybrid| G

    G --> H[8. Groundedness Critic]
    H --> I[9. Synthesis]

    F -->|SQL Only| I

    I --> J[10. Output Guardrail]
    J --> K[11. Cost Logger]

    A -->|Blocked| J
    B -->|Clarification Required| J
```

| Node | Responsibility |
|---|---|
| Input Guardrail | Inspect incoming questions for prohibited or unsafe operations |
| Router | Determine whether a query requires SQL, documents, hybrid processing, or clarification |
| Schema Retrieval | Retrieve approved database schema information |
| SQL Agent | Generate a SQL query using the local parser or configured LLM |
| SQL Validator | Enforce approved SQL syntax and access policies |
| SQL Executor | Execute validated read-only queries |
| Document Retrieval | Retrieve relevant document passages |
| Groundedness Critic | Check available supporting evidence |
| Synthesis | Assemble numerical results and textual evidence |
| Output Guardrail | Validate the final response |
| Cost Logger | Record available execution and model usage information |

Most workflow nodes use deterministic Python logic. SQL generation and optional passage selection can invoke a configured language model.

See [Architecture Documentation](docs/architecture.md) for implementation details, failure modes, and design trade-offs.

## Getting Started

### Prerequisites

- Python 3.12
- Git
- [uv](https://docs.astral.sh/uv/)
- Ollama, optional for live semantic embeddings
- Groq API key, optional for live LLM inference

The local demo does not require an external API key or embedding model download.

### 1. Clone the Repository

```bash
git clone https://github.com/siddhant855/HybridQuery.git
cd HybridQuery
```

### 2. Install Dependencies

```bash
uv sync --locked --extra dev
```

The dependency lockfile provides reproducible package versions.

### 3. Start the FastAPI Backend

```bash
uv run --no-sync uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

### 4. Start the Streamlit Frontend

Open a second terminal in the project root.

```bash
uv run --no-sync streamlit run streamlit_app.py --server.address 127.0.0.1
```

### 5. Open the Application

| Interface | URL |
|---|---|
| Streamlit Workspace | http://127.0.0.1:8501 |
| FastAPI Swagger UI | http://127.0.0.1:8000/docs |
| FastAPI ReDoc | http://127.0.0.1:8000/redoc |
| Health Check | http://127.0.0.1:8000/health |

Select **Load demo** in the Streamlit workspace.

Leave the token blank when using the default local demo configuration. The backend generates a local token in `data/demo.key`.

Keep this file private.

After a reload, a new workspace opens. Use **Session details** with the original session ID and token to reopen previously indexed documents.

## Example Queries

| Question | Expected Route | Expected Result |
|---|---|---|
| Total revenue for North | SQL | Revenue of 2,400 across three products |
| Explain the refund policy | Document | The 30-day refund rule with a source citation |
| Total units for Atlas and the shipping policy | Hybrid | 35 units and a four-business-day shipping policy |
| Explain dental benefits | Document | Insufficient evidence |

These examples use the included synthetic demonstration dataset.

## Live AI Integration

HybridQuery supports optional live LLM generation and semantic document retrieval.

### Configure Ollama

Install [Ollama](https://ollama.com/) and download the embedding model:

```bash
ollama pull all-minilm
```

Start Ollama if it is not already running:

```bash
ollama serve
```

Verify the model:

```bash
ollama list
```

### Configure Groq

Create an API key through the [Groq Console](https://console.groq.com/).

Create a `.env` file from `.env.example` and configure the required values:

```dotenv
DEMO=true

API_KEYS=YOUR_RANDOM_APPLICATION_TOKEN
GROQ_API_KEY=YOUR_GROQ_API_KEY

SQL_MODEL=openai/gpt-oss-120b

EMBEDDING_URL=http://localhost:11434
EMBEDDING_MODEL=all-minilm

REVIEW_EXCERPTS=true
```

Generate a random application authentication token using:

```bash
uv run --no-sync python -c "import secrets; print(secrets.token_urlsafe(32))"
```

The application authentication token is separate from the Groq API key.

Never commit `.env`, authentication tokens, or provider credentials to version control.

Model availability, provider quotas, and API pricing depend on the provider account.

See the [Windows Live Integration Guide](docs/live-check.md) for detailed instructions.

## API Documentation

Interactive API documentation is available through [Swagger UI](http://127.0.0.1:8000/docs).

Use the same bearer token and optional `X-Session` header for related requests.

The first configured token can inspect approved schema information and generated SQL. Separate users should have separate random authentication tokens.

### API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application health check |
| GET | `/ready` | Application readiness check |
| POST | `/api/v1/database/connect` | Select demo or configured database source |
| GET | `/api/v1/database/schema` | Retrieve approved schema information |
| POST | `/api/v1/documents/upload` | Upload and index a document |
| GET | `/api/v1/documents` | List session-owned documents |
| DELETE | `/api/v1/documents/{id}` | Delete an owned document |
| POST | `/api/v1/query` | Submit a natural-language question |
| GET | `/api/v1/metrics` | Retrieve recent session observations |
| POST | `/api/v1/feedback` | Submit feedback for a query |

### Python API Example

The following example works with the default local demo configuration after starting the backend.

```python
from pathlib import Path

import httpx

token = Path("data/demo.key").read_text().strip()

headers = {
    "Authorization": f"Bearer {token}"
}

with httpx.Client(
    base_url="http://127.0.0.1:8000/api/v1/",
    headers=headers,
    timeout=30,
    trust_env=False,
) as api:

    api.post(
        "database/connect",
        json={"source": "demo"},
    ).raise_for_status()

    response = api.post(
        "query",
        json={
            "question": "Total revenue for North"
        },
    )

    print(response.raise_for_status().json())
```

## Evaluation Framework

HybridQuery includes a reproducible benchmark covering five query categories.

| Category | Questions |
|---|---:|
| Text-to-SQL | 30 |
| Document Retrieval | 30 |
| Hybrid SQL + RAG | 20 |
| Ambiguous or Unanswerable Queries | 10 |
| Security and Guardrails | 10 |
| **Total** | **100** |

Benchmark questions and expected answers are stored in the `benchmarks/` directory.

The evaluation framework measures applicable metrics including:

- Overall benchmark success.
- Routing accuracy.
- SQL execution correctness.
- Precision@5 and Recall@5.
- Mean Reciprocal Rank.
- Reference evidence and citation matching.
- Unsupported answer detection.
- Guardrail effectiveness.
- False rejection rate.
- Response latency.
- Available LLM token consumption.
- Estimated inference cost when pricing information is configured.

Independent semantic faithfulness and answer relevance evaluation remain future work.

## Offline Benchmark Results

The controlled offline benchmark uses synthetic business data, synthetic policy documents, and deterministic model substitutes.

| Metric | Result |
|---|---:|
| Total benchmark questions | 100 |
| Successful benchmark cases | 97 |
| Overall success rate | 97% |
| Answerable cases passed | 77/80 |
| Routing accuracy | 100% |
| SQL correctness | 50/50 |
| Retrieval Recall@5 | 47/50 |
| Hybrid query success | 100% |

Three paraphrased questions resulted in abstentions.

These results demonstrate controlled system functionality and reproducibility. They do not establish performance on arbitrary databases, unseen document collections, or external production workloads.

[Offline Evaluation Report](docs/checks/offline/summary.json)

## Live Integration Results

The live integration smoke test was executed using:

- **LLM:** OpenAI GPT-OSS-120B via Groq.
- **Embedding model:** All-MiniLM via Ollama.
- **Database:** SQLite synthetic demonstration dataset.

### Pipeline Verification

| Pipeline | Result |
|---|---|
| Text-to-SQL | Passed |
| Document Retrieval | Passed |
| Hybrid SQL + RAG | Passed |

### Measured Smoke Test Results

| Metric | Result |
|---|---:|
| Questions evaluated | 3 |
| Successful cases | 3/3 |
| Overall smoke test success | 100% |
| Routing accuracy | 100% |
| SQL correctness | 100% |
| Retrieval Precision@5 | 20% |
| Retrieval Recall@5 | 100% |
| Mean Reciprocal Rank | 1.0 |
| Citation correctness | 100% |
| Unsupported answers | 0 |
| Total reported LLM tokens | 1,050 |
| Groq API attempts | 4 |
| API rate-limit errors | 0 |
| Average latency | 7.18 seconds |
| P50 latency | 6.58 seconds |
| P95 latency | 13.83 seconds |

Latency includes intentional API request pacing. Inference cost was not measured.

The smoke test confirms that all three core pipelines can operate with live AI integrations. Its three-question sample is insufficient to establish general model accuracy or production latency.

### Full Live Benchmark Status

The complete 100-question live benchmark is pending completion due to provider API quota limits.

No final live accuracy or architectural superiority claim is made until the evaluation completes.

## Reproducing the Results

### Run the Offline Benchmark

```bash
uv run --no-sync python -m scripts.run_evaluation
```

### Run the Live Smoke Test

```bash
uv run --no-sync python -m scripts.run_evaluation --live --smoke
```

### Run the Full Live Benchmark

```bash
uv run --no-sync python -m scripts.run_evaluation --live --full-only
```

### Resume an Interrupted Benchmark

```bash
uv run --no-sync python -m scripts.run_evaluation --live --full-only --resume
```

The checkpoint mechanism allows interrupted evaluations to resume without repeating completed questions.

Keep the model configuration and benchmark inputs unchanged when resuming.

Live evaluation requires valid provider access and consumes API quota.

### Evaluation Outputs

Evaluation runs generate structured results under the `results/` directory.

Depending on the evaluation configuration, outputs include:

- JSON summary reports.
- Per-question evaluation results.
- CSV reports.
- Confusion matrices.
- Performance charts.
- Failure analysis.
- Resume checkpoints.

See the [Evaluation Protocol](docs/evaluation.md) for scoring details and evaluation limitations.

![Evaluation interface](docs/screenshots/evaluation.png)

## Software Testing and Code Quality

The project includes automated tests covering core application behavior, API operations, retrieval, SQL validation, security controls, and evaluation logic.

| Verification | Result |
|---|---:|
| Automated tests passed | 73/73 |
| Source statement coverage | 93.65% |
| Coverage threshold | 80% |
| Ruff lint checks | Passed |
| Ruff formatting checks | Passed |
| MyPy type checks | Passed |

These checks were performed on Linux using Python 3.12.

The external PostgreSQL test was excluded from this reported test run. Provider integration tests used simulated responses.

### Run Automated Tests

```bash
uv run --no-sync pytest -m "not live" --cov=src --cov-report=term-missing --cov-fail-under=80
```

### Run Linting

```bash
uv run --no-sync ruff check .
```

### Verify Formatting

```bash
uv run --no-sync ruff format --check .
```

### Run Static Type Checking

```bash
uv run --no-sync mypy src scripts streamlit_app.py
```

[Test Verification Log](docs/checks/pytest.txt)

## Docker Deployment

The repository includes Docker and Docker Compose configuration for containerized execution.

With Docker and a current Compose plugin installed, run:

```bash
docker compose up --build
```

The configured application ports bind to localhost.

Docker deployment configuration is included, but successful container execution has not been independently verified for this build.

See [Deployment and Secrets](docs/deployment.md) for private hosting, database configuration, and operational limitations.

## Security and Data Privacy

HybridQuery implements multiple layers of application-level security.

### SQL Security

- Approved database tables and columns.
- SQL parsing and validation before execution.
- Read-only query policies.
- Restricted SQL grammar and expressions.
- Rejection of unsupported or prohibited operations.

### API Security

- Bearer-token authentication.
- Session isolation.
- Document ownership checks.
- Request validation.
- Controlled access to schema information.

### Data Handling

- Local document indexes contain readable text.
- The optional language model receives the redacted question and approved schema information.
- Enabling `REVIEW_EXCERPTS` sends selected document passages to the configured model.
- Configuring `EMBEDDING_URL` sends text to the configured embedding endpoint.
- Pattern-based filtering can miss sensitive or personally identifiable information.

Use synthetic or explicitly approved data. Do not expose credentials, confidential documents, or production databases without appropriate authorization and additional security review.

Application-level guardrails are not a substitute for database-level read-only permissions and proper infrastructure security.

## Repository Structure

| Location | Responsibility |
|---|---|
| `src/api/` | FastAPI endpoints and HTTP schemas |
| `src/services/` | Application services, session lifecycle, and integration clients |
| `src/agents/` | LangGraph workflow and agent execution |
| `src/guardrails/` | Input, output, and SQL policy enforcement |
| `src/db/` | Database connections and query execution |
| `src/ingestion/` | Document parsing, embeddings, and retrieval |
| `src/evaluation/` | Benchmark scoring and evaluation logic |
| `benchmarks/` | Benchmark questions and expected answers |
| `scripts/` | Evaluation runner and supporting utilities |
| `examples/` | Demonstration data and policies |
| `tests/` | Automated test suite |
| `docs/` | Architecture, evaluation, deployment, and verification documentation |
| `.github/workflows/` | Automated CI workflows |
| `streamlit_app.py` | Streamlit frontend |
| `config.yaml` | Application configuration defaults |
| `.env.example` | Environment configuration template |
| `pyproject.toml` | Project metadata and dependencies |
| `uv.lock` | Reproducible dependency lockfile |

## Design Decisions and Trade-offs

### Unified Query Orchestration

LangGraph provides explicit workflow state, conditional execution, and modular processing nodes. This makes routing, SQL validation, retrieval, and response synthesis independently inspectable.

### Deterministic Local Mode

The local demonstration uses a constrained aggregate parser and keyword retrieval. This allows the application to run without paid model access and provides reproducible functional testing.

### Optional Live Models

Live LLM and embedding integrations are configurable rather than mandatory. This separates basic application functionality from external model availability, API quotas, and inference costs.

### Persistent Session-Isolated Retrieval

Document indexing uses a persistent SQLite-backed index with session ownership. This simplifies local execution while preserving document isolation.

### SQL Validation Before Execution

Generated SQL is treated as untrusted input and validated before execution. This reduces the risk of unsupported operations and unauthorized schema access.

Additional implementation decisions and migration boundaries are documented in the [Project Audit](docs/audit.md).

## Current Limitations

- The controlled benchmark uses synthetic, template-heavy development data.
- Generalization to unseen databases and document domains remains unmeasured.
- The full live benchmark has not yet completed.
- The SQL subset handles one approved table.
- The local parser expects one aggregate and supports constrained hybrid query patterns.
- Document search scans session-owned chunks, which may limit scalability for large collections.
- Session counters, feedback, and connections currently operate within one process.
- Independent semantic faithfulness and answer relevance metrics are pending.
- Backend concurrency and HTTP throughput have not been independently benchmarked.
- Docker execution and production deployment require further verification.
- External database integrations require additional testing in the intended deployment environment.

## Future Improvements

- Complete the full live benchmark and baseline comparisons.
- Evaluate Text-to-SQL performance on independent datasets such as Spider or BIRD.
- Evaluate document retrieval on unseen document QA datasets.
- Add independent faithfulness, answer relevance, and hallucination evaluations.
- Extend SQL generation to support more complex multi-table queries.
- Improve retrieval precision through ranking and retrieval optimization.
- Introduce durable multi-worker session management.
- Benchmark FastAPI throughput, concurrent users, and response latency.
- Measure token efficiency and inference cost.
- Validate containerized deployment and external database integrations.

## Documentation

- [System Architecture](docs/architecture.md)
- [Project Audit and Design Decisions](docs/audit.md)
- [Evaluation Protocol](docs/evaluation.md)
- [Live Integration Guide](docs/live-check.md)
- [Deployment and Secrets](docs/deployment.md)
- [Offline Benchmark Report](docs/checks/offline/summary.json)
- [Automated Test Log](docs/checks/pytest.txt)

## Development Note

AI-assisted development tools were used during implementation, refactoring, testing, and documentation.

Reproducible evaluation scripts, verification results, implementation decisions, and known limitations are documented in this repository.

## Author

**Siddhant Thete**

B.Tech in Computer Science and Engineering  
Indian Institute of Information Technology, Guwahati

Interests: Artificial Intelligence, Generative AI, Large Language Models, Backend Engineering, and Agentic Systems.

[GitHub](https://github.com/siddhant855) · [LinkedIn](https://www.linkedin.com/in/siddhant-thete/)

---

**HybridQuery — Connecting structured data, unstructured knowledge, and intelligent query orchestration.**
