def retrieval_metrics(case, state):
    if not case["expected_excerpt"]:
        return {}
    hits = state.get("hits", [])[:5]
    ranks = [i for i, h in enumerate(hits, 1) if h["name"] in case["sources"]]
    return {
        "precision_at_5": len(ranks) / 5,
        "recall_at_5": float(bool(ranks)),
        "mrr": 1 / ranks[0] if ranks else 0,
    }
