"""Real, read-only national integration fixtures and isolated local workspace caches."""
from pathlib import Path
from contextlib import closing
import pytest
from fastapi.testclient import TestClient
from fieldatlas.markets.catalog import Catalog, HOME
from fieldatlas.markets.report import comparison
from fieldatlas.markets.scores import settings
from fieldatlas.geocode import parse
from fieldatlas.research.match import address_agrees
from fieldatlas.research.extract import extract
from fieldatlas.workspace.api import create_app

DATA = Path("data")
BASE = "/api/v1/"
INDEX = DATA / "national.duckdb"


@pytest.fixture(scope="module")
def catalog():
    if not INDEX.exists():
        pytest.skip("make markets for the national integration fixture")
    c = Catalog(INDEX)
    yield c
    c.db.close()


def test_weights_and_priors():
    cfg = settings()
    assert cfg["weights"]["balanced"] == [30, 25, 20, 15, 10]
    assert all(sum(w) == 100 for w in cfg["weights"].values())


def test_geographic_checks():
    address = "123 Main St Suite 110, San Diego, CA 92101"
    a = dict(
        city="SAN DIEGO", state="CA", adr_ln_1="123 MAIN STREET", zip_code="921010000"
    )
    assert address_agrees(a, address)
    assert not address_agrees(a, address.replace("CA", "TX"))
    assert not address_agrees(a, address.replace("San Diego", "San Jose"))
    assert any(
        x["field"] == "address"
        for x in extract(
            "https://group.example", f"<address>{address}</address>".encode()
        )["facts"]
    )
    r = [
        "1",
        "",
        "Match",
        "Exact",
        "123 MAIN ST, SAN DIEGO, CA, 92101",
        "-117.12,32.71",
    ]
    assert parse(r, ("123 MAIN ST", "SAN DIEGO", "CA", "92101"))[0] == "MATCHED"
    assert parse(r, ("123 MAIN ST", "SAN DIEGO", "CA", "92102"))[0] == "INVALID"


def test_scope_keys_and_nyc(catalog):
    c = catalog
    assert (
        c.search("NYC")[0]["key"]
        == c.search("New York City")[0]["key"]
        == "city:3651000"
    )
    assert c.search("02108")[0]["key"] == "zip:02108"
    assert c.search("Brooklyn", "county")[0]["key"] == "county:36047"
    assert len({r["state"] for r in c.search("Springfield", "postal")}) > 1
    assert c.search("Seattle", "metro")
    boroughs = c.query(
        """select distinct b.key from membership a join membership b using(id)
        where a.key='city:3651000' and b.key like 'county:%'"""
    )
    assert {r["key"] for r in boroughs} == {
        "county:" + x for x in ("36005", "36047", "36061", "36081", "36085")
    }


def test_population_and_peer_ranking(catalog):
    c = catalog
    assert c.query("select sum(n) as n from audit")[0]["n"] == c.meta["source_rows"]
    assert not c.query("select id from sites group by id having count(*)>1")
    assert not c.query("select key,id from membership group by 1,2 having count(*)>1")
    top = c.rank(limit=20)["items"]
    assert len(top) == 20 and all(r["kind"] == "city" and r["area"] > 0 for r in top)
    assert [r["rank"] for r in top] == list(range(1, 21))
    assert len(comparison(c)) == 12
    for r in top:
        assert r["score"] == pytest.approx(sum(r["points"].values()), abs=0.01)
        assert r["density"] == pytest.approx(100 * r["eligible"] / r["area"])
    assert all(r["state"] == "CA" for r in c.rank(state="CA")["items"])
    assert c.rank("postal", keys=[HOME])["items"][0]["score"] is None
    assert c.rank(scenario="expansion", limit=20)["items"] != top
    assert c.rank(limit=20)["items"] == top


def test_lazy_projection_keeps_houston_and_lists(catalog, tmp_path, monkeypatch):
    from fieldatlas import geocode

    def deny(*args):
        raise AssertionError("Unexpected Census request")

    monkeypatch.setattr(geocode, "census", deny)
    path = tmp_path / "state.sqlite"
    with TestClient(create_app(DATA, path)) as client:

        def get(path):
            return client.get(BASE + path).json()

        before = get("accounts")
        assert (
            client.get(BASE + "markets?kind=state&key=city:5363000").status_code == 422
        )
        assert client.get(BASE + "accounts?market=postal:XX:UNKNOWN").status_code == 404
        key = "city:5363000"
        territory = get("map?specialty=all&market=" + key)
        assert territory["total"] == catalog.rank(keys=[key])["items"][0]["eligible"]
        assert all(r["state"] == "WA" for r in territory["items"])
        assert get("accounts") == before
        account = territory["items"][0]
        sid = account["id"]
        assert (
            get("accounts/" + sid + "?specialty=" + account["specialty"])["account"][
                "state"
            ]
            == "WA"
        )
        assert (
            client.post(
                BASE + "markets/geocode",
                json=dict(confirm=False, ids=[sid], market=key),
            ).status_code
            == 422
        )
        assert (
            client.post(
                BASE + "markets/geocode",
                json=dict(confirm=True, ids=[sid], market=HOME),
            ).status_code
            == 422
        )
        lid = client.post(BASE + "lists", json={"name": "Multiple states"}).json()["id"]
        assert (
            client.post(
                BASE + "lists/" + lid + "/accounts",
                json=dict(ids=[sid, before["items"][0]["id"]]),
            ).status_code
            == 200
        )
        assert all(
            r["state"] == "WA"
            for r in get("scenarios/compare?market=" + key)["rankings"]["baseline"]
        )
        assert get("verification/counts?market=" + key)["RESEARCH_REQUIRED"] > 0
        with closing(client.app.state.workspace.open()) as db:
            assert db.execute("select count(*) from research_jobs").fetchone()[0] == 0
    with TestClient(create_app(DATA, path)) as c:
        assert (
            c.get(BASE + "accounts?specialty=all&list_id=" + lid).json()["total"] == 2
        )
        assert c.get(BASE + "map?specialty=all&market=" + key).json() == territory


def test_repeatable_index_with_shared_and_ungrouped_rows(tmp_path):
    from fieldatlas.pipeline import ingest, connect
    from fieldatlas.intelligence.model import read_config
    from fieldatlas.intelligence.store import run
    from fieldatlas.markets.index import build
    from test_pipeline import row, save

    if not (DATA / "geography" / "place20.txt").exists():
        pytest.skip("make market-geography for pinned Census files")
    (tmp_path / "geography").symlink_to(
        (DATA / "geography").resolve(), target_is_directory=True
    )
    source = [row(i, 1, "AAA", zip_code="77001") for i in range(1, 4)]
    source += [
        row(i, 2, "BBB", city="Boston", state="MA", zip_code="02108")
        for i in range(4, 7)
    ]
    source += [
        source[-1],
        row(7, 3, "CCC", org_pac_id="", city="Seattle", state="WA", zip_code="98101"),
    ]
    ingest(tmp_path, save(tmp_path, source))
    cfg = read_config(Path("config/scoring.toml"))
    with connect(tmp_path) as db:
        for t in cfg["specialties"]:
            run(db, t, cfg, [])
    for _ in range(2):
        build(tmp_path)
        c = Catalog(tmp_path / "national.duckdb")
        try:
            assert c.query("select count(*) n from sites")[0]["n"] == 2
            assert (
                c.query("select n from audit where disposition='duplicate'")[0]["n"]
                == 1
            )
            assert c.search("98101")[0]["offices"] == 0
            boston = c.rank("zip", keys=["zip:02108"])["items"][0]
            assert boston["eligible"] == 1
            assert not c.rank(specialty="cardiology", kind="zip", keys=["zip:02108"])[
                "items"
            ][0]["score"]
        finally:
            c.db.close()
