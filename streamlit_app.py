import os
import uuid
from pathlib import Path

import httpx
import streamlit as st
from dotenv import load_dotenv

from src.services.client import call

load_dotenv()
st.set_page_config(page_title="HybridQuery", layout="wide")
st.markdown(
    """<style>.block-container {max-width:1050px;padding-top:3rem} h1{letter-spacing:-.04em} [data-testid=stSidebar]{background:#102839} [data-testid=stSidebar] :is(p,h1,h2,h3,label,small){color:#ebf7fa} [data-testid=stSidebar] button p{color:#102839} [data-testid=stSidebar] summary span{color:white} </style>""",
    unsafe_allow_html=True,
)
s = st.session_state
s.setdefault("session", uuid.uuid4().hex)
s.setdefault("history", [])
s.setdefault("source", "Disconnected")
with st.sidebar:
    st.title("HybridQuery")
    st.caption("SQL  /  DOCUMENTS")
    path = Path(os.getenv("DATA_DIR", "data")) / "demo.key"
    token = st.text_input("Access token", type="password", help="Leave blank for the local demo.")
    if not token and path.exists():
        token = path.read_text().strip()
    if s.get("token") != token:
        s.update(token=token, session=uuid.uuid4().hex, history=[], source="Disconnected")
    view = st.radio(
        "Workspace",
        ["Ask", "Database", "Documents", "Evaluation", "Usage"],
        label_visibility="collapsed",
    )
    st.caption("Source · " + s.source)
    with st.expander("Session details"):
        st.text(s.session)
        st.caption("Reuse this ID with the same token to reopen documents.")
        restored = st.text_input("Saved session", max_chars=32)
        if st.button("Reopen session") and len(restored) == 32 and restored.isalnum():
            s.update(session=restored, history=[], source="Disconnected")
            st.rerun()


def api(path, method="GET", **kwargs):
    try:
        return call(
            os.getenv("API_URL", "http://127.0.0.1:8000"), token, s.session, method, path, **kwargs
        )
    except httpx.HTTPStatusError as exc:
        st.error(
            f"{exc.response.status_code} · " + exc.response.json().get("detail", "Request failed")
        )
    except httpx.HTTPError:
        st.error("Backend unavailable. Check the API address and try again.")
    st.stop()


def connect(name):
    with st.spinner("Connecting sources…"):
        api("database/connect", "POST", json={"source": name})
    s.source = name
    st.rerun()


if view == "Ask":
    st.title("Ask your sources")
    st.caption("Combine sales figures with excerpts from the policy library.")
    if s.source == "Disconnected":
        st.info("The local demo includes 15 sales records and 30 short synthetic policies.")
        if st.button("Load demo", type="primary"):
            connect("demo")
    examples = [
        "Total revenue for North",
        "Explain the refund policy",
        "Total units for Atlas and the shipping policy",
    ]
    q = None
    for col, example in zip(st.columns(3), examples):
        if col.button(example, width="stretch"):
            q = example
    if st.button("Clear conversation", disabled=not s.history):
        s.history = []
        st.rerun()
    q = st.chat_input("Ask a question") or q
    if q:
        with st.spinner("Checking sources…"):
            result = api("query", "POST", json={"question": q})
        s.history.append((q, result))
        s.history = s.history[-30:]
        st.rerun()
    for question, r in s.history:
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            st.caption(f"{r['route'].upper()}   /   {r['execution_time_ms']:.1f} ms")
            st.code(r["answer"], language=None, wrap_lines=True)
            for ref in r["sources"]:
                st.text(
                    "Source · " + ref["name"] + (f" · page {ref['page']}" if "page" in ref else "")
                )
            if r["warnings"]:
                st.warning(", ".join(r["warnings"]))
            with st.expander("Execution details"):
                if r["generated_sql"]:
                    st.code(r["generated_sql"], language="sql")
                st.dataframe(r["trace"])
                st.write("Token usage", r["token_usage"] or "Unavailable or local")
                st.write(
                    "Estimated cost",
                    r["estimated_cost"] if r["estimated_cost"] is not None else "Unknown",
                )
            vote = st.feedback("thumbs", key=r["request_id"])
            if vote is not None and s.get("sent" + r["request_id"]) != vote:
                api(
                    "feedback",
                    "POST",
                    json=dict(request_id=r["request_id"], vote=["down", "up"][vote]),
                )
                s["sent" + r["request_id"]] = vote
elif view == "Database":
    st.title("Database")
    st.write("Connect the synthetic database or the administrator’s configured read-only source.")
    if st.button("Load demo"):
        connect("demo")
    if st.button("Connect configured source"):
        connect("configured")
    if st.button("Show permitted schema"):
        st.json(api("database/schema"))
elif view == "Documents":
    st.title("Documents")
    file = st.file_uploader("Add a source", type=["pdf", "txt", "docx", "csv", "xlsx"])
    if file and st.button("Index document"):
        api("documents/upload", "POST", files={"file": (file.name, file.getvalue())})
        st.success("Indexed")
    for doc in api("documents"):
        a, b = st.columns([5, 1])
        a.text(doc["name"])
        if b.button("Delete", key=doc["id"]):
            api("documents/" + doc["id"], "DELETE")
            st.rerun()
elif view == "Evaluation":
    import json

    st.title("Offline evaluation")
    summary = Path("results/summary.json")
    if summary.exists():
        reports = json.loads(summary.read_text())
        full = reports["full"]
        st.caption("Synthetic questions · One local run · No hosted inference")
        a, b, c = st.columns(3)
        a.metric("Cases passed", f"{full['passed_count']} / {full['cases']}")
        b.metric("Recall at 5", f"{full['recall_at_5']:.0%}")
        c.metric("95th percentile", f"{full['p95_ms']:.1f} ms")
        st.subheader("Comparison by test set")
        st.dataframe(
            [
                {
                    "Mode": name,
                    "Cases": r["cases"],
                    "Passed": r["passed_count"],
                    "Mean (ms)": round(r["latency_ms"], 2),
                }
                for name, r in reports.items()
            ],
            hide_index=True,
        )
        st.caption("Single-source baselines use only their own question category.")
        errors = Path("results/failures.md")
        if errors.exists():
            st.subheader("Cases needing review")
            for line in errors.read_text().splitlines():
                if line.startswith("- "):
                    st.text(line[2:].replace("insufficient_evidence", "· Insufficient evidence ·"))
        with st.expander("All measures"):
            st.json(reports)
    else:
        st.code("python -m scripts.run_evaluation")
else:
    st.title("Usage")
    stats = api("metrics")
    st.metric("Session requests", len(stats["requests"]))
    if stats["requests"]:
        st.metric("Successful", f"{stats['success_rate']:.0%}")
        st.bar_chart([r["latency_ms"] for r in stats["requests"]])
        st.dataframe(
            [{k: r[k] for k in ("route", "latency_ms", "error", "cost")} for r in stats["requests"]]
        )
