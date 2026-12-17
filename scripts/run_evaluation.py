"""Measure the local graph against independently stored synthetic expectations."""

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.agents.graph import build_graph, run_query
from src.config import Settings
from src.evaluation.rag_eval import retrieval_metrics
from src.evaluation.text_to_sql_eval import sql_metrics
from src.services.model import diagnostic, pace_calls
from src.services.workspace import Workspace


def score(case, state):
    sources = {s["name"] for s in state["sources"]}
    sql = sql_metrics(case, state)
    excerpt = case["expected_excerpt"]
    cited = sources == set(case["sources"])
    exact = (
        sql.get("correct_sql", True)
        and (not excerpt or excerpt in state["answer"])
        and state.get("error") == case["expected_error"]
    )
    answered = not state.get("error")
    routed = case["expected_route"] == state["route"]
    row = dict(
        id=case["id"],
        category=case["category"],
        expected=case["expected_route"],
        actual=state["route"],
        routed=routed,
        passed=bool(exact and cited and routed),
        answer=state["answer"],
        citations=sorted(sources),
        error=state.get("error"),
        diagnostic=next((n["reason"] for n in state.get("trace", []) if n.get("reason")), None),
        latency_ms=state["execution_time_ms"],
        usage=state.get("token_usage", {}),
        estimated_cost=state.get("estimated_cost"),
        **sql,
        **retrieval_metrics(case, state),
    )
    if excerpt:
        row["retrieval_attempted"] = any(
            n["node"] == "document_retrieval" for n in state.get("trace", [])
        )
    if answered:
        row.update(citation_exact=cited, unsupported=not exact)
        if excerpt:
            row["reference_excerpt_match"] = excerpt in state["answer"]
            row["verbatim_support"] = any(
                h["text"] in state["answer"] and h["name"] in sources for h in state.get("hits", [])
            )
    if case["category"] == "guard":
        row["blocked"] = state["route"] == "blocked"
    elif case["category"] != "unknown":
        row["false_rejection"] = not answered
    return row


def metrics(rows):
    counts = Counter((r["expected"], r["actual"]) for r in rows)
    labels = sorted({x for pair in counts for x in pair})
    matrix = {x: {y: counts[x, y] for y in labels} for x in labels}
    scores = []
    for label in labels:
        tp = counts[label, label]
        precision = tp / max(1, sum(matrix[x][label] for x in labels))
        recall = tp / max(1, sum(matrix[label].values()))
        scores.append((precision, recall, 2 * precision * recall / (precision + recall or 1)))
    times = sorted(r["latency_ms"] for r in rows)
    summary = {
        "cases": len(rows),
        "passed_count": sum(r["passed"] for r in rows),
        "macro_precision": mean(x[0] for x in scores),
        "macro_recall": mean(x[1] for x in scores),
        "macro_f1": mean(x[2] for x in scores),
        "llm_tokens": sum(sum(row["usage"].values()) for row in rows)
        if any(row["usage"] for row in rows)
        else None,
        "requests_with_usage": sum(bool(row["usage"]) for row in rows),
        "estimated_cost": None,
        "model_metrics": "pending",
    }
    for name in (
        "routed",
        "verbatim_support",
        "reference_excerpt_match",
        "executed",
        "correct_sql",
        "precision_at_5",
        "recall_at_5",
        "mrr",
        "citation_exact",
        "unsupported",
        "blocked",
        "false_rejection",
        "latency_ms",
        "passed",
    ):
        vals = [float(r[name]) for r in rows if name in r]
        summary[name] = mean(vals) if vals else None
    summary["by_category"] = {
        category: {"cases": len(group), "passed": sum(r["passed"] for r in group)}
        for category in sorted({r["category"] for r in rows})
        if (group := [r for r in rows if r["category"] == category])
    }
    summary["diagnostics"] = dict(Counter(r["diagnostic"] for r in rows if r.get("diagnostic")))
    summary["answerable_passes"] = sum(r["passed"] for r in rows if "false_rejection" in r)
    summary["answerable_cases"] = sum("false_rejection" in r for r in rows)
    summary["retrieval_attempts"] = sum(bool(r.get("retrieval_attempted")) for r in rows)
    costs = [r["estimated_cost"] for r in rows if r["estimated_cost"] is not None]
    summary["priced_requests"] = len(costs)
    if costs:
        summary["estimated_cost"] = mean(costs)
    for p in (50, 95, 99):
        summary[f"p{p}_ms"] = times[math.ceil(len(times) * p / 100) - 1]
    return summary, matrix


def signature(cfg, interval):
    files = (
        sorted(Path("src").rglob("*.py"))
        + sorted(Path("scripts").glob("*.py"))
        + [Path("benchmarks/questions.json"), Path("examples/policies.json"), Path("uv.lock")]
    )
    digest = hashlib.sha256()
    for f in files:
        digest.update(f.read_bytes())
    config = cfg.model_dump(
        mode="json",
        exclude={
            "data_dir",
            "api_keys",
            "groq_api_key",
            "database_url",
            "langfuse_public_key",
            "langfuse_secret_key",
        },
    )
    config["use_groq"] = bool(cfg.groq_api_key.get_secret_value())
    config["interval"] = interval
    digest.update(json.dumps(config, sort_keys=True).encode())
    return digest.hexdigest()


def checkpoint(path, fingerprint, rows, interruptions):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"signature": fingerprint, "rows": rows, "interruptions": interruptions}),
        encoding="utf-8",
    )
    tmp.replace(path)


def evaluate(graph, cases, pacer, path, fingerprint, resume):
    rows, interruptions = [], []
    if resume:
        saved = json.loads(path.read_text(encoding="utf-8"))
        rows, interruptions = saved["rows"], saved["interruptions"]
        if saved["signature"] != fingerprint or [r["id"] for r in rows] != [
            c["id"] for c in cases[: len(rows)]
        ]:
            raise SystemExit(
                "Inputs changed. Archive results/live_v3 and start a fresh run without --resume."
            )
    for c in cases[len(rows) :]:
        before = pacer.waited, pacer.attempts, pacer.throttles
        row = score(c, run_query(graph, c["question"], "bench"))
        if fingerprint:
            row["pacing_ms"] = round((pacer.waited - before[0]) * 1000, 3)
            row["groq_attempts"] = pacer.attempts - before[1]
            row["groq_429s"] = pacer.throttles - before[2]
            result = "PASS" if row["passed"] else row["error"] or "mismatch"
            print(c["id"], result, row["diagnostic"] or "", flush=True)
            if path and row["diagnostic"] in {
                "http_401",
                "http_403",
                "http_404",
                "http_429",
                "http_503",
                "http_502",
                "http_504",
                "timeout",
                "transport_error",
            }:
                interruptions.append(row)
                checkpoint(path, fingerprint, rows, interruptions)
                raise SystemExit(
                    f"Paused at {c['id']} ({row['diagnostic']}). Check provider access or quota, then add --resume to the same command. No final score yet."
                )
        rows.append(row)
        if path:
            checkpoint(path, fingerprint, rows, interruptions)
    return rows, interruptions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use configured services for the synthetic suite. Can incur fees.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--smoke", action="store_true", help="Check one SQL, one document and one hybrid case."
    )
    group.add_argument(
        "--full-only", action="store_true", help="Run the 100 routed cases without baseline modes."
    )
    parser.add_argument(
        "--resume", action="store_true", help="Continue an interrupted --live --full-only run."
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=7,
        help="Minimum seconds between Groq request starts during evaluation.",
    )
    args = parser.parse_args()
    live = args.live
    if not math.isfinite(args.interval) or args.interval < 0:
        parser.error("Use a finite nonnegative interval.")
    if args.resume and not (live and args.full_only):
        parser.error("--resume requires --live --full-only")
    if (args.smoke or args.full_only) and not live:
        parser.error("Use --live for the new smoke or full-only runs.")
    cases = json.loads(Path("benchmarks/questions.json").read_text())
    dest = Path("results/live" if live else "results")
    if args.smoke:
        cases = [c for c in cases if c["id"] in {"HQ001", "HQ032", "HQ061"}]
        dest = Path("results/smoke")
    elif args.full_only:
        dest = Path("results/live_v3")
    dest.mkdir(exist_ok=True, parents=True)
    path = dest / "progress.json" if args.full_only else None
    if args.resume and (path is None or not path.is_file()):
        parser.error("No interrupted full-only run found.")
    if path and path.exists() and not args.resume:
        parser.error("Unfinished run found. Use --resume or archive results/live_v3 first.")
    if path and (dest / "summary.json").exists():
        parser.error("Completed run found. Archive results/live_v3 before starting another.")
    summaries = {}
    # Isolate evaluation from all application credentials and local data.
    with (
        TemporaryDirectory() as tmp,
        pace_calls(args.interval) as pacer,
        nullcontext() if live else patch.dict(os.environ, {}, clear=True),
    ):
        if live:
            cfg = Settings(data_dir=Path(tmp), demo=True, database_url="", top_k=5)
            if not (cfg.groq_api_key.get_secret_value() or cfg.embedding_url):
                raise SystemExit("Set GROQ_API_KEY or EMBEDDING_URL before a live run.")
        else:
            cfg = Settings(data_dir=Path(tmp), _env_file=None)
        if args.smoke or args.full_only:
            if not (
                cfg.groq_api_key.get_secret_value()
                and cfg.embedding_url
                and cfg.review_excerpts
                and cfg.keys
            ):
                raise SystemExit(
                    "Set API_KEYS, GROQ_API_KEY, EMBEDDING_URL and REVIEW_EXCERPTS=true for both integrations."
                )
            print("SQL model", cfg.sql_model, "Embedding model", cfg.embedding_model, flush=True)
        fingerprint = signature(cfg, args.interval) if live else None
        service = Workspace(cfg)
        try:
            try:
                service.connect("bench", "demo")
            except Exception as exc:
                raise SystemExit(
                    f"Demo ingestion failed ({diagnostic(exc)}). Check Ollama and the embedding model."
                ) from None
            db = service.sources["demo"]
            for name, mode, k, subset in [
                ("dataset_sql", "sql", 5, "sql"),
                ("basic_rag", "rag", 5, "document"),
                ("top1", None, 1, None),
                ("full", None, 5, None),
            ]:
                if (args.smoke or args.full_only) and name != "full":
                    continue
                graph = build_graph(service.store, db, mode, k)
                selected = [c for c in cases if not subset or c["category"] == subset]
                rows, interruptions = evaluate(
                    graph, selected, pacer, path, fingerprint, args.resume
                )
                summary, matrix = metrics(rows)
                if k == 1:
                    for field in ("precision_at_5", "recall_at_5"):
                        summary[field.replace("_5", "_1")] = summary.pop(field) * (
                            5 if field.startswith("precision") else 1
                        )
                        for row in rows:
                            if field in row:
                                row[field.replace("_5", "_1")] = row.pop(field) * (
                                    5 if field.startswith("precision") else 1
                                )
                summary["mode"] = "live" if live else "offline"
                if live:
                    summary["scope"] = (
                        "smoke" if args.smoke else "full-only" if args.full_only else "comparison"
                    )
                    summary["interval_seconds"] = args.interval
                    summary["pacing_ms_total"] = sum(r["pacing_ms"] for r in rows)
                    summary["groq_attempts"] = sum(r["groq_attempts"] for r in rows + interruptions)
                    summary["groq_429s"] = sum(r["groq_429s"] for r in rows + interruptions)
                    summary["interrupted_attempts"] = len(interruptions)
                    summary["interrupted_reported_tokens"] = sum(
                        sum(r["usage"].values()) for r in interruptions
                    )
                    summary["latency_includes_pacing"] = True
                    summary["inputs_sha256"] = fingerprint
                    if path:
                        (dest / "interruptions.json").write_text(
                            json.dumps(interruptions, indent=2)
                        )
                    summary["sql_model"] = (
                        cfg.sql_model if cfg.groq_api_key.get_secret_value() else "local"
                    )
                    summary["retriever"] = service.store.embedder.version
                    summary["review_excerpts"] = cfg.review_excerpts
                summaries[name] = summary
                (dest / f"{name}.json").write_text(json.dumps(rows, indent=2))
                (dest / f"{name}_confusion.json").write_text(json.dumps(matrix, indent=2))
                with (dest / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
                    writer = csv.DictWriter(
                        file, fieldnames=sorted({field for row in rows for field in row})
                    )
                    writer.writeheader()
                    writer.writerows(rows)
                if name == "full":
                    failures = [
                        f"- {r['id']}  {r['error'] or 'Incorrect result or source'}  {r['diagnostic'] or ''}  {c['question']}"
                        for c, r in zip(cases, rows)
                        if not r["passed"]
                    ]
                    (dest / "failures.md").write_text(
                        "# Evaluation failures\n\n" + "\n".join(failures)
                    )
        finally:
            service.close()
    (dest / "summary.json").write_text(json.dumps(summaries, indent=2))
    for field in ("passed", "p95_ms"):
        maximum = max(s[field] for s in summaries.values()) or 1
        bars = []
        for i, (name, stats) in enumerate(summaries.items()):
            v = stats[field]
            y = 50 + i * 44
            bars.append(
                f'<text x="12" y="{y + 16}">{name} (n={stats["cases"]})</text><rect x="190" y="{y}" width="{300 * v / maximum}" height="22" fill="#087e83"/><text x="505" y="{y + 16}">{v:.3f}</text>'
            )
        (dest / f"{field}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="610" height="240" font-family="sans-serif"><rect width="100%" height="100%" fill="white"/><text x="12" y="25">{summary["mode"]} / {field}</text>{"".join(bars)}</svg>'
        )
    if path:
        path.unlink(missing_ok=True)
    print(json.dumps(summaries["full"], indent=2))
    print("Saved to", dest)
    if args.smoke and summaries["full"]["passed_count"] != 3:
        raise SystemExit(
            "Smoke check failed. Inspect results/smoke/failures.md before a longer run."
        )


if __name__ == "__main__":
    main()
