# HybridQuery

HybridQuery is a multi-agent AI application that enables natural language querying across both structured and unstructured data. Users can connect their own PostgreSQL or MySQL database, upload documents, and ask questions in plain English. The system intelligently routes queries to SQL, Retrieval-Augmented Generation (RAG), or a hybrid pipeline using LangGraph.

The project is designed to demonstrate enterprise AI architecture, combining Text-to-SQL, document retrieval, agent orchestration, safety guardrails, and explainable AI into a single application.

---

## Features

- Natural language querying across SQL databases and documents
- Support for PostgreSQL and MySQL
- Multi-agent orchestration using LangGraph
- Schema-aware Text-to-SQL generation
- Retrieval-Augmented Generation (RAG)
- Hybrid SQL + RAG query execution
- Dynamic database schema introspection
- Document ingestion for PDF, DOCX, and Excel files
- Vector search with pgvector
- SQL validation and safety checks
- Prompt injection detection
- PII detection and redaction
- Query provenance with executed SQL and document citations
- Query analytics and execution logging
- Streamlit-based user interface

---

## Architecture

```
                    User Query
                         │
                         ▼
               Input Guardrail Agent
                         │
                         ▼
                  Router Agent
            ┌──────────┴──────────┐
            │                     │
            ▼                     ▼
     SQL Pipeline            RAG Pipeline
            │                     │
            ▼                     ▼
     Query Execution      Document Retrieval
            └──────────┬──────────┘
                       ▼
               Synthesis Agent
                       │
                       ▼
             Output Guardrail
                       │
                       ▼
                  Final Response
```

---

## Technology Stack

### Backend

- Python
- LangGraph
- LangChain
- SQLAlchemy
- sqlglot

### AI

- Groq LLMs
- Llama 3.3 70B
- Llama Guard
- Sentence Transformers

### Retrieval

- pgvector
- BM25
- RAG

### Database

- PostgreSQL
- MySQL
- Supabase / Neon

### Frontend

- Streamlit

### Evaluation

- RAGAS
- Langfuse

---

## Project Structure

```
HybridQuery
│
├── pages/
├── src/
│   ├── agents/
│   ├── db/
│   ├── ingestion/
│   ├── guardrails/
│   ├── evaluation/
│   └── api/
│
├── streamlit_app.py
├── config.yaml
├── pyproject.toml
├── .env.example
└── implementation_plan.md
```

---

## Installation

Clone the repository.

```bash
git clone https://github.com/<username>/HybridQuery.git
cd HybridQuery
```

Create a virtual environment.

```bash
python -m venv .venv
```

Activate it.

Windows

```bash
.venv\Scripts\activate
```

Linux/macOS

```bash
source .venv/bin/activate
```

Install dependencies.

```bash
pip install -e .
```

---

## Environment Variables

Create a `.env` file.

```env
GROQ_API_KEY=
SUPABASE_URL=
SUPABASE_KEY=
```

---

## Running the Application

```bash
streamlit run streamlit_app.py
```

---

## Workflow

1. Connect a PostgreSQL or MySQL database.
2. Upload PDF, DOCX, or Excel documents.
3. Ask questions in natural language.
4. The router determines whether the query requires SQL, RAG, or both.
5. The system validates generated SQL before execution.
6. Retrieved document context and SQL results are synthesized into a grounded response.
7. SQL provenance and document citations are returned with the answer.

---

## Safety Features

- Prompt injection detection
- SQL validation
- Read-only query execution
- Automatic LIMIT enforcement
- Sensitive column protection
- PII detection and redaction
- Output safety validation
- Groundedness verification

---

## Future Improvements

- Multi-user authentication
- Docker deployment
- Role-based access control
- Support for additional databases
- Streaming responses
- Conversation memory
- Query caching
- Advanced analytics dashboard

---

## License

This project is licensed under the MIT License.

---

## Author

Siddhant Thete
