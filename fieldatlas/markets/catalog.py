"""Read-only national catalogue. A request gets an independent DuckDB cursor."""
import json
import re
from contextlib import closing
from functools import lru_cache

import duckdb
from ..report import rows
from .scores import FACTORS, settings

HOME = "postal:TX:HOUSTON"
KINDS = ("state", "city", "postal", "county", "metro", "zip")


def normalize(value):
    value = " ".join(re.findall(r"[\w]+", value.lower()))
    if value in ("nyc", "new york city", "new york city ny", "nyc ny"):
        return "new york ny"
    return {
        "sf": "san francisco ca",
        "la ca": "los angeles ca",
        "washington dc": "washington dc",
    }.get(value, value)


class Catalog:
    def __init__(self, path, sha=None, config=None):
        self.path = path
        self.db = duckdb.connect(
            str(path), read_only=True, config={"threads": 2, "memory_limit": "512MB"}
        )
        metadata, cfg = self.db.execute("select metadata,cfg from release").fetchone()
        self.meta = json.loads(metadata)
        self.cfg = json.loads(cfg)
        self.conf = settings()
        if sha and (self.meta["sha256"] != sha or config != self.cfg):
            raise ValueError(
                "Rebuild markets for the current CMS snapshot and scoring model"
            )
        self.high, prior = self.db.execute("select * from threshold").fetchone()
        if prior != self.conf["prior_sites"]:
            raise ValueError("Recompute market scores after changing the prior")
        self.shapes = rows(self.db, "from boundaries order by state")

    def query(self, sql, args=()):
        with closing(self.db.cursor()) as c:
            return rows(c, sql, args)

    def search(self, q, kind=None, limit=25):
        term = normalize(q)
        return self.query(
            """WITH options AS (
         SELECT key,kind,label,state,offices,
           lower(regexp_replace(label,'[^[:alnum:]]+',' ','g')) AS text,
           lower(aliases) as alt FROM markets WHERE (? IS NULL OR kind=?))
         SELECT * EXCLUDE(text,alt) FROM options
         WHERE contains(text,?) OR contains(alt,?) OR lower(key)=?
         ORDER BY CASE WHEN lower(key)=? OR text=? OR alt=? THEN 0 WHEN starts_with(text,?) OR starts_with(alt,?) THEN 1 ELSE 2 END,
         CASE kind WHEN 'state' THEN 0 WHEN 'city' THEN 1 WHEN 'county' THEN 2 WHEN 'postal' THEN 3 ELSE 4 END,
         offices DESC,key LIMIT ?""",
            [
                kind,
                kind,
                term,
                term,
                q.lower(),
                q.lower(),
                term,
                term,
                term,
                term,
                limit,
            ],
        )

    def rank(
        self,
        kind="city",
        specialty="all",
        scenario="balanced",
        state=None,
        keys=(),
        limit=50,
        cursor=None,
    ):
        weights = self.conf["weights"][scenario]
        score = "+".join(f"n.{f}*{w}" for f, w in zip(FACTORS, weights))
        args = [specialty, kind]
        extra = ""
        if state:
            extra += " AND state=?"
            args.append(state)
        if keys:
            extra += " AND key IN (select unnest(?))"
            args.append(list(keys))
        run = (
            self.query if cursor is None else lambda sql, args: rows(cursor, sql, args)
        )
        result = run(
            f"""WITH base AS (
         SELECT g.* EXCLUDE(aliases),coalesce(m.eligible,0) eligible,coalesce(m.orgs,0) orgs,
          coalesce(m.high_count,0) high_count,coalesce(m.multi,0) multi,m.complete,
          n.* EXCLUDE(key,specialty),round({score},2) AS score
         FROM markets g LEFT JOIN measures m ON m.key=g.key AND m.specialty=?
         LEFT JOIN normalized n ON n.key=g.key AND m.specialty=n.specialty
         WHERE g.kind=?
        ), ranked AS (
         SELECT *,if(score is null,NULL,row_number() over(order by score desc,eligible desc,key)) AS rank
          FROM base)
         SELECT * FROM ranked WHERE true {extra} ORDER BY rank,eligible DESC,offices DESC,key LIMIT ?""",
            [*args, limit],
        )
        for r in result:
            r["points"] = (
                {k: round(r.pop(k) * w, 3) for k, w in zip(FACTORS, weights)}
                if r["score"] is not None
                else {}
            )
        return dict(
            items=result,
            weights=dict(zip(FACTORS, weights)),
            prior=self.conf["prior_sites"],
            high=self.high,
            release=self.meta["release"],
            source=self.meta["origin"],
        )

    @lru_cache(maxsize=1024)
    def site(self, sid):
        found = self.query("SELECT * FROM sites WHERE id=?", [sid])
        return found[0] if found else None

    def sites(self, key):
        return self.query(
            "SELECT s.* FROM sites s JOIN membership m USING(id) WHERE m.key=? ORDER BY s.id",
            [key],
        )
