"""Project a read-only analytical release into a local, searchable workspace."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3

from .. import geocode
from ..pipeline import connect
from ..report import rows
from ..source import now
from ..intelligence.engine import evaluate, brief

ROOT = Path(__file__).resolve().parents[2]


def log(db, action, entity, payload):
    db.execute(
        "INSERT INTO audit(created_at,action,entity,payload) VALUES(?,?,?,?)",
        (now(), action, entity, json.dumps(payload)),
    )


def site_id(r):
    return r["org_pac_id"] + "-" + r["adrs_id"]


class Workspace:
    def __init__(self, data, path):
        self.data = data
        self.path = path
        self.runs = {}
        self.facts = {}
        self.geo = {}
        self.seed = {}
        self.collisions = {}
        with connect(data, True) as d:
            self.source = json.loads(
                d.execute("SELECT metadata FROM snapshot").fetchone()[0]
            )
            self.sha = self.source["sha256"]
            for sid, other, number, size in d.execute(
                """
                WITH rosters AS (
                    SELECT org_pac_id, adrs_id, list(npi ORDER BY npi) AS roster
                    FROM office_clinicians GROUP BY ALL
                ), sites AS (
                    SELECT org_pac_id, adrs_id, adr_ln_1, zip_code, phone, roster
                    FROM offices JOIN rosters USING(org_pac_id, adrs_id)
                )
                SELECT a.org_pac_id || '-' || a.adrs_id,b.adr_ln_1,b.phone,len(a.roster)
                FROM sites a JOIN sites b USING(org_pac_id,zip_code,roster)
                WHERE a.adr_ln_1 <> b.adr_ln_1 ORDER BY 1,2
            """
            ).fetchall():
                self.collisions.setdefault(sid, []).append((other, number, size))
            for run in rows(
                d,
                """SELECT * FROM scoring_runs WHERE source_sha256=?
                    QUALIFY row_number() OVER (PARTITION BY target ORDER BY created_utc DESC,run_id)=1""",
                [self.sha],
            ):
                t = run["target"]
                cfg = json.loads(run["config_json"])
                self.runs[t] = (run["run_id"], cfg)
                for item in json.loads(run["evidence_json"]):
                    self.seed.setdefault(
                        (t, item["organization_id"] + "-" + item["address_id"]), []
                    ).append(item)
                for raw, fit, focused, expansion, eligible in d.execute(
                    "SELECT facts, commercial_fit,concentration_fit,expansion_fit,eligible FROM account_scores WHERE run_id=?",
                    [run["run_id"]],
                ).fetchall():
                    f = json.loads(raw)
                    self.facts[t, site_id(f)] = (f, fit, focused, expansion, eligible)
        if len(self.runs) != 3:
            raise RuntimeError(
                "Run make intelligence for the current CMS snapshot first"
            )
        if (data / "geocodes.sqlite").exists():
            with closing(geocode.cache(data / "geocodes.sqlite")) as g:
                self.geo = {
                    r["org"] + "-" + r["address_id"]: r
                    for r in geocode.locations(g, self.sha)
                }
        from ..markets.catalog import Catalog, HOME
        from ..markets.territory import initialize, project, Facts
        from ..markets import added

        index = data / "national.duckdb"
        self.catalog = (
            Catalog(index, self.sha, self.runs["orthopedic"][1])
            if index.exists()
            else None
        )
        # Scored runs, plus the added specialties when the national index can count them.
        self.models = dict(self.runs)
        if self.catalog:
            run, base = self.runs["orthopedic"]
            cfg = added.config_for(base)
            for t in cfg["specialties"].keys() - base["specialties"].keys():
                self.models[t] = (run, cfg)
        path.parent.mkdir(exist_ok=True, parents=True)
        with closing(self.open()) as db, db:
            if db.execute("PRAGMA user_version").fetchone()[0] < 1:
                db.executescript((ROOT / "migrations/001.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 2:
                db.executescript((ROOT / "migrations/002.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 3:
                db.executescript((ROOT / "migrations/003.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 4:
                db.executescript((ROOT / "migrations/004.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 5:
                db.executescript((ROOT / "migrations/005.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 6:
                db.executescript((ROOT / "migrations/006.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 7:
                db.executescript((ROOT / "migrations/007.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] < 8:
                db.executescript((ROOT / "migrations/008.sql").read_text())
            db.execute("BEGIN IMMEDIATE")
            initialize(self, db)
            history = {}
            for r in db.execute(
                "SELECT * FROM observations WHERE snapshot=? ORDER BY seq", [self.sha]
            ):
                history.setdefault(r["site_id"], []).extend(json.loads(r["payload"]))
            seen = set()
            batch = []
            for (t, sid), (f, fit, focused, expansion, eligible) in self.facts.items():
                account, _, _ = self.calculate(t, sid, history.get(sid, []))
                if account["commercial_fit"] != fit or account["eligible"] != eligible:
                    raise RuntimeError(
                        "Scoring model differs from snapshot. Run make intelligence."
                    )
                address = " ".join(filter(None, (f["adr_ln_1"], f["adr_ln_2"])))
                geo = self.geo.get(sid, {})
                if sid not in seen:
                    contents = " ".join(
                        filter(
                            None,
                            [
                                sid,
                                f["facility_name"],
                                address,
                                f["city"],
                                f["zip_code"],
                                f["phone"],
                                f["specialty_mix"],
                            ],
                        )
                    )
                    db.execute("INSERT INTO search VALUES (?,?)", (sid, contents))
                    seen.add(sid)
                batch.append(
                    (
                        sid,
                        t,
                        f["org_pac_id"],
                        f["facility_name"],
                        address,
                        f["phone"],
                        f["observed_clinicians"],
                        f["target_clinicians"],
                        account["target_share"],
                        f["houston_sites"],
                        fit,
                        account["confidence"],
                        account["coverage"],
                        account["readiness"],
                        account["next_action"],
                        int(eligible),
                        geo.get("status", "NOT_GEOCODED"),
                        geo.get("latitude"),
                        geo.get("longitude"),
                        f["group_rank"],
                        focused,
                        expansion,
                    )
                )
            db.executemany(
                "INSERT INTO projection VALUES (" + ",".join("?" * 22) + ")", batch
            )
            if extra := self.models.keys() - self.runs.keys():
                for r in self.catalog.sites(HOME):
                    if r["id"] in seen:
                        project(self, db, r, extra)

        self.facts = Facts(
            self.facts,
            self.catalog,
            next((v[1] for t, v in self.models.items() if t not in self.runs), None)
            or self.runs["orthopedic"][1],
        )

    def open(self):
        db = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def shared_phone(self, db, a):
        """Local evidence cannot depend on which other markets were opened."""
        if not a.get("phone"):
            return False
        if self.catalog:
            return self.catalog.query(
                "select count(*)>1 as shared from sites where phone=? and city=? and state=?",
                [a["phone"], a["city"], a["state"]],
            )[0]["shared"]
        return bool(
            db.execute(
                "SELECT count(distinct id)>1 FROM projection WHERE phone=?",
                [a["phone"]],
            ).fetchone()[0]
        )

    def history(self, db, sid):
        result = []
        for r in db.execute(
            "SELECT * FROM observations WHERE site_id=? AND snapshot=? ORDER BY seq",
            (sid, self.sha),
        ):
            result.extend(json.loads(r["payload"]))
        return result

    def calculate(self, t, sid, history, f=None):
        f = f or self.facts[t, sid][0]
        combined = [*self.seed.get((t, sid), []), *history]
        retired = {x["supersedes"] for x in combined if x["supersedes"]}
        current = [x for x in combined if x["evidence_id"] not in retired]
        # An external denial of the CMS identity is material. Feed it to the
        # existing conflict check without rewriting the source label or score.
        if any(
            e["evidence_type"] == "identity"
            and e["verification_status"] in ("negative", "conflicting")
            for e in current
        ):
            f = f | {"quality_flags": f["quality_flags"] + "|inconsistent_name"}
        account, parts = evaluate(f, current, self.models[t][1])
        for scenario in ("balanced", "concentration", "expansion"):
            item = parts[scenario]["expansion"]
            item["explanation"] = item["explanation"].replace(
                "Houston group sites", "group sites in this CMS postal city"
            )
        return account, parts, current

    def detail(self, db, t, sid):
        a, parts, current = self.calculate(t, sid, self.history(db, sid))
        guidance = []
        if "multiple_phones" in a["risks"]:
            guidance.append(
                "CMS lists multiple numbers. Establish which line serves this suite and separate scheduling, fax and department contacts. Keep the hold pending a reconciled source."
            )
        if a["telephone_status"] == "conflicting" and a["phone"]:
            guidance.append(
                "The public listing and CMS disagree. Confirm the operating entity and branch line before superseding any observation."
            )
        if a["group_count"] > 1:
            guidance.append(
                f'{a["group_count"]} CMS groups share the address ID. Check the suite and outpatient entrance independently.'
            )
        for other, number, size in self.collisions.get(sid, []):
            guidance.append(
                f'{other} ({number or "no unique number"}) shares all {size} observed clinicians and the ZIP. Retain separate IDs and verify the street number.'
            )
        a["review_guidance"] = guidance
        f = self.facts[t, sid][0]
        summary = (
            brief(a, parts, current, self.models[t][1], self.source)
            if a["eligible"]
            else None
        )
        if summary:
            summary["reasons_to_prioritize"][
                -1
            ] = f'{a["houston_sites"]} group locations in {a["city"]}, {a["state"]} (CMS postal city).'
        return dict(
            id=sid,
            run_id=self.models[t][0],
            account=a,
            components=parts,
            geo=self.geo.get(sid, {}),
            evidence=current,
            source=self.source,
            history=[
                dict(r)
                for r in db.execute(
                    "SELECT seq,created_at,payload,new_scores,previous_scores FROM observations WHERE snapshot=? AND site_id=? ORDER BY seq DESC",
                    [self.sha, sid],
                )
            ],
            brief=summary,
            branches=[
                dict(r)
                for r in db.execute(
                    "SELECT * FROM projection JOIN locality USING(id) WHERE org=? AND specialty=? AND city=? AND state=? ORDER BY fit DESC,id",
                    (f["org_pac_id"], t, f["city"], f["state"]),
                )
            ],
        )
