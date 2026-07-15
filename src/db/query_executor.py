from __future__ import annotations
import logging
import re
import time
import uuid
from typing import Any
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError, ResourceClosedError
from src.config import settings
from src.db.connection_manager import ConnectionManager
logger = logging.getLogger(__name__)
_WRITE_PATTERN = re.compile('^\\s*(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|MERGE|REPLACE|GRANT|REVOKE)\\b', re.IGNORECASE)

class QueryExecutor:

    def __init__(self, connection_manager: ConnectionManager) -> None:
        self._connection_manager = connection_manager
        self._max_rows: int = settings.sql.max_rows
        self._timeout_seconds: int = settings.sql.query_timeout_seconds

    def execute(self, project_id: uuid.UUID, sql: str, params: dict[str, Any] | None=None) -> dict[str, Any]:
        rejection = self._check_write_operation(sql)
        if rejection is not None:
            return rejection
        try:
            engine = self._connection_manager.get_engine(project_id)
        except KeyError as exc:
            return _error_response('ConnectionError', str(exc))
        start = time.perf_counter()
        try:
            with engine.connect() as conn:
                result = conn.execute(text(sql), params or {})
                columns: list[str] = list(result.keys())
                rows: list[list[Any]] = [list(row) for row in result.fetchmany(self._max_rows)]
                row_count = len(rows)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info('Executed query for project %s: %d rows in %.1f ms.', project_id, row_count, elapsed_ms)
            return {'columns': columns, 'rows': rows, 'row_count': row_count, 'execution_time_ms': elapsed_ms}
        except OperationalError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            error_msg = str(exc.orig) if exc.orig else str(exc)
            if _is_timeout_error(error_msg):
                logger.warning('Query timed out for project %s after %.1f ms.', project_id, elapsed_ms)
                return _error_response('QueryTimeout', f'Query exceeded the {self._timeout_seconds}s timeout.')
            logger.exception('Operational error executing query for project %s.', project_id)
            return _error_response('OperationalError', error_msg)
        except ProgrammingError as exc:
            logger.exception('SQL error executing query for project %s.', project_id)
            return _error_response('SQLError', str(exc.orig) if exc.orig else str(exc))
        except ResourceClosedError:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return {'columns': [], 'rows': [], 'row_count': 0, 'execution_time_ms': elapsed_ms}
        except DBAPIError as exc:
            logger.exception('DBAPI error executing query for project %s.', project_id)
            return _error_response('DatabaseError', str(exc.orig) if exc.orig else str(exc))
        except Exception as exc:
            logger.exception('Unexpected error executing query for project %s.', project_id)
            return _error_response('UnexpectedError', str(exc))

    @staticmethod
    def _check_write_operation(sql: str) -> dict[str, Any] | None:
        if _WRITE_PATTERN.match(sql):
            keyword = _WRITE_PATTERN.match(sql).group(1).upper()
            msg = f'Write operation rejected: {keyword} statements are not permitted. Only read-only queries (SELECT) are allowed.'
            logger.warning('Blocked write operation: %s...', sql[:80])
            return _error_response('WriteOperationBlocked', msg)
        return None

def _error_response(error_type: str, message: str) -> dict[str, Any]:
    return {'error': True, 'error_type': error_type, 'message': message}

def _is_timeout_error(error_msg: str) -> bool:
    timeout_indicators = ['statement timeout', 'canceling statement due to statement timeout', 'query execution was interrupted', 'max_execution_time', 'lock wait timeout']
    lower = error_msg.lower()
    return any((indicator in lower for indicator in timeout_indicators))