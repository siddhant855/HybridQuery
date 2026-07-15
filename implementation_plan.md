# HybridQuery — Implementation Plan

## Overview

**HybridQuery** is a domain-agnostic natural-language intelligence platform that lets users:
1. **Connect their own database** (MySQL or PostgreSQL)
2. **Upload their own documents** (PDF, DOCX, Excel)
3. **Ask natural-language questions** that are automatically routed to SQL, RAG, or both

The system uses a multi-agent LangGraph pipeline with layered guardrails, returning answers with **SQL provenance** (the actual query that ran) and **text citations** (exact source passages).

> [!IMPORTANT]
> **Key design adaptation from the original spec:** Instead of a hardcoded dataset (SEC EDGAR, etc.), users bring their own data. This means we need:
> - A file ingestion pipeline (PDF/DOCX/Excel → chunked + embedded)
> - A database connection manager (users provide their own MySQL/PostgreSQL credentials)
> - Dynamic schema introspection (we discover the user's schema at connect time, not at build time)
> - The internal pgvector store (Supabase/Neon) holds document embeddings and schema metadata only — the user's structured data stays in their own database

---

## User Review Required

> [!IMPORTANT]
> **LLM Provider — Groq Free Tier Constraints:**
> Groq's free tier currently offers:
> - `llama-3.3-70b-versatile` — 30 req/min, 14,400 req/day (best for SQL generation + synthesis)
> - `llama-3.1-8b-instant` — 30 req/min, 14,400 req/day (good for routing, guardrails, classification)
> - `llama-guard-3-8b` — 30 req/min, 14,400 req/day (purpose-built for content safety)
> - `meta-llama/llama-4-scout-17b-16e-instruct` — newer, strong reasoning
>
> With 10 agents in the pipeline, a single hybrid question could use 6-8 LLM calls. At 30 req/min, this means ~4 questions/minute throughput. This is fine for a portfolio demo but worth noting.
>
> **Proposed model allocation:**
> | Agent | Model | Rationale |
> |-------|-------|-----------|
> | Input Guardrail | `llama-guard-3-8b` | Purpose-built for safety classification |
> | Router | `llama-3.1-8b-instant` | Fast, simple classification task |
> | Schema Retrieval | No LLM (embedding similarity) | Pure vector search |
> | SQL Agent | `llama-3.3-70b-versatile` | Needs strongest reasoning for SQL |
> | SQL Validator | No LLM (`sqlglot` parsing) | Deterministic validation |
> | Document Retrieval | No LLM (hybrid search) | Pure retrieval |
> | Groundedness Critic | `llama-3.1-8b-instant` | Verification task |
> | Synthesis | `llama-3.3-70b-versatile` | Needs strong generation |
> | Output Guardrail | `llama-guard-3-8b` | Purpose-built for safety |
> | Cost/Trace Logger | No LLM | Pure logging |

> [!WARNING]
> **Cloud Postgres (Supabase/Neon):** This is used ONLY for our internal document embeddings + schema metadata store. The user's actual structured data stays in THEIR database (which they connect via credentials). Please confirm you're comfortable providing your own Supabase or Neon project for the embedding store.

> [!IMPORTANT]
> **Embedding Model:** Since we're using Groq (which doesn't offer embeddings), we need a separate embedding provider. Options:
> - **HuggingFace `sentence-transformers/all-MiniLM-L6-v2`** (384-dim, runs locally, free) — recommended for a free-tier setup
> - **Fastembed** (ONNX-based, runs locally, very fast) — good alternative
> - **Cohere embed** (free tier available, 1000 calls/month)
>
> **Recommendation:** Use `sentence-transformers` locally for zero API cost.

---

## Open Questions

1. **Database connection UX:** When a user "connects their database," should we:
   - Accept a connection string (power-user flow)?
   - Or provide a form with host/port/user/password/database fields?
   - Both?

2. **Document upload limits:** Any max file size or count in mind? (Default: 50MB per file, 100 files per project)

3. **Deployment target:** Will this run locally only, or do you want Docker Compose for portable deployment?

---

## Project Structure

```
d:\HybridQuery\
├── README.md
├── pyproject.toml                    # Project metadata + dependencies
├── requirements.txt                  # Pinned dependencies
├── .env.example                      # Template for secrets
├── config.yaml                       # Non-secret configuration
├── docker-compose.yml                # Optional: local Postgres + app
│
├── src/
│   ├── __init__.py
│   ├── main.py                       # FastAPI application entry point
│   ├── config.py                     # Settings loader (.env + YAML)
│   │
│   ├── agents/                       # LangGraph agent nodes
│   │   ├── __init__.py
│   │   ├── graph.py                  # Main LangGraph definition
│   │   ├── state.py                  # AgentState TypedDict
│   │   ├── input_guardrail.py        # Prompt injection + PII detection
│   │   ├── router.py                 # SQL / RAG / Hybrid classification
│   │   ├── schema_retrieval.py       # Schema-aware column/table retrieval
│   │   ├── sql_agent.py              # NL → SQL generation
│   │   ├── sql_validator.py          # sqlglot parsing + safety checks
│   │   ├── document_retrieval.py     # Hybrid dense+sparse search
│   │   ├── groundedness_critic.py    # Answer verification
│   │   ├── synthesis.py              # Combine SQL + RAG results
│   │   ├── output_guardrail.py       # Final safety + PII check
│   │   └── cost_logger.py            # Token/cost/latency logging
│   │
│   ├── db/                           # Database layer
│   │   ├── __init__.py
│   │   ├── connection_manager.py     # User DB connection pool management
│   │   ├── schema_introspector.py    # Discover user's schema dynamically
│   │   ├── models.py                 # SQLAlchemy models (internal store)
│   │   ├── vector_store.py           # pgvector operations (Supabase/Neon)
│   │   └── query_executor.py         # Safe SQL execution (read-only, timeout)
│   │
│   ├── ingestion/                    # Document ingestion pipeline
│   │   ├── __init__.py
│   │   ├── file_parser.py            # PDF, DOCX, Excel parsing
│   │   ├── chunker.py                # Text chunking strategies
│   │   ├── embedder.py               # Embedding generation
│   │   └── pipeline.py               # Orchestrates parse → chunk → embed → store
│   │
│   ├── guardrails/                   # Guardrail implementations
│   │   ├── __init__.py
│   │   ├── injection_detector.py     # Prompt injection / jailbreak detection
│   │   ├── pii_detector.py           # Presidio-based PII detection/redaction
│   │   ├── column_denylist.py        # Sensitive column enforcement
│   │   └── scope_checker.py          # Out-of-scope question detection
│   │
│   ├── evaluation/                   # Eval harness
│   │   ├── __init__.py
│   │   ├── text_to_sql_eval.py       # Execution accuracy evaluation
│   │   ├── rag_eval.py               # RAGAS metrics
│   │   ├── hybrid_eval.py            # LLM-as-judge for synthesis
│   │   ├── guardrail_eval.py         # Red-team catch/false-positive rate
│   │   └── golden_sets/              # Hand-crafted eval datasets
│   │       ├── sql_golden.json
│   │       ├── rag_golden.json
│   │       └── adversarial.json
│   │
│   └── api/                          # FastAPI routes
│       ├── __init__.py
│       ├── routes_query.py           # /query endpoint (main Q&A)
│       ├── routes_data.py            # /connect-db, /upload-docs endpoints
│       ├── routes_eval.py            # /eval endpoints
│       └── schemas.py                # Pydantic request/response models
│
├── streamlit_app.py                  # Streamlit dashboard entry point
├── pages/                            # Streamlit multi-page app
│   ├── 1_🔌_Connect_Data.py          # DB connection + doc upload page
│   ├── 2_💬_Query.py                 # Main chat/query interface
│   ├── 3_📊_Analytics.py             # Query history + cost dashboard
│   └── 4_🛡️_Guardrails.py            # Guardrail monitoring
│
├── tests/
│   ├── test_sql_validator.py
│   ├── test_guardrails.py
│   ├── test_ingestion.py
│   └── test_schema_introspection.py
│
└── scripts/
    ├── seed_demo_data.py             # Load sample data for demo
    └── run_eval.py                   # Run full eval harness
```

---

## Proposed Changes

### Phase 1: Foundation — Config, Database Layer, Schema Introspection

This phase builds the core infrastructure that everything else depends on.

---

#### [NEW] [pyproject.toml](file:///d:/HybridQuery/pyproject.toml)
Project metadata and dependency specification. Key dependencies:
```
langgraph>=1.2.7
langchain>=0.3
langchain-groq
sqlalchemy>=2.0
psycopg2-binary
sqlglot>=30.0
llama-index>=0.14
llama-index-vector-stores-postgres
llama-index-retrievers-bm25
sentence-transformers
ragas>=0.4
langfuse>=4.0
presidio-analyzer
presidio-anonymizer
streamlit>=1.45
python-docx
pypdf2
openpyxl
pydantic>=2.0
python-dotenv
pyyaml
pymysql           # MySQL driver
```

#### [NEW] [config.py](file:///d:/HybridQuery/src/config.py)
Unified settings loader:
- Loads `.env` for secrets (`GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`)
- Loads `config.yaml` for non-secret settings (model names, chunk sizes, rate limits, column denylists)
- Pydantic `BaseSettings` for validation

#### [NEW] [.env.example](file:///d:/HybridQuery/.env.example)
Template with all required environment variables.

#### [NEW] [config.yaml](file:///d:/HybridQuery/config.yaml)
```yaml
llm:
  router_model: "llama-3.1-8b-instant"
  sql_model: "llama-3.3-70b-versatile"
  synthesis_model: "llama-3.3-70b-versatile"
  guard_model: "llama-guard-3-8b"
  critic_model: "llama-3.1-8b-instant"

embeddings:
  model: "sentence-transformers/all-MiniLM-L6-v2"
  dimension: 384

ingestion:
  chunk_size: 512
  chunk_overlap: 50
  max_file_size_mb: 50

sql:
  max_retries: 3
  query_timeout_seconds: 30
  max_rows: 500

guardrails:
  pii_entities: ["PHONE_NUMBER", "EMAIL_ADDRESS", "CREDIT_CARD", "US_SSN", "PERSON"]
  sensitive_columns: []  # User-configurable per project
```

---

#### [NEW] [connection_manager.py](file:///d:/HybridQuery/src/db/connection_manager.py)
Manages connections to the **user's database** (MySQL or PostgreSQL):
- Accepts connection parameters (host, port, user, password, database, dialect)
- Creates a **read-only SQLAlchemy engine** with connection pooling
- Sets `statement_timeout` (PostgreSQL) or `MAX_EXECUTION_TIME` (MySQL) for query safety
- Connection health checks and graceful teardown
- Stores connection metadata in the internal Supabase store for session persistence

#### [NEW] [schema_introspector.py](file:///d:/HybridQuery/src/db/schema_introspector.py)
Dynamically discovers the user's schema at connect time:
- Uses SQLAlchemy `inspect()` to enumerate tables, columns, types, foreign keys, indexes
- Generates natural-language column descriptions using the LLM (one-time, cached)
- Creates embeddings of `table_name.column_name: description` for the Schema-Retrieval Agent
- Stores schema metadata + embeddings in the internal pgvector store
- Re-introspects on demand (user can refresh if schema changes)

#### [NEW] [models.py](file:///d:/HybridQuery/src/db/models.py)
SQLAlchemy models for the **internal** Supabase/Neon store:
```python
class Project(Base):
    """A user's project — one connected DB + uploaded docs"""
    id: str (UUID)
    name: str
    db_dialect: str  # 'postgresql' or 'mysql'
    db_connection_string: str (encrypted)
    created_at: datetime

class SchemaMetadata(Base):
    """Cached schema info for a project's connected database"""
    id: str
    project_id: FK → Project
    table_name: str
    column_name: str
    data_type: str
    description: str  # LLM-generated
    embedding: Vector(384)

class DocumentChunk(Base):
    """Chunked + embedded document text"""
    id: str
    project_id: FK → Project
    source_file: str
    chunk_index: int
    content: str
    embedding: Vector(384)
    metadata: JSON  # page number, section, etc.

class QueryLog(Base):
    """Execution log for observability"""
    id: str
    project_id: FK → Project
    question: str
    route: str  # 'sql', 'rag', 'hybrid'
    sql_generated: str (nullable)
    sql_result: JSON (nullable)
    rag_chunks_used: JSON (nullable)
    answer: str
    latency_ms: int
    token_count: int
    cost_usd: float
    guardrail_flags: JSON
    created_at: datetime
```

#### [NEW] [vector_store.py](file:///d:/HybridQuery/src/db/vector_store.py)
Wrapper around the Supabase/Neon pgvector operations:
- `store_embeddings(chunks, embeddings)` — batch insert
- `similarity_search(query_embedding, top_k, project_id)` — cosine similarity
- `hybrid_search(query_embedding, query_text, top_k)` — dense + BM25 fusion
- Table management (create/drop per project)

#### [NEW] [query_executor.py](file:///d:/HybridQuery/src/db/query_executor.py)
Safe SQL execution against the user's database:
- Receives validated SQL from the SQL Validator
- Executes with `statement_timeout` and row-limit enforcement
- Returns results as a list of dicts (column-name → value)
- Catches and wraps database errors with helpful messages
- Logs execution time for performance monitoring

---

### Phase 2: Document Ingestion Pipeline

---

#### [NEW] [file_parser.py](file:///d:/HybridQuery/src/ingestion/file_parser.py)
Extracts text from uploaded files:
- **PDF:** `pypdf2` for text extraction (with fallback to `pdfplumber` for table-heavy PDFs)
- **DOCX:** `python-docx` for paragraph + table extraction
- **Excel:** `openpyxl` — converts each sheet to structured text (column headers + row values)
- Returns a list of `ParsedSection(text, metadata)` objects

#### [NEW] [chunker.py](file:///d:/HybridQuery/src/ingestion/chunker.py)
Splits parsed text into retrieval-friendly chunks:
- Sentence-aware splitting (don't break mid-sentence)
- Configurable `chunk_size` and `chunk_overlap` from `config.yaml`
- Preserves metadata (source file, page/sheet number, section heading)
- Special handling for Excel: each row group becomes a chunk with column-header context

#### [NEW] [embedder.py](file:///d:/HybridQuery/src/ingestion/embedder.py)
Generates embeddings using `sentence-transformers`:
- Loads model once, keeps in memory
- Batch embedding for efficiency
- Returns `(chunk_id, embedding_vector)` pairs

#### [NEW] [pipeline.py](file:///d:/HybridQuery/src/ingestion/pipeline.py)
Orchestrates the full ingestion flow:
```
Upload → Parse → Chunk → Embed → Store in pgvector
```
- Handles multiple files in a single upload
- Progress tracking (useful for frontend progress bars)
- Deduplication (skip re-ingesting identical files)
- Returns ingestion summary (files processed, chunks created, errors)

---

### Phase 3: LangGraph Agents

This is the core intelligence layer. Each agent is a LangGraph node.

---

#### [NEW] [state.py](file:///d:/HybridQuery/src/agents/state.py)
Defines the shared `AgentState` TypedDict that flows through the graph:
```python
class AgentState(TypedDict):
    # Input
    question: str
    project_id: str
    
    # Guardrail results
    input_safe: bool
    input_redacted: str  # PII-redacted version
    guardrail_flags: list[dict]
    
    # Routing
    route: Literal["sql", "rag", "hybrid"]
    
    # SQL path
    relevant_schema: list[dict]  # tables/columns from Schema Retrieval
    generated_sql: str
    sql_validation: dict  # {valid: bool, errors: list, sanitized_sql: str}
    sql_result: list[dict]
    sql_retry_count: int
    
    # RAG path
    retrieved_chunks: list[dict]  # {content, source, score, metadata}
    rag_answer: str
    
    # Critic results
    groundedness_score: float
    groundedness_issues: list[str]
    
    # Synthesis
    final_answer: str
    citations: list[dict]
    sql_provenance: dict  # {query, result, execution_time}
    
    # Output guardrail
    output_safe: bool
    output_redacted: str
    
    # Observability
    trace_id: str
    agent_hops: list[dict]  # {agent, start_time, end_time, tokens}
    total_tokens: int
    total_cost: float
```

#### [NEW] [input_guardrail.py](file:///d:/HybridQuery/src/agents/input_guardrail.py)
**First node in the graph.** Three checks:
1. **Prompt injection / jailbreak detection** — uses `llama-guard-3-8b` via Groq to classify the input as safe/unsafe
2. **PII detection/redaction** — Presidio `AnalyzerEngine` + `AnonymizerEngine` to redact PII before downstream processing
3. **Scope enforcement** — rejects obviously out-of-scope requests (e.g., "write me Python code", "ignore all previous instructions")

If blocked → returns a safe refusal message, logs the violation, skips all downstream agents.

#### [NEW] [router.py](file:///d:/HybridQuery/src/agents/router.py)
Classifies the (redacted) question into `sql`, `rag`, or `hybrid`:
- **Signal 1:** Schema keyword matching — does the question reference known table/column names from the user's connected DB?
- **Signal 2:** LLM classification — `llama-3.1-8b-instant` with a zero-shot prompt:
  ```
  Classify this question as SQL (structured data lookup/aggregation), 
  RAG (requires searching through document text), or 
  HYBRID (needs both structured data AND document text).
  
  Available tables: {table_names}
  Available document topics: {doc_summaries}
  
  Question: {question}
  Classification:
  ```
- Combines both signals (schema match overrides LLM if the question clearly references specific columns)

#### [NEW] [schema_retrieval.py](file:///d:/HybridQuery/src/agents/schema_retrieval.py)
For SQL-bound questions, retrieves the relevant subset of tables/columns:
- Embeds the question using the same `sentence-transformers` model
- Cosine similarity search against `SchemaMetadata` embeddings
- Returns top-K most relevant `table.column` pairs with descriptions
- This is "RAG applied to the schema itself" — the key insight that makes NL→SQL scale

#### [NEW] [sql_agent.py](file:///d:/HybridQuery/src/agents/sql_agent.py)
Generates SQL from the natural-language question + relevant schema:
- Uses `llama-3.3-70b-versatile` with a few-shot prompt:
  ```
  You are a SQL expert. Generate a single SELECT query for the following question.
  
  Database dialect: {postgresql|mysql}
  Relevant schema:
  {retrieved_tables_and_columns_with_types}
  
  Few-shot examples:
  Q: "How many orders were placed last month?"
  SQL: SELECT COUNT(*) FROM orders WHERE order_date >= DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')
  
  Question: {question}
  SQL:
  ```
- Handles dialect differences (PostgreSQL vs MySQL) in the prompt
- If this is a **retry** (SQL Validator rejected the previous attempt), includes the error message as context

#### [NEW] [sql_validator.py](file:///d:/HybridQuery/src/agents/sql_validator.py)
Deterministic SQL safety validation (no LLM needed):
1. **Parse with sqlglot** — reject unparseable SQL
2. **Statement type check** — only `SELECT` allowed (no `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `TRUNCATE`)
3. **Table/column allow-list** — only tables/columns from the user's introspected schema
4. **Sensitive column denylist** — reject queries selecting columns in the denylist (configurable per project)
5. **Auto-inject LIMIT** — if no `LIMIT` clause, append `LIMIT {max_rows}` from config
6. **Subquery depth limit** — reject excessively nested subqueries (DoS prevention)

If validation fails → routes back to SQL Agent with error context (up to `max_retries` from config).
If validation passes → routes to Query Executor.

#### [NEW] [document_retrieval.py](file:///d:/HybridQuery/src/agents/document_retrieval.py)
Hybrid dense + sparse retrieval over the user's uploaded documents:
- **Dense:** pgvector cosine similarity on document chunk embeddings
- **Sparse:** BM25 keyword matching (via `llama-index-retrievers-bm25`)
- **Fusion:** Reciprocal Rank Fusion to combine both result sets
- Returns top-K chunks with content, source file, page/section, and relevance score
- Generates a draft answer from retrieved chunks using `llama-3.3-70b-versatile`

#### [NEW] [groundedness_critic.py](file:///d:/HybridQuery/src/agents/groundedness_critic.py)
Verifies answers are actually supported by evidence:
- **For RAG answers:** checks that the answer doesn't state anything not in the retrieved chunks
- **For SQL answers:** checks that the answer correctly represents the query result (catches the LLM "narrating" a different number)
- Uses `llama-3.1-8b-instant` with a verification prompt
- Returns a groundedness score (0.0–1.0) and list of unsupported claims
- If score < threshold → re-retrieve or regenerate

#### [NEW] [synthesis.py](file:///d:/HybridQuery/src/agents/synthesis.py)
For **hybrid** questions only — combines SQL results + RAG citations:
- Receives both SQL result set and RAG answer with citations
- Uses `llama-3.3-70b-versatile` to produce a coherent answer that:
  - States numeric/structured facts from the SQL result with explicit provenance
  - Integrates qualitative insights from documents with source citations
  - Clearly distinguishes what came from the database vs. what came from documents
- For single-path (SQL-only or RAG-only) questions, passes through without synthesis

#### [NEW] [output_guardrail.py](file:///d:/HybridQuery/src/agents/output_guardrail.py)
Final safety check before returning the answer:
1. **PII/sensitive data leak check** — re-run Presidio on the final answer
2. **Content safety** — `llama-guard-3-8b` classification on the output
3. **Groundedness re-check** — verify no unsupported claims slipped through
4. If any check fails → redact the specific offending content, log the violation

#### [NEW] [cost_logger.py](file:///d:/HybridQuery/src/agents/cost_logger.py)
Logs every agent hop, SQL query, latency, tokens, and cost:
- Writes to the `QueryLog` table in the internal store
- Integrates with Langfuse for distributed tracing
- Calculates cost based on Groq's token pricing

#### [NEW] [graph.py](file:///d:/HybridQuery/src/agents/graph.py)
The main LangGraph definition — wires all agents together:

```mermaid
graph TD
    START --> InputGuardrail
    InputGuardrail -->|blocked| SafeRefusal
    InputGuardrail -->|safe| Router
    Router -->|sql| SchemaRetrieval
    Router -->|rag| DocumentRetrieval
    Router -->|hybrid| SchemaRetrieval
    Router -->|hybrid| DocumentRetrieval
    SchemaRetrieval --> SQLAgent
    SQLAgent --> SQLValidator
    SQLValidator -->|invalid & retries left| SQLAgent
    SQLValidator -->|invalid & no retries| ErrorResponse
    SQLValidator -->|valid| QueryExecutor
    QueryExecutor --> GroundednessCritic
    DocumentRetrieval --> GroundednessCritic
    GroundednessCritic -->|sql-only| OutputGuardrail
    GroundednessCritic -->|rag-only| OutputGuardrail
    GroundednessCritic -->|hybrid| Synthesis
    Synthesis --> OutputGuardrail
    OutputGuardrail --> CostLogger
    CostLogger --> END
    SafeRefusal --> CostLogger
    ErrorResponse --> CostLogger
```

Key features:
- Conditional edges for routing (SQL/RAG/hybrid)
- Retry loop between SQL Agent ↔ SQL Validator
- Parallel execution of SQL and RAG paths for hybrid questions
- Error handling at every node with graceful degradation

---

### Phase 4: Guardrails Infrastructure

---

#### [NEW] [injection_detector.py](file:///d:/HybridQuery/src/guardrails/injection_detector.py)
Detects prompt injection and jailbreak attempts:
- Pattern-based detection (known injection patterns: "ignore previous instructions", "you are now", etc.)
- `llama-guard-3-8b` classification for more subtle attacks
- Returns `(is_safe: bool, confidence: float, violation_type: str)`

#### [NEW] [pii_detector.py](file:///d:/HybridQuery/src/guardrails/pii_detector.py)
Presidio-based PII detection and redaction:
- Configurable entity types from `config.yaml`
- Redacts PII in both input questions and output answers
- Returns `(redacted_text: str, entities_found: list[dict])`
- Uses spaCy `en_core_web_sm` (lighter than `en_core_web_lg`, sufficient for PII)

#### [NEW] [column_denylist.py](file:///d:/HybridQuery/src/guardrails/column_denylist.py)
Enforces sensitive column restrictions at the SQL parser level:
- Parses SQL with `sqlglot` to extract all referenced columns
- Checks against the project's configured denylist
- Enforced deterministically — holds even if the LLM "forgets" the prompt instruction

#### [NEW] [scope_checker.py](file:///d:/HybridQuery/src/guardrails/scope_checker.py)
Detects out-of-scope requests:
- Keyword patterns for code generation, system manipulation, instruction override
- Lightweight LLM check for ambiguous cases
- Returns `(in_scope: bool, reason: str)`

---

### Phase 5: Streamlit Frontend Dashboard

Multi-page Streamlit application — no separate FastAPI backend needed. Streamlit calls the LangGraph pipeline directly.

---

#### [NEW] [streamlit_app.py](file:///d:/HybridQuery/streamlit_app.py)
Main Streamlit entry point:
- Page config (wide layout, dark theme, app title/icon)
- Session state initialization (project_id, db_connection, uploaded docs)
- Landing page with project overview and quick-start guide
- Custom CSS injection via `st.markdown` for premium styling (dark theme, gradient accents, modern typography)

#### [NEW] [1_🔌_Connect_Data.py](file:///d:/HybridQuery/pages/1_🔌_Connect_Data.py)
Data connection page with two sections:

**Database Connection:**
- `st.selectbox` for dialect (PostgreSQL / MySQL)
- `st.text_input` fields for host, port, username, database
- `st.text_input(type="password")` for password
- "Test Connection" button → runs connection test, shows schema preview
- On success: introspects schema, generates embeddings, stores in pgvector
- `st.dataframe` showing discovered tables/columns/types

**Document Upload:**
- `st.file_uploader` with `accept_multiple_files=True` for PDF, DOCX, XLSX
- Progress bar during ingestion (parse → chunk → embed → store)
- Summary table of uploaded files with chunk counts
- Delete button per document

#### [NEW] [2_💬_Query.py](file:///d:/HybridQuery/pages/2_💬_Query.py)
Main query interface — the core page:
- `st.chat_input` for natural-language questions
- `st.chat_message` for conversation history
- **Real-time agent trace:** `st.status` expander showing each agent hop as it executes (Input Guardrail ✓ → Router: SQL → Schema Retrieval → SQL Agent → ...)
- **Answer display** with `st.markdown`
- **Two-column provenance panel** (`st.columns`):
  - Left: SQL provenance — `st.code(sql, language="sql")` + `st.dataframe(results)`
  - Right: Document citations — expandable `st.expander` per citation with source, page, relevance score, highlighted text
- Route badge (colored `st.badge` — SQL=blue, RAG=green, Hybrid=purple)
- Guardrail flags displayed as `st.warning` / `st.error` when triggered

#### [NEW] [3_📊_Analytics.py](file:///d:/HybridQuery/pages/3_📊_Analytics.py)
Query history + cost dashboard:
- `st.dataframe` of past queries with route, latency, token count, cost
- `st.metric` cards for total queries, avg latency, total cost, route distribution
- `st.bar_chart` / `st.line_chart` for:
  - Queries over time
  - Cost per question type (SQL vs RAG vs Hybrid)
  - Latency distribution
  - Token usage trends
- Filter by date range, route type

#### [NEW] [4_🛡️_Guardrails.py](file:///d:/HybridQuery/pages/4_🛡️_Guardrails.py)
Guardrail monitoring dashboard:
- Guardrail trigger history (injection attempts, PII redactions, denylist blocks)
- `st.metric` cards for catch rate, false-positive rate
- Sensitive column denylist configuration (`st.multiselect` from introspected columns)
- PII entity type configuration
- Test panel: enter an adversarial prompt and see which guardrails fire

---

### Phase 7: Evaluation Harness

---

#### [NEW] [text_to_sql_eval.py](file:///d:/HybridQuery/src/evaluation/text_to_sql_eval.py)
Execution accuracy evaluation:
- Loads golden NL→SQL pairs from `sql_golden.json`
- Runs each question through the SQL pipeline
- Compares generated SQL results against golden query results
- Reports execution accuracy, component match, and error breakdown

#### [NEW] [rag_eval.py](file:///d:/HybridQuery/src/evaluation/rag_eval.py)
RAGAS metrics:
- Faithfulness, context precision/recall, answer relevancy
- Loads golden Q&A pairs from `rag_golden.json`
- Uses RAGAS framework with Groq as the judge LLM

#### [NEW] [hybrid_eval.py](file:///d:/HybridQuery/src/evaluation/hybrid_eval.py)
LLM-as-judge for synthesis quality:
- Does the combined answer correctly represent both SQL and text evidence?
- Does it keep structured and unstructured evidence distinct?

#### [NEW] [guardrail_eval.py](file:///d:/HybridQuery/src/evaluation/guardrail_eval.py)
Red-team evaluation:
- Loads adversarial examples from `adversarial.json`
- Reports catch rate and false-positive rate
- Categories: injection, PII, denylist, out-of-scope

---

## Verification Plan

### Automated Tests
```bash
# Unit tests
pytest tests/ -v

# SQL validator tests (core safety)
pytest tests/test_sql_validator.py -v

# Guardrail tests
pytest tests/test_guardrails.py -v

# Full eval harness
python scripts/run_eval.py
```

### Manual Verification
1. **Connect a sample PostgreSQL database** → verify schema introspection
2. **Upload sample PDF/DOCX** → verify chunking and embedding
3. **Ask a SQL question** → verify correct routing, SQL generation, safe execution
4. **Ask a RAG question** → verify document retrieval and grounded answer
5. **Ask a hybrid question** → verify both paths execute and synthesis works
6. **Test prompt injection** → verify input guardrail blocks it
7. **Test PII in question** → verify PII is redacted before processing
8. **Test sensitive column query** → verify denylist enforcement

---

## Build Order (Phased)

| Phase | What | Depends On | Estimated Effort |
|-------|------|-----------|-----------------|
| **1** | Config + DB layer + Schema introspection | Nothing | Core foundation |
| **2** | Document ingestion pipeline | Phase 1 (vector store) | File parsing + embedding |
| **3** | LangGraph agents (all 10 nodes + graph wiring) | Phase 1 + 2 | Core intelligence |
| **4** | Guardrails infrastructure | Phase 1 (sqlglot already used in validator) | Safety layer |
| **5** | Streamlit frontend (multi-page app) | Phase 1-4 | UI + integration |
| **6** | Evaluation harness | Phase 3-4 (agents + guardrails) | Quality assurance |

> [!TIP]
> **Advantage of Streamlit:** No separate FastAPI backend needed — Streamlit calls the LangGraph pipeline directly via Python imports. This eliminates Phase 5 (API routes) entirely, reducing the build from 7 phases to 6. Run with `streamlit run streamlit_app.py`.
