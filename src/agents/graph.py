import json
import logging
import re
import time
import uuid

from langgraph.graph import END, START, StateGraph

from src.agents.cost_logger import cost
from src.agents.groundedness_critic import select_evidence
from src.agents.router import route
from src.agents.sql_agent import demo_sql, generate
from src.agents.sql_validator import validate
from src.agents.state import AgentState
from src.db.query_executor import execute
from src.guardrails.injection_detector import unsafe
from src.guardrails.pii_detector import redact
from src.services.model import ModelError, diagnostic


def format_rows(rows: list[list]) -> str:
    if not rows:
        return "No matching rows"
    if len(rows) == 1 and len(rows[0]) == 1:
        return "NULL" if rows[0][0] is None else str(rows[0][0])
    return json.dumps(rows, ensure_ascii=False)


def build_graph(store, db, forced=None, k=None):
    cfg = store.cfg
    graph = StateGraph(AgentState)

    def guard(s):
        if unsafe(s["question"]):
            return dict(
                route="blocked", error="policy", answer="Request blocked by the safety policy."
            )
        return dict(question=redact(s["question"]))

    def router(s):
        selected = forced or route(s["question"])
        if selected == "hybrid" and s["question"].lower().count(" and ") != 1:
            selected = "clarify"
        if selected == "clarify":
            return dict(
                route=selected,
                error="ambiguous",
                answer="Please specify a metric or document topic.",
            )
        return dict(route=selected)

    def schema(s):
        if db is None:
            return dict(error="missing_database")
        return dict(schema_info=db.schema)

    def parts(s):
        q = s["question"]
        if s["route"] != "hybrid":
            return q, q
        a, b = re.split(" and ", q, maxsplit=1, flags=re.I)
        if route(b) == "sql" and route(a) != "sql":
            return b, a
        return a, b

    def sql(s):
        request, _ = parts(s)
        if cfg.groq_api_key.get_secret_value():
            stmt, usage = generate(cfg, request, s["schema_info"], db.dialect)
            return dict(
                generated_sql=stmt,
                token_usage={
                    a: usage[a] for a in ("prompt_tokens", "completion_tokens") if a in usage
                },
            )
        if db.dialect != "sqlite" and not (
            cfg.demo
            and cfg.allow_local_pg_fixture
            and db.dialect == "postgres"
            and set(db.schema) == {"sales"}
        ):
            return dict(error="model_unconfigured")
        return dict(generated_sql=demo_sql(request))

    def retrieval(s):
        _, q = parts(s)
        return dict(hits=store.search(s["owner"], q, k))

    def critic(s):
        if not s["hits"]:
            return dict(error="insufficient_evidence")
        index, usage = select_evidence(
            cfg, parts(s)[1], s["hits"], s["token_usage"], "generated_sql" in s
        )
        if index is None:
            return dict(error="insufficient_evidence", token_usage=usage)
        best = s["hits"][index]
        if unsafe(best["text"]):
            return dict(error="unsafe_source", token_usage=usage)
        return dict(
            sources=[{key: v for key, v in best.items() if key != "text"}],
            excerpt=best["text"],
            token_usage=usage,
        )

    def synth(s):
        lines = []
        sources = s.get("sources", []).copy()
        if "rows" in s:
            lines.append("Database result · " + format_rows(s["rows"]))
            sources.append(dict(name="database"))
        if s.get("excerpt"):
            lines.append("Document excerpt · " + s["excerpt"])
        return dict(answer="\n".join(lines), sources=sources)

    def output(s):
        if s.get("error"):
            return dict(
                answer=s.get(
                    "answer",
                    "I could not establish the answer. Check the connected sources and question.",
                ),
                warnings=[s["error"]],
                sources=[],
            )
        return dict(answer=redact(s["answer"]))

    nodes = {
        "input_guardrail": guard,
        "router": router,
        "schema_retrieval": schema,
        "sql_agent": sql,
        "sql_validator": lambda s: dict(
            generated_sql=validate(s["generated_sql"], db.schema, db.dialect, cfg.max_rows)
        ),
        "sql_executor": lambda s: dict(rows=execute(db, s["generated_sql"])),
        "document_retrieval": retrieval,
        "groundedness_critic": critic,
        "synthesis": synth,
        "output_guardrail": output,
        "cost_logger": lambda s: dict(estimated_cost=cost(cfg, s.get("token_usage", {}))),
    }

    def timed(name, fn):
        def step(s):
            start = time.perf_counter()
            reason = None
            try:
                out = fn(s)
            except Exception as exc:
                # A node boundary converts driver and provider errors into public categories.
                reason = diagnostic(exc)
                logging.getLogger(__name__).warning(
                    "request=%s node=%s failure=%s", s["request_id"], name, reason
                )
                out = {"error": name + "_failed"}
                if isinstance(exc, ModelError) and exc.usage:
                    prev = s["token_usage"]
                    out["token_usage"] = {
                        key: prev.get(key, 0) + exc.usage.get(key, 0)
                        for key in prev.keys() | exc.usage.keys()
                    }
                if name in {"input_guardrail", "router"}:
                    out["route"] = "blocked"
                if name == "output_guardrail":
                    out.update(
                        answer="Unable to return a safe answer.",
                        sources=[],
                        warnings=["output_failed"],
                    )
            return {
                **out,
                "trace": s["trace"]
                + [
                    {
                        "node": name,
                        "ms": round((time.perf_counter() - start) * 1000, 3),
                        "failed": "error" in out,
                        **({"reason": reason} if reason else {}),
                    }
                ],
            }

        return step

    for name, fn in nodes.items():
        graph.add_node(name, timed(name, fn))

    def transition(name, next_node):
        def choose(s):
            if s.get("error"):
                return "output_guardrail"
            if name == "router" and s["route"] == "rag":
                return "document_retrieval"
            if name == "sql_executor" and s["route"] == "sql":
                return "synthesis"
            return next_node

        return choose

    names = list(nodes)
    graph.add_edge(START, names[0])
    for a, b in zip(names, names[1:]):
        if a == "output_guardrail":
            graph.add_edge(a, b)
        else:
            graph.add_conditional_edges(a, transition(a, b))
    graph.add_edge("cost_logger", END)
    return graph.compile()


def run_query(graph, question, owner, request_id=None):
    start = time.perf_counter()
    result = graph.invoke(
        {
            "question": question,
            "owner": owner,
            "trace": [],
            "request_id": request_id or uuid.uuid4().hex,
            "sources": [],
            "warnings": [],
            "token_usage": {},
        },
        {"recursion_limit": 15},
    )
    result["execution_time_ms"] = round((time.perf_counter() - start) * 1000, 3)
    return result
