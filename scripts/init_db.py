import sqlite3
from contextlib import closing

from src.config import load_settings


def init(cfg):
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cfg.data_dir / "demo.sqlite")) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS sales(region TEXT, product TEXT, revenue INTEGER, units INTEGER, PRIMARY KEY(region,product))"
        )


if __name__ == "__main__":
    init(load_settings())
