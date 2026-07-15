from __future__ import annotations
import logging
from dataclasses import dataclass, field
import sqlglot
from sqlglot import exp as expressions
from src.config import settings
logger = logging.getLogger(__name__)
_DIALECT_MAP: dict[str, str] = {'postgres': 'postgres', 'postgresql': 'postgres', 'mysql': 'mysql', 'sqlite': 'sqlite', 'bigquery': 'bigquery', 'snowflake': 'snowflake', 'duckdb': 'duckdb'}

@dataclass(frozen=True)
class DenylistResult:
    is_allowed: bool
    denied_columns: list[str]
    details: str | None = None

class ColumnDenylistChecker:

    def __init__(self, denylist: list[str] | None=None) -> None:
        raw = denylist if denylist is not None else list(settings.guardrails.sensitive_columns)
        self._denylist: set[str] = {c.lower() for c in raw}

    @staticmethod
    def _resolve_dialect(dialect: str) -> str:
        return _DIALECT_MAP.get(dialect.lower(), dialect.lower())

    def _extract_columns(self, sql: str, dialect: str) -> set[str]:
        resolved_dialect = self._resolve_dialect(dialect)
        columns: set[str] = set()
        try:
            parsed = sqlglot.parse(sql, dialect=resolved_dialect)
        except sqlglot.errors.ParseError as exc:
            logger.warning('Failed to parse SQL for denylist check: %s', exc)
            return columns
        for statement in parsed:
            if statement is None:
                continue
            for node in statement.walk():
                if isinstance(node, expressions.Column):
                    col_name = node.name
                    if col_name:
                        columns.add(col_name.lower())
        return columns

    def check(self, sql: str, dialect: str='postgres') -> DenylistResult:
        if not self._denylist:
            return DenylistResult(is_allowed=True, denied_columns=[], details='Denylist is empty; all columns allowed.')
        referenced = self._extract_columns(sql, dialect)
        denied = sorted(referenced & self._denylist)
        if denied:
            details = f"Query references denied column(s): {', '.join(denied)}. Access to these columns is restricted by policy."
            logger.warning(details)
            return DenylistResult(is_allowed=False, denied_columns=denied, details=details)
        return DenylistResult(is_allowed=True, denied_columns=[], details=None)

    def update_denylist(self, columns: list[str]) -> None:
        self._denylist = {c.lower() for c in columns}
        logger.info('Column denylist updated: %s', self._denylist)