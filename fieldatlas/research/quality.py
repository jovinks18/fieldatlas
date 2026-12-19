"""Per-release measurements, conflict dossier and conservative Census recovery."""
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sys

from .. import geocode
from ..pipeline import connect
from ..source import now
from ..workspace.queries import Filters, query
from ..workspace.state import Workspace

DATA = Path(os.getenv("FIELDATLAS_DATA", "data"))
OUT = Path("outputs/research")


def workspace():
    return Workspace(
        DATA, Path(os.getenv("FIELDATLAS_STATE", DATA / "workspace.sqlite"))
    )


def measure(ws, db):
    sites = query(db, Filters(specialty="all"), True)["items"]
    accounts = [ws.detail(db, r["specialty"], r["id"])["account"] for r in sites]
    holds = []
    for a in accounts:
        if a["readiness"] != "HOLD":
            continue
        holds.append(
            {
                k: a[k]
                for k in (
                    "facility_name",
                    "adrs_id",
                    "org_pac_id",
                    "adr_ln_1",
                    "adr_ln_2",
                    "risks",
                    "reported_phones",
                    "source_urls",
                    "next_action",
                )
            }
        )
    return dict(
        snapshot=ws.sha,
        measured=now(),
        eligible=len(sites),
        organizations=len({r["org"] for r in sites}),
        mapped=sum(r["status"] == "MATCHED" for r in sites),
        external=sum(bool(a["evidence_ids"]) for a in accounts),
        address=sum(a["public_address_status"] == "verified" for a in accounts),
        telephone=sum(a["telephone_status"] == "verified" for a in accounts),
        mean_coverage=round(
            sum(a["coverage"] for a in accounts) / max(1, len(accounts)), 2
        ),
        queues=Counter(r["readiness"] for r in sites),
        holds=holds,
    )


def baseline(ws):
    OUT.mkdir(exist_ok=True, parents=True)
    path = OUT / f"baseline-{ws.sha}.json"
    if not path.exists():
        with closing(ws.open()) as db, path.open("x") as f:
            json.dump(measure(ws, db), f, indent=2)
    return json.loads(path.read_text())


EXPAND = {
    "CTR": "CENTER",
    "PKWY": "PARKWAY",
    "FWY": "FREEWAY",
    "DR": "DRIVE",
    "N": "NORTH",
    "W": "WEST",
    "RD": "ROAD",
    "BLVD": "BOULEVARD",
    "ST": "STREET",
}


def street(text):
    return " ".join(EXPAND.get(s, s) for s in re.findall("[A-Z0-9]+", text.upper()))


def variants(original):
    s, c, t, z = original.split(", ")
    # Let Census resolve ZIP from city/state or city from ZIP. Never drop a house number.
    return sorted(
        {
            (name, city, t, zip5)
            for name in (s, street(s))
            for city, zip5 in ((c, z), (c, ""), ("", z))
        }
        - {(s, c, t, z)}
    )


def consistent(original, hit):
    parts = hit["matched"].split(", ")
    s, c, t, z = original.split(", ")
    return (
        hit["status"] == "MATCHED"
        and len(parts) == 4
        and street(parts[0]) == street(s)
        and parts[1:] == [c, t, z]
        and hit["match_type"] == "Exact"
    )


def recover(ws):
    baseline(ws)
    with closing(geocode.cache(DATA / "geocodes.sqlite")) as g:
        missed = g.execute(
            """select distinct normalized from sites join buildings using(normalized)
                where snapshot=? and benchmark=? and eligible and status='UNMATCHED'""",
            [ws.sha, geocode.BENCHMARK],
        ).fetchall()
        jobs = {v: True for m in missed for v in variants(m[0])}
        geocode.process(g, jobs, DATA / "geocoder_raw")
        log = []
        for (original,) in missed:
            hits = [
                dict(
                    g.execute(
                        "select * from buildings where normalized=? and benchmark=?",
                        [", ".join(v), geocode.BENCHMARK],
                    ).fetchone()
                )
                for v in variants(original)
            ]
            ok = [h for h in hits if consistent(original, h)]
            accepted = (
                ok[0]
                if len({(h["latitude"], h["longitude"]) for h in ok}) == 1
                else None
            )
            with g:
                if accepted:
                    g.execute(
                        "INSERT OR IGNORE INTO recovered VALUES(?,?,?,?)",
                        [ws.sha, original, geocode.BENCHMARK, accepted["normalized"]],
                    )
            log.append(dict(original=original, accepted=accepted, attempts=hits))
            print(
                original,
                accepted and accepted["matched"],
                [h["matched"] or h["status"] for h in hits],
            )
        (OUT / "recovery.json").write_text(json.dumps(log, indent=2))


if __name__ == "__main__":
    ws = workspace()
    print(json.dumps(baseline(ws)))
    if "recover" in sys.argv:
        recover(ws)
    else:
        with closing(ws.open()) as db:
            current = measure(ws, db)
            print(json.dumps(current))
            (OUT / "current.json").write_text(json.dumps(current, indent=2))
