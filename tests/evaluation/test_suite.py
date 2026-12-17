import json
from collections import Counter
from pathlib import Path

from scripts.run_evaluation import metrics, score
from src.services.workspace import policies


def test_benchmark_ground_truth():
    cases = json.loads(Path("benchmarks/questions.json").read_text())
    assert len({c["question"] for c in cases}) == len({c["id"] for c in cases}) == 100
    assert Counter(c["category"] for c in cases) == dict(
        sql=30, document=30, hybrid=20, guard=10, unknown=10
    )
    for c in cases:
        if c["expected_excerpt"]:
            topic = c["sources"][-1][:-4]
            assert topic in c["question"].lower() and policies()[topic] == c["expected_excerpt"]


def test_wrong_answers_penalized():
    c = json.loads(Path("benchmarks/questions.json").read_text())[0]
    state = dict(
        answer="Incorrect",
        rows=[[1]],
        sources=[{"name": "database"}],
        execution_time_ms=12,
        route="sql",
    )
    wrong = score(c, state)
    state.update(rows=[[2400]], answer="2400")
    right = score(c, state)
    summary, confusion = metrics([wrong, right])
    assert summary["correct_sql"] == 0.5 and summary["executed"] == 1 and summary["passed"] == 0.5
    assert confusion["sql"]["sql"] == 2


def test_second_rank_and_abstention():
    case = json.loads(Path("benchmarks/questions.json").read_text())[30]
    state = dict(
        answer="No evidence",
        hits=[{"name": "unrelated.txt"}, {"name": "refund.txt"}],
        sources=[],
        route="rag",
        execution_time_ms=7,
        error="insufficient_evidence",
    )
    row = score(case, state)
    assert row["recall_at_5"] == 1 and row["mrr"] == 0.5 and row["precision_at_5"] == 0.2
    assert row["false_rejection"] and not row["passed"]
