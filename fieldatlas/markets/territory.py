"""Scope existing workspace projections without duplicating decisions or offices."""
from contextlib import closing
import json
from threading import Lock
from fastapi import HTTPException
from .catalog import HOME
from ..intelligence.engine import evaluate
from .. import geocode

PREPARE = Lock()
GEOCODE = Lock()


def fact(row, t, cfg):
    return dict(
        row,
        target=t,
        target_label=cfg["specialties"][t]["label"],
        target_clinicians=row[t],
        group_rank=None,
        decision="market baseline computed at query time",
    )


class Facts(dict):
    """Legacy facts keep their original snapshots. Other details load by stable CMS key."""

    def __init__(self, legacy, catalog):
        super().__init__(legacy)
        self.catalog = catalog

    def __contains__(self, key):
        if super().__contains__(key):
            return True
        t, sid = key
        return bool(
            self.catalog
            and t in self.catalog.cfg["specialties"]
            and self.catalog.site(sid)
        )

    def __missing__(self, key):
        if key not in self:
            raise KeyError(key)
        t, sid = key
        row = fact(self.catalog.site(sid), t, self.catalog.cfg)
        a = evaluate(row, [], self.catalog.cfg)[0]
        return (
            row,
            a["commercial_fit"],
            a["concentration_fit"],
            a["expansion_fit"],
            a["eligible"],
        )


def initialize(ws, db):
    version = json.dumps(
        [
            ws.sha,
            sorted(v[0] for v in ws.runs.values()),
            ws.catalog.path.stat().st_mtime_ns if ws.catalog else None,
        ]
    )
    old = db.execute(
        "SELECT value FROM preferences WHERE name='territory-version'"
    ).fetchone()
    if not old or old[0] != version:
        for table in (
            "projection",
            "search",
            "territory_sites",
            "prepared",
            "locality",
        ):
            db.execute("DELETE FROM " + table)
        db.execute(
            "INSERT OR REPLACE INTO preferences VALUES('territory-version',?)",
            [version],
        )
    else:
        for table in ("projection", "search"):
            db.execute(
                f"DELETE FROM {table} WHERE id IN (SELECT id FROM territory_sites WHERE market=?)",
                [HOME],
            )
    local = {
        sid: (f["city"], f["state"], f["zip_code"])
        for (_, sid), (f, *_) in ws.facts.items()
    }
    db.executemany(
        "INSERT OR IGNORE INTO territory_sites VALUES(?,?)", [(HOME, k) for k in local]
    )
    db.executemany(
        "INSERT OR REPLACE INTO locality VALUES(?,?,?,?)",
        [(k, *v) for k, v in local.items()],
    )
    db.execute("INSERT OR IGNORE INTO prepared VALUES(?)", [HOME])


def prepare(ws, db, key):
    def ready():
        return db.execute("SELECT 1 FROM prepared WHERE market=?", [key]).fetchone()

    if ready():
        return
    with PREPARE:
        if ready():
            return
        c = ws.catalog
        if not c or not c.query("select 1 from markets where key=?", [key]):
            raise HTTPException(404, "Unknown market or missing index")
        sites = c.sites(key)
        # Cache once per CMS site even when multiple postal and Census scopes overlap.
        with db:
            db.execute("BEGIN IMMEDIATE")
            if ready():
                return
            db.executemany(
                "INSERT INTO territory_sites VALUES(?,?)",
                ((key, r["id"]) for r in sites),
            )
            known = {
                r[0]
                for r in db.execute(
                    "SELECT id FROM territory_sites JOIN locality USING(id) WHERE market=?",
                    [key],
                )
            }
            for r in sites:
                sid = r["id"]
                if sid in known:
                    continue
                db.execute(
                    "INSERT INTO locality VALUES(?,?,?,?)",
                    [sid, r["city"], r["state"], r["zip_code"]],
                )
                addr = " ".join(filter(None, [r["adr_ln_1"], r["adr_ln_2"]]))
                content = " ".join(
                    filter(
                        None,
                        [
                            sid,
                            r["facility_name"],
                            addr,
                            r["city"],
                            r["state"],
                            r["zip_code"],
                            r["phone"],
                            r["specialty_mix"],
                        ],
                    )
                )
                db.execute("INSERT INTO search VALUES(?,?)", [sid, content])
                geo = ws.geo.get(sid, {})
                history = ws.history(db, sid)
                for t in ws.runs:
                    f = fact(r, t, c.cfg)
                    a = ws.calculate(t, sid, history, f)[0]
                    db.execute(
                        "INSERT INTO projection VALUES(" + ",".join("?" * 22) + ")",
                        (
                            sid,
                            t,
                            r["org_pac_id"],
                            r["facility_name"],
                            addr,
                            r["phone"],
                            r["observed_clinicians"],
                            r[t],
                            a["target_share"],
                            r["houston_sites"],
                            a["commercial_fit"],
                            a["confidence"],
                            a["coverage"],
                            a["readiness"],
                            a["next_action"],
                            int(a["eligible"]),
                            geo.get("status", "NOT_GEOCODED"),
                            geo.get("latitude"),
                            geo.get("longitude"),
                            None,
                            a["concentration_fit"],
                            a["expansion_fit"],
                        ),
                    )
            db.execute("INSERT INTO prepared VALUES(?)", [key])


def locate(ws, key, ids):
    with GEOCODE, closing(ws.open()) as db:
        prepare(ws, db, key)
        ids = set(ids)
        allowed = {
            r[0]
            for r in db.execute("SELECT id FROM territory_sites WHERE market=?", [key])
        }
        if not ids <= allowed:
            raise HTTPException(422, "Locations outside this market")
        with closing(geocode.cache(ws.data / "geocodes.sqlite")) as cache:
            records = []
            for sid in ids:
                eligible = db.execute(
                    "SELECT max(eligible) FROM projection WHERE id=?", [sid]
                ).fetchone()[0]
                records.append(dict(ws.facts["orthopedic", sid][0], eligible=eligible))
            jobs = geocode.sync(cache, records)
            geocode.process(cache, jobs, ws.data / "geocoder_raw", send=geocode.census)
            result = {
                r["org"] + "-" + r["address_id"]: r
                for r in geocode.locations(cache, ws.sha)
            }
        with db:
            for sid in ids:
                r = result[sid]
                db.execute(
                    "UPDATE projection SET status=?,lat=?,lon=? WHERE id=?",
                    [r["status"], r["latitude"], r["longitude"], sid],
                )
                ws.geo[sid] = r
        return dict(
            requested=len(ids),
            mapped=sum(result[sid]["status"] == "MATCHED" for sid in ids),
        )
