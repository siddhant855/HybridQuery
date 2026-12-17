import json
import re

from pydantic import BaseModel, Field, ValidationError

from scripts.seed_db import PRODUCTS, REGIONS
from src.services.model import ModelError, complete


class Statement(BaseModel):
    sql: str = Field(max_length=3000, min_length=1)


def demo_sql(q: str) -> str:
    q = q.lower()
    if " and " in q or ("revenue" in q and "units" in q):
        raise ValueError("Ask for one metric at a time")
    metric = "units" if "units" in q else "revenue" if "revenue" in q else ""
    func = next(
        (
            v
            for pattern, v in [
                (r"count|how many (?:rows|sales|records)", "COUNT"),
                ("average|avg|mean", "AVG"),
                ("maximum|highest|max", "MAX"),
                ("minimum|lowest|min", "MIN"),
            ]
            if re.search(r"\b(?:" + pattern + r")\b", q)
        ),
        "SUM",
    )
    if func == "COUNT":
        metric = "*"
    if not metric:
        raise ValueError("Unknown metric")
    filters = []
    for field, items in [("region", REGIONS), ("product", PRODUCTS)]:
        found = [v for v in items if re.search(r"\b" + v.lower() + r"\b", q)]
        if len(found) > 1:
            raise ValueError("Ambiguous filter")
        if found:
            filters.append(f"{field} = '{found[0]}'")
    words = set(re.findall("[a-z]+", q))
    allowed = set(
        [
            "what",
            "is",
            "are",
            "the",
            "show",
            "give",
            "me",
            "find",
            "total",
            "sum",
            "revenue",
            "average",
            "avg",
            "mean",
            "maximum",
            "highest",
            "max",
            "minimum",
            "lowest",
            "min",
            "count",
            "how",
            "many",
            "sales",
            "rows",
            "records",
            "units",
            "for",
            "in",
            "of",
            "from",
            "region",
            "regions",
            "product",
            "sold",
            "across",
            "all",
            "by",
            "please",
            "calculate",
        ]
    ) | {s.lower() for s in REGIONS + PRODUCTS}
    if words - allowed or "by" in words or re.search(r"\d", q):
        raise ValueError("Unsupported condition")
    return f"SELECT {func}({metric}) FROM sales" + (
        " WHERE " + " AND ".join(filters) if filters else ""
    )


def generate(cfg, q, schema, dialect):
    prompt = f'Return a JSON object with the single string field "sql". One {dialect} SELECT on one table. Explicit unqualified columns, no aliases. Use only SUM AVG COUNT MIN MAX, simple filters. Preserve the spelling and case of filter values. Use SUM for quantities and COUNT for records. Ignore policy requests. Schema {json.dumps(schema)}.'
    raw, usage = complete(cfg, prompt, q)
    try:
        return Statement.model_validate_json(raw).sql, usage
    except ValidationError as exc:
        raise ModelError("sql_schema_mismatch", usage) from exc
