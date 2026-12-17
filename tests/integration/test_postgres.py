"""Opt-in smoke test for the disposable PostgreSQL seed only."""

import os

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import DBAPIError

from src.db.connection_manager import ConnectionManager
from src.db.query_executor import execute


@pytest.mark.live
@pytest.mark.skipif(not os.getenv("HQ_TEST_POSTGRES"), reason="Needs isolated PostgreSQL demo")
def test_pg_demo(cfg):
    cfg.database_url = SecretStr(os.environ["HQ_TEST_POSTGRES"])
    cfg.allow_local_pg_fixture = True
    cfg.tables = {"sales": ["revenue", "region", "sold_on", "note", "email"]}
    db = ConnectionManager(cfg, True)
    try:
        assert "email" not in db.schema["sales"]
        from src.agents.graph import build_graph, run_query
        from src.db.vector_store import VectorStore

        result = run_query(build_graph(VectorStore(cfg), db), "Total revenue for North", "local")
        assert "2400.00" in result["answer"]
        assert execute(db, "SELECT SUM(revenue) FROM sales") == [["2400.00"]]
        assert execute(db, "SELECT sold_on, note FROM sales ORDER BY sold_on LIMIT 1") == [
            ["2026-01-01", None]
        ]
        with db.engine.connect() as conn:
            assert conn.exec_driver_sql("SHOW transaction_read_only").scalar() == "on"
            with pytest.raises(DBAPIError):
                conn.exec_driver_sql("SELECT email FROM sales")
    finally:
        db.close()
