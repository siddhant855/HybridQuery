import json
import time

from src.agents.sql_validator import validate
from src.db.connection_manager import ConnectionManager
from src.guardrails.pii_detector import redact


def execute(db: ConnectionManager, sql: str) -> list[list]:
    clean = validate(sql, db.schema, db.dialect, db.cfg.max_rows)
    with db.engine.connect() as conn:
        if db.dialect == "postgres":
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET LOCAL statement_timeout = {db.cfg.timeout * 1000}")
        elif db.dialect == "mysql":
            conn.exec_driver_sql(f"SET SESSION MAX_EXECUTION_TIME = {db.cfg.timeout * 1000}")
            conn.exec_driver_sql("START TRANSACTION READ ONLY")
        else:
            deadline = time.monotonic() + db.cfg.timeout
            assert conn.connection.driver_connection is not None
            conn.connection.driver_connection.set_progress_handler(
                lambda: int(time.monotonic() > deadline), 1000
            )
        try:
            rows = [list(row) for row in conn.exec_driver_sql(clean).fetchmany(db.cfg.max_rows)]
            return [
                [redact(x) if isinstance(x, str) else x for x in row]
                for row in json.loads(json.dumps(rows, default=str))
            ]
        finally:
            if db.dialect == "sqlite":
                assert conn.connection.driver_connection is not None
                conn.connection.driver_connection.set_progress_handler(None, 0)
