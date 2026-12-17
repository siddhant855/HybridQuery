import sqlite3
from contextlib import closing

from scripts.init_db import init
from src.config import load_settings

REGIONS = ["North", "South", "East", "West", "Central"]
PRODUCTS = ["Atlas", "Beacon", "Cedar"]


def seed(cfg):
    init(cfg)
    with closing(sqlite3.connect(cfg.data_dir / "demo.sqlite")) as db, db:
        db.executemany(
            "INSERT OR IGNORE INTO sales VALUES (?,?,?,?)",
            [
                (r, p, (i + 2) * (j + 3) * 100, 3 * i + 2 * j + 1)
                for i, r in enumerate(REGIONS)
                for j, p in enumerate(PRODUCTS)
            ],
        )


if __name__ == "__main__":
    seed(load_settings())
