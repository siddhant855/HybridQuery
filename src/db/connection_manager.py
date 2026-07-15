from __future__ import annotations
import logging
import uuid
from typing import Any
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import QueuePool
from src.config import settings
logger = logging.getLogger(__name__)

class ConnectionManager:

    def __init__(self) -> None:
        self._engines: dict[uuid.UUID, Engine] = {}
        self._timeout_seconds: int = settings.sql.query_timeout_seconds

    def connect(self, project_id: uuid.UUID, dialect: str, host: str, port: int, user: str, password: str, database: str) -> Engine:
        if project_id in self._engines:
            logger.info('Engine already exists for project %s, returning cached.', project_id)
            return self._engines[project_id]
        url = self._build_url(dialect, host, port, user, password, database)
        engine = create_engine(url, poolclass=QueuePool, pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=3600, echo=False)
        self._attach_timeout_listener(engine, dialect)
        self._engines[project_id] = engine
        logger.info('Created engine for project %s (%s @ %s:%s/%s)', project_id, dialect, host, port, database)
        return engine

    def test_connection(self, project_id: uuid.UUID) -> bool:
        engine = self._get_engine_or_raise(project_id)
        try:
            with engine.connect() as conn:
                conn.execute(text('SELECT 1'))
            logger.info('Connection test passed for project %s.', project_id)
            return True
        except Exception:
            logger.exception('Connection test failed for project %s.', project_id)
            raise

    def disconnect(self, project_id: uuid.UUID) -> None:
        engine = self._engines.pop(project_id, None)
        if engine is not None:
            engine.dispose()
            logger.info('Disposed engine for project %s.', project_id)

    def disconnect_all(self) -> None:
        for pid in list(self._engines):
            self.disconnect(pid)

    def get_engine(self, project_id: uuid.UUID) -> Engine:
        return self._get_engine_or_raise(project_id)

    def _get_engine_or_raise(self, project_id: uuid.UUID) -> Engine:
        try:
            return self._engines[project_id]
        except KeyError:
            raise KeyError(f'No active connection for project {project_id}. Call connect() first.')

    @staticmethod
    def _build_url(dialect: str, host: str, port: int, user: str, password: str, database: str) -> str:
        if dialect == 'postgresql':
            driver = 'postgresql+psycopg2'
        elif dialect == 'mysql':
            driver = 'mysql+pymysql'
        else:
            raise ValueError(f"Unsupported dialect '{dialect}'. Supported: 'postgresql', 'mysql'.")
        return f'{driver}://{user}:{password}@{host}:{port}/{database}'

    def _attach_timeout_listener(self, engine: Engine, dialect: str) -> None:
        timeout_ms = self._timeout_seconds * 1000
        if dialect == 'postgresql':

            @event.listens_for(engine, 'connect')
            def _set_pg_timeout(dbapi_connection: Any, connection_record: Any) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute(f"SET statement_timeout = '{timeout_ms}'")
                cursor.close()
        elif dialect == 'mysql':

            @event.listens_for(engine, 'connect')
            def _set_mysql_timeout(dbapi_connection: Any, connection_record: Any) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute(f'SET SESSION MAX_EXECUTION_TIME = {timeout_ms}')
                cursor.close()