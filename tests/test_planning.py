"""Offline optimization, national allocation and real local graph integration."""
from itertools import permutations
from pathlib import Path
from random import Random
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from fieldatlas.markets.catalog import Catalog, HOME
from fieldatlas.markets.expansion import Expansion, allocate, reconcile, universe, CITY
from fieldatlas.planning.api import check_sites
from fieldatlas.planning.optimizer import Day, Schedule, advance
from fieldatlas.planning.provider import Roads, RoadError, validate
from fieldatlas.workspace.api import create_app


def day(n=3, **options):
    visits = [dict(id=str(i), specialty="all", duration=15) for i in range(n)]
    return Day(
        **(
            dict(
                visits=visits,
                origin=(30, -95),
                destination=(30, -96),
                breaks=[(600, 630)],
            )
            | options
        )
    )


def test_exact_against_permutations_with_directed_legs_and_windows():
    rng = Random(7)
    for _ in range(12):
        d = day(6)
        d.visits[0].window = (550, 610)
        d.visits[3].window = (665, 780)
        matrix = [[(rng.randrange(60, 2100), 1) for _ in range(8)] for _ in range(8)]
        schedule = Schedule(d, matrix)
        results = map(schedule.evaluate, permutations(schedule.stops))
        expected = min(
            ((x["drive"], x["finish"]) for x in results if x["feasible"]), default=None
        )
        actual = schedule.optimize()
        assert actual["feasible"] == (expected is not None)
        if expected:
            assert (actual["drive"], actual["finish"]) == expected
            assert {x["id"] for x in actual["stops"]} == {v.id for v in d.visits}


def test_breaks_cover_travel_waits_and_service():
    assert advance(0, 90, [(90, 110)]) == 90
    assert advance(50, 80, [(90, 110), (170, 200)]) == 280
    d = day(1)
    d.visits[0].window = (595, 650)
    s = Schedule(d, [[[600, 2]] * 3] * 3)
    assert s.optimize()["stops"][0]["start"] == 630 * 60
    d.visits[0].window = (595, 640)
    assert not s.optimize()["feasible"]


@pytest.mark.parametrize(
    "opts",
    [
        dict(maximum=2),
        dict(hours=(1050, 300)),
        dict(mode="confirmed", attested=True),
        dict(breaks=[(600, 650), (630, 665)]),
        dict(visits=[dict(id="a", specialty="all")] * 2),
    ],
)
def test_reject_invalid_days(opts):
    with pytest.raises(ValidationError):
        day(**opts)


def test_readiness_gate_and_missing_coverage(tmp_path):
    site = dict(eligible=True, status="MATCHED", lat=30, lon=-95, readiness="HOLD")
    check_sites([site], "simulation")
    with pytest.raises(HTTPException):
        check_sites([site], "confirmed")
    check_sites([site | dict(readiness="VISIT_READY")], "confirmed")
    for patch in [
        dict(status="INVALID"),
        dict(eligible=False),
        dict(readiness="EXCLUDED"),
    ]:
        with pytest.raises(HTTPException):
            check_sites([site | patch], "simulation")
    with pytest.raises(RoadError):
        Roads(tmp_path)
    with pytest.raises(RoadError):
        validate([[[None, None]]], 1)


@pytest.fixture(scope="module")
def catalog():
    path = Path("data/national.duckdb")
    if not path.exists():
        pytest.skip("Requires national index")
    c = Catalog(path)
    yield c
    c.db.close()


def test_reconciliation_and_overlap(catalog):
    c = catalog
    r = reconcile(c)
    assert r["postal"] == r["shared"] + len(r["postal_only"])
    assert r["city"] == r["shared"] + len(r["city_only"])
    assert not ({s["id"] for s in r["postal_only"]} & {s["id"] for s in r["city_only"]})
    for k, v in [(HOME, "postal"), (CITY, "city")]:
        assert (
            r[v]
            == c.query(
                "select eligible from measures where key=? and specialty='all'", [k]
            )[0]["eligible"]
        )
    p = allocate(c, Expansion(existing=[HOME, CITY, HOME]))
    assert p["existing_sites"] == r["postal"] + len(r["city_only"])
    metros = [m for item in p["items"] for m in item["metros"]]
    assert len(metros) == len(set(metros))
    assert not set(metros) & {"metro:26420"}
    assert p["new_orgs"] == sum(m["new_orgs"] for m in p["items"])
    assert p["new_sites"] == sum(m["eligible"] for m in p["items"])


def test_subset_rescores_union_and_regional_preference(catalog):
    c = catalog
    plan = Expansion(
        specialties=["cardiology", "orthopedic"],
        strategy="regional",
        states=["TX", "CA"],
        minimum=10,
    )
    p = allocate(c, plan)
    assert p["items"][0]["state"] == "TX"
    ids = {i for i, t, _ in universe(c)[0] if t in plan.specialties}
    for m in p["items"]:
        assert m["state"] in plan.states
        assert m["eligible"] == len(
            ids.intersection(s["id"] for s in c.sites(m["key"]))
        )
    assert (
        allocate(c, Expansion(existing=["state:TX"], states=["TX"]))["unassigned"] == 7
    )


@pytest.mark.skipif(
    not Path("data/roads/manifest.json").exists(), reason="Requires local OSM graph"
)
def test_real_simulation_and_forged_confirmation(tmp_path):
    with TestClient(create_app(Path("data"), tmp_path / "planning.sqlite")) as client:
        sites = client.get("/api/v1/accounts?mapped=true&limit=4").json()["items"]
        visits = [
            dict(id=s["id"], specialty=s["specialty"], window=[540, 1020])
            for s in sites
        ]
        point = [sites[0]["lat"], sites[0]["lon"]]
        request = dict(origin=point, destination=point, visits=visits)
        url = "/api/v1/planning/route"
        assert (
            client.post(
                url, json=dict(request, mode="confirmed", attested=True)
            ).status_code
            == 409
        )
        r = client.post(url, json=request)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == "simulation"
        assert len(data["lines"]) == 5
        assert max(map(len, data["lines"])) > 10
        assert data["methods"]["optimized"]["drive"] > 0
        assert client.post(url, json=request).json() == data
        assert (
            client.get("/api/v1/accounts?mapped=true&limit=4").json()["items"] == sites
        )
