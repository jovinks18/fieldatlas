"""Build one national office index in bounded state partitions. Never edit the Houston snapshot."""
import csv
import json
import os
from pathlib import Path
import tempfile
import time

import duckdb

from ..source import read_snapshot
from ..pipeline import SQL, connect

from . import DATA


def project(db, path, meta):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader(stream))

    def quote(x):
        return '"' + x.strip().replace('"', '""') + '"'

    fields = ", ".join(
        f"{quote(v)} as {quote(k)}" for k, v in meta["header_map"].items()
    )
    values = ", ".join(f"coalesce({quote(k)},'')" for k in header)
    # Preserve logical CSV row ordinals and the original all-column digest before projection.
    db.execute(
        f"""CREATE TABLE raw AS SELECT *,coalesce(upper(trim(state)),'') AS region FROM
      (SELECT row_number() over () AS source_row, sha256(concat_ws(chr(0),{values})) row_hash,
       {fields} FROM read_csv(?,header=true,all_varchar=true,delim=',',quote='"',escape='"',strict_mode=true))
      ORDER BY region""",
        [str(path)],
    )
    if db.execute("select count(*) from raw").fetchone()[0] != meta["source_rows"]:
        raise ValueError("National row reconciliation failed")
    db.execute("set preserve_insertion_order=false")


def offices(db, meta, cfg):
    labels = list(cfg["specialties"])
    fields = ",".join(
        f"count(distinct npi) filter(where pri_spec=?) as {key}" for key in labels
    )
    db.execute(
        "create table snapshot as select ? sha256,? release_date",
        [meta["sha256"], meta["release"]],
    )
    script = (SQL / "entities.sql").read_text()
    regions = db.execute("select distinct region from raw order by region").fetchall()
    db.execute(
        "create table national.audit(region varchar,disposition varchar,n bigint)"
    )
    for i, (state,) in enumerate(regions):
        db.execute(
            "create or replace table incoming as select * exclude(region) from raw where region=?",
            [state],
        )
        db.execute(script)
        db.execute(
            "insert into national.audit select ?,disposition,count(*) from records group by disposition",
            [state],
        )
        prefix = "insert into national.sites" if i else "create table national.sites as"
        db.execute(
            f"""{prefix}
         WITH roster AS (SELECT org_pac_id,adrs_id,list(distinct npi order by npi) as npis,{fields}
          FROM affiliations GROUP BY 1,2)
         SELECT org_pac_id||'-'||adrs_id as id,o.*,r.* exclude(org_pac_id,adrs_id,npis),
         count(distinct adr_ln_1) over(partition by org_pac_id,zip_code,npis)>1 roster_collision
         FROM offices o JOIN roster r USING(org_pac_id,adrs_id)""",
            [cfg["specialties"][t]["label"] for t in labels],
        )
        if i % 5 == 0:
            print(i + 1, len(regions), state, flush=True)
    count, distinct = db.execute(
        "select count(*),count(distinct id) from national.sites"
    ).fetchone()
    if count != distinct:
        raise ValueError("Ambiguous CMS group-location key across partitions")
    return count


def build(data):
    with connect(data, True) as original:
        sha = original.execute("select sha256 from snapshot").fetchone()[0]
        configs = original.execute(
            """select config_json from scoring_runs where source_sha256=?
        qualify row_number() over(partition by target order by created_utc desc,run_id)=1""",
            [sha],
        ).fetchall()
    if len(configs) != 3 or len({x[0] for x in configs}) != 1:
        raise ValueError(
            "Expected three current scenarios using the same account configuration"
        )
    cfg = json.loads(configs[0][0])
    meta, houston = read_snapshot(data, sha)
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        out = Path(tmp) / "national.duckdb"
        with duckdb.connect(
            str(Path(tmp) / "staging.duckdb"),
            config={"threads": 2, "memory_limit": "1300MB"},
        ) as db:
            db.execute("attach '" + str(out).replace("'", "''") + "' as national")
            project(db, houston.with_name("release.csv"), meta)
            print("Source verified", meta["source_rows"], flush=True)
            db.execute(
                r"""create table national.localities as
                select distinct upper(trim(state)) as state, upper(trim(regexp_replace(city,'\s+',' ','g'))) as city,
                left(trim(zip_code),5) as zip from raw where state is not null"""
            )
            count = offices(db, meta, cfg)
            db.execute(
                "create table national.release as select ? as metadata, ? as cfg",
                [json.dumps(meta), json.dumps(cfg)],
            )
            db.execute("detach national")
        from .scores import compute

        compute(data, out)
        os.replace(out, data / "national.duckdb")
    print(count, "offices", round(time.perf_counter() - start, 2), "seconds")


if __name__ == "__main__":
    build(DATA)
