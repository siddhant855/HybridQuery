import httpx
import pytest
from pydantic import SecretStr, ValidationError
from sqlglot.errors import SqlglotError

from src.agents.cost_logger import cost
from src.agents.sql_agent import demo_sql, generate
from src.agents.sql_validator import validate
from src.config import Settings, load_settings
from src.guardrails.pii_detector import redact


@pytest.mark.parametrize(
    "sql",
    [
        "select * from sales",
        "select count(*) from other",
        "select count(*) from x.sales",
        "select password from sales",
        "select secret from sales",
        "select revenue from sales where email='bad'",
        "select revenue from sales; delete from sales",
        "delete from sales",
        "select revenue from sales limit -1",
        "select revenue from sales /*test*/",
        "select 1 from sales",
        "select lower(region) from sales",
        "select region into x from sales",
        "select region from sales join other on true",
        "select (select revenue from sales) from sales",
        "select region from sales union select region from sales",
        "select revenue from sales for update",
        "select revenue from sales where exists (select 1)",
        "select revenue from sales offset 999",
    ],
)
def test_sql_rejections(sql):
    with pytest.raises((ValueError, SqlglotError)):
        validate(sql, {"sales": ["region", "revenue", "password", "secret", "email"]}, "sqlite", 20)


@pytest.mark.parametrize("dialect", ["sqlite", "postgres", "mysql"])
def test_limit_and_dialect(dialect):
    schema = {"sales": ["revenue"]}
    for n in [2, 999]:
        clean = validate(f"SELECT revenue FROM sales LIMIT {n}", schema, dialect, 10)
        assert clean.endswith("LIMIT " + str(min(n, 10)))
        assert validate(clean, schema, dialect, 10) == clean


@pytest.mark.parametrize(
    "q",
    [
        "Revenue for Mars",
        "Revenue for Atlas and Cedar",
        "revenue for 2025",
        "total units revenue",
        "show profit",
    ],
)
def test_unknown_conditions(q):
    with pytest.raises(ValueError):
        demo_sql(q)


def test_secrets_and_config(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("max_rows: 13\nrate: 37")
    monkeypatch.setenv("RATE", "25")
    monkeypatch.setenv("API_KEYS", "k" * 32)
    cfg = load_settings()
    assert cfg.rate == 25 and cfg.max_rows == 13
    assert "k" * 32 not in repr(cfg)
    with pytest.raises(ValidationError):
        Settings(chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValidationError):
        Settings(api_keys="bad")
    with pytest.raises(ValidationError):
        Settings(api_keys="", demo=False)


def test_redaction():
    for raw in [
        "contact@example.org",
        "123-45-6789",
        "192.168.1.1",
        "postgresql://test:example@localhost/db",
        "token=secretvalue",
        "4111 1111 1111 1111",
    ]:
        assert raw not in redact("Text " + raw + " end")
    assert redact("12 units") == "12 units"


def test_structured_model_and_cost(monkeypatch, cfg):
    cfg.groq_api_key = SecretStr("local-unit-fixture")
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"])
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"message": {"content": '{"sql":"SELECT COUNT(*) FROM sales"}'}}],
                "usage": {"prompt_tokens": 15, "completion_tokens": 6},
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    sql, usage = generate(cfg, "Count sales", {"sales": ["region"]}, "sqlite")
    assert sql.startswith("SELECT") and len(calls) == 2
    assert cost(cfg, usage) is None
    cfg.input_per_million = 2
    cfg.output_per_million = 4
    assert cost(cfg, usage) == pytest.approx(54 / 1e6)
    assert cost(cfg, {}) is None


def test_ui_client(monkeypatch):
    from src.services.client import call

    def request(method, url, **options):
        assert url == "http://localhost/api/v1/documents"
        assert options["headers"]["X-Session"] == "work"
        return httpx.Response(200, request=httpx.Request(method, url), json=[])

    monkeypatch.setattr(httpx, "request", request)
    assert call("http://localhost/", "fixture", "work", "GET", "documents") == []


def test_evidence_selector(cfg, monkeypatch):
    from src.agents import groundedness_critic as critic

    cfg.review_excerpts = True
    hits = [{"text": "First"}, {"text": "Second"}]
    usage = {"prompt_tokens": 6, "completion_tokens": 3}
    for raw, expected in [
        ('{"index":1}', 1),
        ('{"index":-1}', None),
        ('{"index":null}', None),
        ('{"index":2}', None),
    ]:
        monkeypatch.setattr(critic, "complete", lambda *args: (raw, usage))
        idx, total = critic.select_evidence(cfg, "Topic", hits, usage, True)
        assert idx == expected and total == {"prompt_tokens": 12, "completion_tokens": 6}


def test_live_requires_explicit_auth(cfg):
    from src.services.workspace import Workspace

    cfg.api_keys = SecretStr("")
    cfg.groq_api_key = SecretStr("local-unit-fixture")
    with pytest.raises(ValueError):
        Workspace(cfg)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://test@localhost/db",
        "mysql+pymysql://test@localhost/db",
        "postgresql://hq_reader@127.0.0.1:54372/postgres",
    ],
)
def test_tls_required(cfg, url):
    from src.db.connection_manager import ConnectionManager

    cfg.database_url = SecretStr(url)
    with pytest.raises(ValueError, match="TLS|CA"):
        ConnectionManager(cfg, True)
