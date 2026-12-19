"""Transactional publication of the current DuckDB snapshot."""
import json
from pathlib import Path
import duckdb

from .source import FIELDS, acquire, read_snapshot

SQL = Path(__file__).resolve().parents[1] / "sql"


def connect(data, read_only=False):
    return duckdb.connect(str(data / "fieldatlas.duckdb"), read_only=read_only,
                          config={"memory_limit": "512MB", "threads": 2})


def ingest(data, local=None):
    if local:
        meta, projected = acquire(data, local)
    else:
        if not (data / "fetched").exists():
            raise ValueError("Run make fetch first or supply INPUT=/path/to/release.csv")
        meta, projected = read_snapshot(data, (data / "fetched").read_text().strip())
    with connect(data) as db:
        db.begin()
        try:
            db.execute("""CREATE OR REPLACE TABLE snapshot AS
                SELECT ? AS sha256, ? AS release_date, ? AS metadata""",
                       [meta["sha256"], meta["release"], json.dumps(meta)])
            db.execute("""CREATE OR REPLACE TABLE incoming AS
                SELECT * REPLACE (source_row::BIGINT AS source_row)
                FROM read_csv(?, header=true, columns=?, auto_detect=false,
                              delim=',', quote='"', escape='"', strict_mode=true)""",
                       [str(projected), dict.fromkeys(("source_row","row_hash", *FIELDS), "VARCHAR")])
            for script in ["entities.sql", "rank.sql"]:
                db.execute((SQL / script).read_text())
            total, unique_rows = db.execute(
                "SELECT count(*), count(DISTINCT source_row) FROM records").fetchone()
            if total != meta["houston_rows"] or total != unique_rows:
                raise ValueError("Houston input reconciliation failed")
            offices, members = db.execute(
                "SELECT count(*), sum(observed_clinicians) FROM offices").fetchone()
            if not offices or members != db.execute(
                    "SELECT count(*) FROM office_clinicians").fetchone()[0]:
                raise ValueError("No usable offices or inconsistent office membership")
            db.execute("SELECT * FROM shortlist").fetchall()
            db.commit()
        except Exception:
            db.rollback()
            raise
    return meta
