# Audit of the HybridQuery source snapshot

Source archive from [a67a64d](https://github.com/siddhant855/HybridQuery/tree/a67a64de29d11e6bbf5d403a53e1657cf358b791). The review covered the 48 files in that archive. Git history, private environment files and external deployments were outside the snapshot. Findings below come from source inspection. The earlier application was not benchmarked.

| Evidence in the snapshot | Change | How to check |
| --- | --- | --- |
| The graph and SQL agent each defined an executor. The graph created an empty manager for each request. The alternate executor supplied an unsupported timeout parameter. | A lifespan-owned workspace retains the inspected pool. One execution path validates and runs SQL. | Query the demo twice, inspect the trace and run the database integration tests. |
| SQL execution always continued to document retrieval. The graph discarded some existing hop arrays. | Conditional edges skip unrelated work. A common wrapper accumulates ordered timings. | Compare SQL, retrieval and hybrid paths. |
| The validator left existing limits untouched and allowed arbitrary expressions under SELECT. The denylist default was empty. | Allowlisted AST, schema and columns, explicit limits, read-only transactions and a fetch cap. | Unit SQL rejection suite and read-only tests. |
| Query execution and provider exceptions could appear in answers. Input classification could fail open. | Public categories, deterministic checks and exception class logging. | Mocked model error and malformed output tests. |
| The configuration defaulted to SQLite while internal models relied on PostgreSQL vector operations. The project stored a password field described as encrypted without an encryption step there. | Separate SQLite index, operator-owned database URL, no project password persisted. | Check demo with no credentials. |
| The ingestion package advertised legacy XLS via openpyxl, omitted TXT and replaced a zero overlap with the default. | Reject binary XLS, add TXT, cap archives and correct splitting. | Parser fixtures and overlap tests. |
| The evaluation page slept and displayed fixed percentages. RAG evaluation wrote stub answers. SQL evaluation counted successful execution alone. | Remove simulated UI and score real graph results against typed scalar expectations and document evidence. | Run the evaluator and inspect the three failures. |
| Original pages duplicated initialization, bypassed a central API and included broad error or traceback handling. | Five views share an HTTP client and session state. | Open the local demo and use the browser network-independent API checks. |
| A long plan referenced local drive paths. Root scripts inserted the working directory into the import path. | Replaced the plan with these documents and installed module entry points. | Run locked installation and import checks. |

## Compatibility and scope

The update retains LangGraph, typed state, SQLAlchemy, SQLGlot, the sentence chunker, Python Office readers, Groq support and Streamlit. The services, ingestion interface, evaluation code and views changed substantially. Previous Python function signatures and old internal pgvector records are not automatically compatible. Keep the upstream checkout and its database intact. Use a new data directory and re-index approved source files. There is no destructive migration. The old project-specific guardrail editor, generated schema descriptions, Presidio entity recognition and vector database backend are absent from this edition. The rule-based PII filter is narrower. Legacy XLS requires conversion.

The archive scan found example credentials, dummy seed values and URL templates, with no confirmed active secret in the inspected snapshot. No credentials were changed. The new ignore and Docker rules exclude private notes, runtime state and secrets. Review new files and run a history-aware scanner in the original clone before release.

The old implementation plan's useful decisions about graph routing, source provenance and evaluation are retained in the architecture and evaluation notes. All changes in this edition were AI-assisted. Review the diff before claiming authorship or merging.
