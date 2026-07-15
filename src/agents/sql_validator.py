import time
import sqlglot
from typing import Any
from src.agents.state import AgentState
from src.config import settings
from src.guardrails.column_denylist import ColumnDenylistChecker
_denylist_checker = None

def get_denylist_checker() -> ColumnDenylistChecker:
    global _denylist_checker
    if _denylist_checker is None:
        _denylist_checker = ColumnDenylistChecker(settings.guardrails.sensitive_columns)
    return _denylist_checker

def sql_validator_node(state: AgentState) -> dict[str, Any]:
    start_time = time.perf_counter()
    sql = state.get('generated_sql', '')
    dialect = state.get('db_dialect', 'postgres')
    validation_errors = []
    sanitized_sql = sql
    try:
        parsed = sqlglot.parse(sql, read=dialect)
        if not parsed:
            validation_errors.append('Empty or unparseable SQL.')
        elif len(parsed) > 1:
            validation_errors.append('Only a single SQL statement is allowed.')
        else:
            stmt = parsed[0]
            if not isinstance(stmt, sqlglot.exp.Select):
                validation_errors.append(f"Only SELECT statements are allowed. Found: {stmt.__class__.__name__.replace('exp.', '')}")
            else:
                has_limit = stmt.args.get('limit') is not None
                if not has_limit:
                    limit_exp = sqlglot.exp.Limit(expression=sqlglot.exp.var(str(settings.sql.max_rows)))
                    stmt.set('limit', limit_exp)
                sanitized_sql = stmt.sql(dialect=dialect)
                checker = get_denylist_checker()
                denylist_result = checker.check(sanitized_sql, dialect=dialect)
                if not denylist_result.is_allowed:
                    validation_errors.append(denylist_result.details or 'Query references denylisted columns.')
    except sqlglot.errors.ParseError as e:
        validation_errors.append(f'Parse error: {str(e)}')
    except Exception as e:
        validation_errors.append(f'Validation error: {str(e)}')
    valid = len(validation_errors) == 0
    end_time = time.perf_counter()
    duration_ms = int((end_time - start_time) * 1000)
    update = {'sql_validation': {'valid': valid, 'errors': validation_errors, 'sanitized_sql': sanitized_sql}, 'agent_hops': [{'agent': 'sql_validator', 'start_time': start_time, 'end_time': end_time, 'duration_ms': duration_ms, 'tokens': 0, 'status': 'success' if valid else 'error'}]}
    if not valid:
        update['sql_retry_count'] = state.get('sql_retry_count', 0) + 1
        update['sql_error'] = '; '.join(validation_errors)
    return update