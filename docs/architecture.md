# How one question moves through HybridQuery

For “Total units for Atlas and the shipping policy”, the demo returns 35 and a passage stating four business days. Each result has a separate source. The policy does not determine the numeric answer.

## Boundaries

FastAPI gives both Streamlit and scripts the same typed API, authentication and errors. Its lifespan initializes the stores and disposes resources on shutdown. LangGraph makes branches inspectable and keeps untrusted model responses separated from database access. It costs more to configure than a function call, so the 11 nodes share a small trace wrapper and an acyclic transition policy.

The bearer credential identifies a principal. A SHA-256 digest of that credential and the session label scopes the SQLite index, connection choice, request history and feedback. The first key has additional privileges. A session label alone grants no access. Users who share the same token are the same principal. Tokens should have high entropy. Rotating a key changes the owner digest, so plan document re-indexing first.

## Decision and execution

1. Normalize and check input. Mask common PII and token patterns. The router uses word boundaries and explicit terms. Short vague questions can request clarification. The hybrid grammar expects one “and” and puts the metric first when the second part is classified as SQL. Other text defaults to retrieval, where absent evidence yields an abstention.
2. SQL consumes the inspected intersection of configured and available columns. The demo builds one aggregate using controlled vocabulary. Optional Groq generation accepts a validated JSON field. It receives schema names and a filtered question. Invalid output stops that path.
3. SQLGlot parses one statement in the selected dialect. Only a narrow set of expressions is accepted. Unqualified columns must exist in the allowed table and pass the denylist. Wildcards are restricted to COUNT. Nested selects, joins, comments and unapproved functions are rejected. The executor checks again, sets transaction limits and fetches bounded rows. Dates and decimals become strings. NULL remains null inside row arrays. The response displays a single scalar directly.
4. Upload validates the extension and structure, extracts text, normalizes whitespace and redacts common patterns. A content digest deduplicates within an owner and model version. Original bytes are not retained by the application. Index rows store chunk text, metadata and sparse or dense vectors. Duplicate names can refer to different content. Deletion uses an owner and digest.
5. The default retriever compares binary token vectors by cosine, requires query term coverage and boosts a matching filename stem. The optional Ollama client uses dense cosine similarity instead. Top-K and minimum score are configurable. The graph selects one passage and copies its metadata. Optional model review returns only an index or null. A generated citation cannot be inserted. The excerpt can still be irrelevant, and a matching excerpt cannot establish the truth of its source.
6. Both branches must succeed for a hybrid answer. Synthesis formats rows plus the passage. Output filtering runs before the usage node. The API response model excludes internal state. SQL is hidden after errors and for non-admin keys. A request ID ties results to timing and feedback records.

## Failures and costs

There are no graph cycles. The invocation step limit is 15. Each model operation allows at most two attempts for connection failures or HTTP 429, 502, 503 or 504. HTTP, database and API deadlines serve different purposes. A timed-out HTTP request can leave synchronous work finishing in a worker. Upload processing is bounded but runs in process. Production workloads need isolated parsing workers, CPU quotas, cancellation and retention controls.

Reported inference cost equals (prompt tokens × input price + completion tokens × output price) divided by a million. Both prices and token counts must be present. Usage can be incomplete after provider errors. It excludes embeddings, storage and infrastructure. Optional Langfuse events include operational metadata only. Traces hold node names, durations and failures. Avoid enabling third-party automatic tracing that captures graph state.

## Scaling decisions

SQL pools are shared per configured source. The one configured source is admin-only. Schema metadata remains cached until restart. The index scans all owner chunks and stores JSON vectors, a reasonable local trade-off for a small demo. At higher volume, isolate tenants at the database layer, introduce a versioned vector index, background ingestion, per-principal quotas and shared rate limits. Measure retrieval recall on held-out data before changing ranking. Move sessions, feedback and metrics out of process before adding workers. Protect documents and backups at rest and restrict telemetry retention.
