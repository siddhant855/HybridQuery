def sql_metrics(case, state):
    if case["expected_result"] is None:
        return {}
    return {
        "executed": "rows" in state,
        "correct_sql": state.get("rows") == [[case["expected_result"]]],
    }
