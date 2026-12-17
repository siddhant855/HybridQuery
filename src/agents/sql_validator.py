import sqlglot
from sqlglot import exp

from src.guardrails.column_denylist import permitted

ALLOWED = set(
    [
        "select",
        "from",
        "table",
        "identifier",
        "column",
        "count",
        "sum",
        "avg",
        "max",
        "min",
        "where",
        "eq",
        "gt",
        "gte",
        "lt",
        "lte",
        "neq",
        "and",
        "or",
        "literal",
        "star",
        "limit",
        "order",
        "ordered",
        "group",
        "distinct",
        "paren",
        "in",
        "between",
    ]
)


def validate(sql: str, schema: dict[str, list[str]], dialect: str, limit: int) -> str:
    if len(sql) > 3000 or any(x in sql for x in ["--", "/*", "#", "\\", "\x00"]):
        raise ValueError("Invalid SQL")
    statements = sqlglot.parse(sql, read=dialect)
    root = statements[0] if len(statements) == 1 else None
    if not isinstance(root, exp.Select):
        raise ValueError("One SELECT required")
    tables = list(root.find_all(exp.Table))
    if len(tables) != 1 or tables[0].db or tables[0].catalog or tables[0].name not in schema:
        raise ValueError("Table policy")
    if any(not (expr.find(exp.Column) or expr.find(exp.Star)) for expr in root.expressions):
        raise ValueError("Projection must reference approved data")
    for n in root.walk():
        if n.key not in ALLOWED or (isinstance(n, exp.Select) and n is not root):
            raise ValueError("Unsupported expression")
        if isinstance(n, exp.Column) and (
            n.name not in schema[tables[0].name] or not permitted(n.name) or n.table
        ):
            raise ValueError("Column policy")
        if isinstance(n, exp.Star) and not isinstance(n.parent, exp.Count):
            raise ValueError("Wildcard")
        if isinstance(n, exp.Identifier) and not permitted(n.name):
            raise ValueError("Identifier")
    bound = root.args.get("limit")
    if bound:
        if not bound.expression.is_int:
            raise ValueError("Invalid limit")
        limit = min(limit, int(bound.expression.this))
    return root.limit(limit).sql(dialect=dialect, identify=True, comments=False)
