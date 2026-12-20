"""Building-level Census batch cache. Only public streets and ZIP5 leave this process."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from collections import Counter

import httpx

from .pipeline import connect
from .report import rows
from .source import normalize, now

BENCHMARK = "Public_AR_Current"
PROVIDER = "US Census Geocoder"
URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"


def building(row):
    street = normalize(row["adr_ln_1"] or "")
    if (
        street
        and not re.match(r"^\d", street)
        and re.match(r"^\d+ .+ ", row.get("adr_ln_2") or "")
    ):
        street = normalize(row["adr_ln_2"])
    street = re.sub(
        r"\s+(?:(?:STE|SUITE|UNIT|FLOOR|FL|BLDG)\.?\s+|#\s*)[\w-]+.*$", "", street
    )
    street = re.sub(r"[.,]", "", street)
    street = re.sub(r"\bFREEWAY\b", "FWY", street)
    street = re.sub(r"\b(FWY|ST|DR|RD|BLVD|PKWY|AVE) \d+[A-Z]?$", r"\1", street)
    zipcode = (row["zip_code"] or "")[:5]
    if not re.match(r"^\d+\w* .+", street) or not re.fullmatch(r"\d{5}", zipcode):
        return None
    return (street, normalize(row["city"]), normalize(row["state"]), zipcode)


def cache(path):
    db = sqlite3.connect(path, timeout=20)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS recovered (
      snapshot TEXT, normalized TEXT, benchmark TEXT, variant TEXT,
      PRIMARY KEY(snapshot, normalized, benchmark)
    );
    CREATE TABLE IF NOT EXISTS buildings (
      benchmark TEXT, normalized TEXT, status TEXT, matched TEXT, latitude REAL, longitude REAL,
      match_type TEXT, retrieved TEXT, raw_ref TEXT, provider TEXT, PRIMARY KEY(benchmark,normalized)
    );
    CREATE TABLE IF NOT EXISTS sites (
      snapshot TEXT, org TEXT, address_id TEXT, original TEXT, normalized TEXT, eligible INTEGER,
      PRIMARY KEY(snapshot,org,address_id)
    );
    """
    )
    return db


def parse(row, expected=None):
    flag = row[2].strip().lower()
    matched = row[4] if len(row) > 4 else ""
    typ = row[3] if len(row) > 3 else ""
    if flag == "match":
        try:
            lon, lat = map(float, row[5].split(","))
            if not (
                (-180 <= lon <= -64 and 17 <= lat <= 72)
                or (144 <= lon <= 180 and 12 <= lat <= 72)
                or (-172 <= lon <= -168 and -16 <= lat <= -10)
            ):
                raise ValueError("Outside US or territory bounds")
            if expected:
                state, zipcode = expected[-2:]
                if (
                    state == "TX"
                    and expected[1] == "HOUSTON"
                    and not (-96.5 <= lon <= -94.5 and 28.8 <= lat <= 30.6)
                ):
                    raise ValueError("Outside Houston")
                codes = re.findall(r",\s*([A-Z]{2})[, ]+([0-9]{5})", matched.upper())
                if codes and (state, zipcode) not in codes:
                    raise ValueError("Address mismatch")
            return ("MATCHED", matched, lat, lon, typ)
        except (IndexError, ValueError):
            flag = "invalid"
    status = {
        "tie": "AMBIGUOUS",
        "no_match": "UNMATCHED",
        "no match": "UNMATCHED",
        "invalid": "INVALID",
    }.get(flag, "PROVIDER_ERROR")
    return status, matched, None, None, typ


def census(body):
    r = httpx.post(
        URL,
        files={"addressFile": ("addresses.csv", body, "text/csv")},
        data={"benchmark": BENCHMARK},
        timeout=180,
        follow_redirects=True,
    )
    r.raise_for_status()
    return r.content


def process(db, jobs, raw, send=census, pause=time.sleep):
    done = {
        x[0]
        for x in db.execute(
            "SELECT normalized FROM buildings WHERE benchmark=? AND status!='PROVIDER_ERROR'",
            [BENCHMARK],
        )
    }
    todo = {b for b in jobs if b and ", ".join(b) not in done}
    raw.mkdir(parents=True, exist_ok=True)
    for priority in (True, False):
        group = sorted(b for b in todo if bool(jobs[b]) == priority)
        for i in range(0, len(group), 500):
            pending = {str(j): b for j, b in enumerate(group[i : i + 500], 1)}
            print(
                "Eligible" if priority else "Remaining",
                len(pending),
                "unique streets",
                flush=True,
            )
            for attempt in range(3):
                if not pending:
                    break
                if attempt:
                    pause(2**attempt)
                stream = io.StringIO()
                csv.writer(stream).writerows((k, *b) for k, b in pending.items())
                try:
                    data = send(stream.getvalue().encode())
                    ref = hashlib.sha256(data).hexdigest() + ".csv"
                    (raw / ref).write_bytes(data)
                    parsed = {}
                    for r in csv.reader(
                        io.StringIO(data.decode("utf-8-sig")), strict=True
                    ):
                        if len(r) < 3 or r[0] not in pending or r[0] in parsed:
                            raise ValueError("Unexpected Census batch response")
                        parsed[r[0]] = parse(r, pending[r[0]])
                except (httpx.HTTPError, ValueError, csv.Error) as e:
                    print("Census request failed", str(e), flush=True)
                    parsed, ref = {}, None
                with db:
                    for k, b in list(pending.items()):
                        result = parsed.get(k, ("PROVIDER_ERROR", "", None, None, ""))
                        db.execute(
                            "INSERT OR REPLACE INTO buildings VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (BENCHMARK, ", ".join(b), *result, now(), ref, PROVIDER),
                        )
                        if result[0] != "PROVIDER_ERROR":
                            del pending[k]


def sync(db, sites):
    jobs = {}
    with db:
        for r in sites:
            b = building(r)
            original = ", ".join(
                filter(
                    None,
                    (
                        r[k]
                        for k in ("adr_ln_1", "adr_ln_2", "city", "state", "zip_code")
                    ),
                )
            )
            db.execute(
                "INSERT OR REPLACE INTO sites VALUES (?,?,?,?,?,?)",
                (
                    r["source_sha256"],
                    r["org_pac_id"],
                    r["adrs_id"],
                    original,
                    ", ".join(b) if b else None,
                    r["eligible"],
                ),
            )
            if b:
                jobs[b] = bool(jobs.get(b) or r["eligible"])
    return jobs


def locations(db, snapshot):
    return [
        dict(r)
        for r in db.execute(
            """SELECT s.*, CASE WHEN s.normalized IS NULL THEN 'INVALID'
       ELSE coalesce(b.status,'PROVIDER_ERROR') END status, b.matched,b.latitude,b.longitude,
       b.match_type,b.provider,b.benchmark,b.retrieved,b.raw_ref
       FROM sites s LEFT JOIN recovered r ON r.snapshot=s.snapshot AND r.normalized=s.normalized AND r.benchmark=?
       LEFT JOIN buildings b ON coalesce(r.variant,s.normalized)=b.normalized AND b.benchmark=?
       WHERE s.snapshot=? ORDER BY org,address_id""",
            [BENCHMARK, BENCHMARK, snapshot],
        )
    ]


def main():
    data = Path(os.getenv("FIELDATLAS_DATA", "data"))
    with connect(data, True) as analytical:
        sites = rows(
            analytical,
            """SELECT o.*, EXISTS(SELECT 1 FROM account_scores a
            JOIN scoring_runs s USING(run_id) WHERE a.org_pac_id=o.org_pac_id AND a.adrs_id=o.adrs_id
            AND s.source_sha256=o.source_sha256 AND a.eligible
            AND s.run_id IN (SELECT run_id FROM scoring_runs WHERE source_sha256=o.source_sha256
            QUALIFY row_number() OVER(PARTITION BY target ORDER BY created_utc DESC)=1)) eligible
            FROM offices o""",
        )
    db = cache(data / "geocodes.sqlite")
    jobs = sync(db, sites)
    if "audit" not in sys.argv:
        process(db, jobs, data / "geocoder_raw")
    result = locations(db, sites[0]["source_sha256"])
    out = Path("outputs/geocoding")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "locations.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=result[0])
        w.writeheader()
        w.writerows(result)
    lines = [
        "# Houston geocoding coverage",
        "",
        f"{PROVIDER} · {BENCHMARK} · {now()}",
        "",
        f"Snapshot {result[0]['snapshot']}",
        "",
        f"{len(jobs)} unique usable streets, including {sum(jobs.values())} eligible streets.",
        "",
        "| Cohort | Locations | Matched | Ambiguous | Unmatched | Invalid | Provider error | Coverage |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, subset in [
        ("All", result),
        ("Eligible", [r for r in result if r["eligible"]]),
    ]:
        c = Counter(r["status"] for r in subset)
        lines.append(
            f"| {name} | {len(subset)} | {c['MATCHED']} | {c['AMBIGUOUS']} | {c['UNMATCHED']} | "
            f"{c['INVALID']} | {c['PROVIDER_ERROR']} | {c['MATCHED']/max(1,len(subset)):.1%} |"
        )
    lines += [
        "",
        "Only matched coordinates appear on the map. Census coordinates are interpolated street estimates. "
        "They cannot confirm an office, entrance, suite, vendor policy or readiness. See [location records](locations.csv).",
    ]
    (out / "coverage.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
