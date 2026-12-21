"""Precompute comparable, CMS-only market factors. Detailed account scoring stays lazy."""
import json
import time
import tomllib
import duckdb
from ..intelligence.model import commercial, contributions, score, weights
from ..intelligence.store import copy_rows
from ..pipeline import SQL
from .geography import tables
from . import DATA

CONFIG = SQL.parent / "config/markets.toml"
FACTORS = ("volume", "concentration", "compactness", "expansion", "quality")


def settings():
    with CONFIG.open("rb") as f:
        cfg = tomllib.load(f)
    if not 0 <= cfg["prior_sites"] <= 1000:
        raise ValueError("Invalid market prior")
    for w in cfg["weights"].values():
        if len(w) != 5 or min(w) < 0 or abs(sum(w) - 100) > 1e-8:
            raise ValueError("Expected five nonnegative weights summing to 100")
    return cfg


def qualifying(db, cfg):
    for t, specialty in cfg["specialties"].items():
        params = cfg["eligibility"] | specialty.get("eligibility", {})
        query = f"""SELECT id,observed_clinicians,{t},houston_sites FROM sites WHERE review_blockers=''
         AND observed_clinicians between ? and ? AND {t}>=?"""
        for sid, n, target, branches in db.execute(
            query, [params["min_site"], params["max_site"], params["min_target"]]
        ).fetchall():
            row = dict(
                target=t,
                observed_clinicians=n,
                target_clinicians=target,
                houston_sites=branches,
                review_blockers="",
            )
            errors, features = commercial(row, cfg)
            if not errors:
                yield sid, t, score(
                    contributions(features, weights(cfg, t, "balanced"))
                )


def compute(data, path=None):
    start = time.perf_counter()
    conf = settings()
    with duckdb.connect(
        str(path or data / "national.duckdb"),
        config={"threads": 2, "memory_limit": "1GB"},
    ) as db:
        db.begin()
        cfg = json.loads(db.execute("select cfg from release").fetchone()[0])
        tables(db, data / "geography")
        db.execute(
            "create or replace table qualifying(id varchar,specialty varchar,fit double)"
        )
        copy_rows(db, "qualifying", qualifying(db, cfg))
        db.execute(
            "create or replace table threshold as select ? as cutoff,? as prior",
            [cfg["bands"]["high"], conf["prior_sites"]],
        )
        db.execute((SQL / "markets.sql").read_text())
        db.execute((SQL / "market_factors.sql").read_text())
        db.execute("DROP TABLE geography; DROP TABLE crosswalk; DROP TABLE qualifying")
        db.commit()
        print(
            db.execute(
                "select kind,count(*),sum(offices) from markets group by 1"
            ).fetchall()
        )
        print("Seconds", round(time.perf_counter() - start, 2))


if __name__ == "__main__":
    compute(DATA)
