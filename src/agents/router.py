import re


def route(q: str) -> str:
    sql = bool(
        re.search(
            r"\b(count|sum|average|avg|total|how many|maximum|minimum|max|min|revenue|sales|profit|quantity|price|units|database|records|rows|list|rank)\b",
            q,
            re.IGNORECASE,
        )
    )
    docs = bool(
        re.search(
            r"\b(policy|guidelines?|document|report|manual|handbook|procedure|explain|summarize|according to)\b",
            q,
            re.IGNORECASE,
        )
    )
    if sql:
        return "hybrid" if docs else "sql"
    if docs:
        return "rag"
    if len(q.split()) < 3:
        return "clarify"
    return "rag"
