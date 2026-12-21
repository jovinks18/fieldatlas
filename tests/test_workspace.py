"""Isolated geocoder and API checks. No write connection to production data."""
import csv
from datetime import date
import io
import json
from pathlib import Path
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from fieldatlas import geocode as geo
from fieldatlas.workspace.api import create_app
from fieldatlas.pipeline import connect, ingest
from fieldatlas.intelligence.model import read_config
from fieldatlas.intelligence.store import run
from test_pipeline import row, save


def test_geocoder_priority_cache_and_suite_identity(tmp_path):
    db = geo.cache(tmp_path / "cache")
    jobs = geo.sync(
        db,
        [
            row(site=s, adr_ln_1=a, source_sha256="hash", eligible=e)
            for s, a, e in [
                ("001", " 100 Example Rd. Ste 111", True),
                ("002", "100 EXAMPLE RD", False),
                ("003", "202 Other Rd", False),
                ("004", "", False),
            ]
        ],
    )
    sent = []

    def send(body):
        sent.append(body)
        return b'1,"input",Match,Exact,"100 EXAMPLE RD","-95.2,29.8",1,R\n'

    geo.process(db, jobs, tmp_path, send)
    geo.process(db, jobs, tmp_path, send)
    assert len(sent) == 2 and b"EXAMPLE" in sent[0] and b"111" not in sent[0]
    result = geo.locations(db, "hash")
    assert [r["status"] for r in result] == ["MATCHED"] * 3 + ["INVALID"]
    assert result[0]["address_id"] != result[1]["address_id"]
    assert result[0]["normalized"] == result[1]["normalized"]
    assert (tmp_path / result[0]["raw_ref"]).is_file()


@pytest.mark.parametrize(
    "row,status",
    [
        (["1", "", "No_Match"], "UNMATCHED"),
        (["1", "", "Tie"], "AMBIGUOUS"),
        (["1", "", "Match", "Exact", "", "nan,29.9"], "INVALID"),
        (["1", "", "Match", "Exact", "", "0,0"], "INVALID"),
        (["1", "", "Match", "Exact", "", "29,-95"], "INVALID"),
    ],
)
def test_never_map_unresolved(row, status):
    assert geo.parse(row)[:4] == (status, "", None, None)


def test_failure_retries(tmp_path):
    db = geo.cache(tmp_path / "cache")
    jobs = {("A", "B", "TX", "00000"): True}
    calls = []

    def bad(body):
        calls.append(1)
        return b"bad"

    geo.process(db, jobs, tmp_path, bad, lambda n: None)
    assert len(calls) == 3
    assert db.execute("SELECT status FROM buildings").fetchone()[0] == "PROVIDER_ERROR"
    geo.process(db, jobs, tmp_path, lambda body: b"1,addr,No_Match\n")
    assert db.execute("SELECT status FROM buildings").fetchone()[0] == "UNMATCHED"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("source")
    rs = [
        row(i, g, site, phone="0012345678", adr_ln_1=f"{g} Test Blvd", zip_code="77001")
        for g, site in [(1, "AAA"), (1, "BBB"), (2, "CCC"), (3, "DDD")]
        for i in range(1, 5)
    ]
    ingest(folder, save(folder, rs))
    with connect(folder) as d:
        cfg = read_config(Path("config/scoring.toml"))
        for t in cfg["specialties"]:
            run(d, t, cfg, [])
    return folder


@pytest.fixture
def client(data, tmp_path):
    with TestClient(create_app(data, tmp_path / "workspace.sqlite")) as c:
        yield c


P = "/api/v1/"
SID = "0000000001-AAA"
BASE = P + "accounts/" + SID


def test_dedup_filters_and_exports(client):
    get = client.get
    assert get(P + "summary?specialty=all&scope=all").json()["total"] == 4
    assert get(P + "verification?specialty=all&readiness=EXCLUDED").json()["total"] == 0
    assert get(P + "accounts?view=organizations").json()["total"] == 3
    assert get(P + "organizations/0000000001").json()["total"] == 2
    assert (
        get(P + "accounts?org=0000000001&q=Test&min_fit=80&max_observed=4").json()[
            "total"
        ]
        == 2
    )
    assert get(P + "accounts?min_coverage=90").json()["total"] == 0
    assert get(P + "accounts?max_confidence=60").json()["total"] == 0
    assert get(P + "accounts?bbox=-96,29,-95,30").json()["total"] == 0
    assert get(P + "map?mapped=true").json()["items"] == []
    rows = get(P + "accounts?sort=fit").json()["items"]
    assert [
        get(P + f"accounts?offset={i}&limit=1").json()["items"][0] for i in range(4)
    ] == rows
    assert rows[0]["id"] == SID
    result = get(P + "export.csv?q=Test&org=0000000001&limit=1")
    records = list(csv.DictReader(io.StringIO(result.text)))
    assert len(records) == 2 and records[0]["phone"] == "0012345678"
    assert get(P + "accounts?q=%27%20OR%20999999%3D999999").json()["total"] == 0
    assert get(BASE + "/scores").json()["account"]["confidence"] == 75
    assert get(BASE + "/brief").status_code == 200
    assert get(P + "scenarios/compare").json()["jaccard"] == 1


@pytest.mark.parametrize(
    "endpoint",
    [
        "accounts?sort=org%20DESC",
        "accounts?min_fit=110",
        "accounts?bbox=1,2,0,4",
        "accounts?limit=-1",
        "accounts?min_observed=5&max_observed=3",
        "accounts?specialty=unknown",
        "scenarios?specialty=all",
    ],
)
def test_invalid_queries(client, endpoint):
    assert client.get(P + endpoint).status_code == 422
    assert client.get(P + "accounts/missing").status_code == 404


def review(**checks):
    return {
        "source_url": "https://example.com/",
        "source_type": "Practice website",
        "notes": "Test-only source",
        "checks": checks,
        "checked_at": date.today().isoformat(),
        "revision": 0,
        "phone": "0012345678",
    }


def test_sales_order_before_pagination_and_filtered_counts(client):
    for sid, checks in [
        (SID, dict(identity="conflicting")),
        ("0000000001-BBB", dict(telephone="verified", public_address="verified")),
        ("0000000003-DDD", dict(telephone="verified", public_address="verified",
                               outpatient="verified", vendor_access="verified")),
    ]:
        assert client.post(P + f"accounts/{sid}/evidence", json=review(**checks)).is_success
    qs = "?sales=recommended&limit=1"
    def get(path):
        return client.get(P + path + qs).json()

    page = get("accounts")
    assert page["items"][0]["readiness"] == "VISIT_READY"
    expected = ["VISIT_READY", "CALL_FIRST", "RESEARCH_REQUIRED", "HOLD"]
    assert page["readiness_counts"] == dict.fromkeys(expected, 1)
    assert [r["readiness"] for r in get("map")["items"]] == expected
    export = client.get(P + "export.csv" + qs)
    assert [r["readiness"] for r in csv.DictReader(io.StringIO(export.text))] == expected
    assert get("accounts")["angles"] == {}
    qs += "&org=0000000001&view=organizations"
    assert get("accounts")["readiness_counts"] == {"CALL_FIRST": 1}
    qs += "&readiness=HOLD"
    assert get("accounts")["readiness_counts"] == {"HOLD": 1}
    qs += "&mapped=true"
    assert get("map")["readiness_counts"] == {}


def test_preview_and_audit(client, tmp_path, data):
    path = BASE + "/evidence"
    payload = review(telephone="verified", public_address="verified")
    preview = client.post(path + "/preview", json=payload).json()
    assert (
        preview["after"]["readiness"] == "CALL_FIRST"
        and preview["after"]["confidence"] == 100
    )
    assert client.get(path).json()["history"] == []
    assert client.post(path, json=payload | {"source_url": ""}).status_code == 422
    assert client.post(path, json=payload).json()["after"] == preview["after"]
    assert client.post(path, json=payload).status_code == 409
    payload = review(outpatient="verified", vendor_access="verified") | {"revision": 1}
    assert client.post(path, json=payload).json()["after"]["readiness"] == "VISIT_READY"
    payload = review(identity="conflicting") | {"revision": 2}
    assert client.post(path, json=payload).json()["after"]["readiness"] == "HOLD"
    assert client.get(P + "verification?readiness=HOLD").json()["total"] == 1
    assert len(client.get(path).json()["history"]) == 3
    with sqlite3.connect(tmp_path / "workspace.sqlite") as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM observations")
    with connect(data, True) as db:
        assert (
            db.execute("select count(*) from verification_evidence").fetchone()[0] == 0
        )
    with TestClient(create_app(data, tmp_path / "workspace.sqlite")) as reopened:
        assert reopened.get(BASE).json()["account"]["readiness"] == "HOLD"


def test_saved_list_persists(client, tmp_path, data):
    path = P + "lists"
    lid = client.post(path, json={"name": "Review"}).json()["id"]
    assert client.post(path, json={"name": "review"}).status_code == 409
    url = path + "/" + lid
    assert client.post(url + "/accounts", json={"ids": [SID, SID]}).status_code == 200
    assert client.patch(url, json={"name": "Renamed"}).status_code == 200
    with TestClient(create_app(data, tmp_path / "workspace.sqlite")) as reopened:
        item = reopened.get(path).json()[0]
        assert item["name"] == "Renamed" and item["size"] == 1
        assert reopened.get(P + "accounts?list_id=" + lid).json()["total"] == 1
        assert reopened.delete(url + "/accounts/" + SID).status_code == 200
        assert reopened.delete(url).status_code == 422
        assert reopened.delete(url + "?confirm=true").status_code == 200
        assert reopened.get(path).json() == []
