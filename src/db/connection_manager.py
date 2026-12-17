from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import make_url

from src.config import Settings
from src.guardrails.column_denylist import permitted


class ConnectionManager:
    def __init__(self, cfg: Settings, external=False):
        self.cfg = cfg
        if external:
            url = make_url(cfg.database_url.get_secret_value())
            self.dialect = {
                "postgresql": "postgres",
                "postgresql+psycopg2": "postgres",
                "mysql": "mysql",
                "mysql+pymysql": "mysql",
            }[url.drivername]
            url = url.set(
                drivername="mysql+pymysql" if self.dialect == "mysql" else "postgresql+psycopg2"
            )
            socket = url.query.get("host")
            local_socket = (
                not url.host
                and isinstance(socket, str)
                and socket.startswith("/")
                and "," not in socket
                and "hostaddr" not in url.query
                and "service" not in url.query
            )
            loopback_fixture = (
                cfg.demo
                and url.host == "127.0.0.1"
                and url.database == "postgres"
                and url.username == "hq_reader"
                and url.password is None
                and not url.query
                and cfg.allow_local_pg_fixture
            )
            if (
                self.dialect == "postgres"
                and not loopback_fixture
                and not local_socket
                and url.query.get("sslmode") != "verify-full"
            ):
                raise ValueError("TLS required")
            if self.dialect == "mysql" and not url.query.get("ssl_ca"):
                raise ValueError("CA required")
            opts = {"connect_timeout": 5}
            if self.dialect == "mysql":
                opts.update(
                    read_timeout=cfg.timeout, ssl_verify_identity=True, ssl_verify_cert=True
                )
            self.engine = create_engine(
                url,
                pool_size=3,
                max_overflow=1,
                pool_pre_ping=True,
                pool_timeout=5,
                connect_args=opts,
            )
            allowed = cfg.tables
        else:
            self.dialect = "sqlite"
            path = cfg.data_dir / "demo.sqlite"
            self.engine = create_engine(
                "sqlite:///" + str(path.resolve()), connect_args={"check_same_thread": False}
            )
            allowed = {"sales": ["region", "product", "revenue", "units"]}

            @event.listens_for(self.engine, "connect")
            def readonly(db, record):
                db.execute("PRAGMA query_only=ON")

        try:
            inspector = inspect(self.engine)
            tables = set(inspector.get_table_names())
            self.schema = {
                t: [
                    c["name"]
                    for c in inspector.get_columns(t)
                    if c["name"] in allowed[t] and permitted(c["name"])
                ]
                for t in allowed
                if permitted(t) and t in tables
            }
            if not self.schema or not all(self.schema.values()):
                raise ValueError("No accessible tables")
        except Exception:
            self.engine.dispose()
            raise

    def close(self):
        self.engine.dispose()
