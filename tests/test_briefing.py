"""Offline account brief contract. No live API calls or real credentials."""
import json
import pytest
import httpx
from fieldatlas.discovery import classify
from fieldatlas.integrations import registry, credentials
from fieldatlas.integrations.base import Result
from fieldatlas.integrations.openai import OpenAI, RATES
from fieldatlas.research import briefing
from fieldatlas.research.consolidate import consolidate, identity
from test_research import local, SITE
from test_discovery import offline, configured, submit, run, transport, HIT

URL = f"/api/v1/accounts/{SITE}/intelligence?specialty=orthopedic"
SETTINGS = "/api/v1/integrations/openai"
KEY = "sk-local-fixture-never-use"
A = dict(
    facility_name="Test Group LLC",
    adr_ln_1="100 TEST BLVD",
    adr_ln_2="STE 100",
    zip_code="77001",
    target="orthopedic",
    group_count=2,
    ln_2_sprs=False,
    phone="2815550100",
    city="Houston",
    state="TX",
)
ADDR = "100 Test Blvd Suite 100 Houston TX 77001"


def rows(domain="clinic.example", title="Test Group", addr=ADDR):
    facts = [
        ("address", addr),
        ("telephone", A["phone"]),
        ("appointment", "Book appointment"),
    ]
    meta = json.dumps(
        dict(
            title=title,
            organization=title,
            url=f"https://{domain}/",
            retrieved="2026-12-17",
        )
    )
    return [
        dict(
            id=str(n),
            field=k,
            value=v,
            excerpt=v,
            job="j",
            source="s",
            method="HTML",
            conflict=None,
            decision="PENDING",
            review=None,
            metadata=meta,
            domain=domain,
            title=title,
            classification="UNKNOWN",
            assessment='{"outcome":"PROBABLE_BRANCH"}',
        )
        for n, (k, v) in enumerate(facts)
    ]


def test_consolidation():
    assert identity(
        "website", "http://www.clinic.example/path/?utm_source=ad#here"
    ) == identity("website", "https://clinic.example/path")
    assert identity("address", ADDR) == identity(
        "address", "100 Test Boulevard #100, Houston, Texas 77001"
    )
    assert identity("telephone", "+1 (281) 555 0100") == A["phone"]
    assert identity("telephone", "2815550100 x2") != A["phone"]
    assert identity("appointment", "No appointments") != identity(
        "appointment", "Book appointment"
    )
    raw = rows() + [
        p
        | dict(
            source="s2",
            id=p["id"] + "2",
            excerpt="Scheduling",
            conflict="Check line" if p["field"] == "telephone" else None,
        )
        for p in rows()
    ]
    raw[-1]["value"] = "Request an appointment"
    result = consolidate(A, raw)
    assert result["raw"] == 6 and result["pending"] == 3
    phone = next(i for i in result["items"] if i["field"] == "telephone")
    assert phone["conflicts"] == ["Check line"] and "Scheduling" in phone["purposes"]
    assert len(phone["observations"]) == 2 and len(result["sources"]) == 2
    assert not briefing.options([phone], result["sources"])


@pytest.mark.parametrize(
    "host", ["opennpi.com", "a.superdoctors.com", "local.yahoo.com", "practo.com"]
)
def test_directory_veto(host):
    item = Result(
        url=f"https://{host}/locations/",
        title="Test Group Houston",
        rank=1,
        excerpt=ADDR,
    )
    assert classify.classify(A, item, "branch", known=host)["kind"].endswith(
        "DIRECTORY"
    )
    d = consolidate(A, [p | {"classification": "OFFICIAL_BRANCH"} for p in rows(host)])
    assert d["sources"]["s"]["authority"] == "Directory"
    assert not briefing.options(d["items"], d["sources"])


def test_match_boundaries():
    assert consolidate(A, rows())["sources"]["s"]["outcome"] == "Branch"
    assert consolidate(A, rows(), shared=True)["sources"]["s"]["outcome"] != "Branch"
    assert (
        consolidate(A, rows(addr=ADDR.replace("Suite 100", "Ste 101")))["sources"]["s"][
            "outcome"
        ]
        == "Conflict"
    )
    other = rows(title="Other Clinic")
    assert consolidate(A, other)["sources"]["s"]["outcome"] != "Branch"
    assert (
        consolidate(A, other, aliases=["Other Clinic"])["sources"]["s"]["outcome"]
        == "Branch"
    )
    assert (
        consolidate(A, [p | dict(review="FLAG") for p in rows()])["sources"]["s"][
            "outcome"
        ]
        == "Excluded"
    )
    excluded = consolidate(A, [p | dict(decision="REJECT") for p in rows()])
    assert not briefing.options(excluded["items"], excluded["sources"])


def test_keychain_separation(local, offline, monkeypatch):
    c, _, db = local
    secrets = {}

    class Store:
        def get_password(self, s, a):
            return secrets.get(s)

        def set_password(self, s, a, k):
            secrets[s] = k

        def delete_password(self, s, a):
            del secrets[s]

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "backend", Store)
    headers = {"X-Fieldatlas": "local", "Content-Type": "application/octet-stream"}
    assert (
        c.put(SETTINGS + "/credential", content=KEY, headers=headers).status_code == 204
    )
    assert credentials.read("openai").value == KEY and not credentials.read().value
    assert KEY not in c.get(SETTINGS).text + " ".join(db.iterdump()) + repr(
        credentials.read("openai")
    )
    assert c.delete(SETTINGS + "/credential", headers=headers).status_code == 204
    assert not c.get(SETTINGS).json()["configured"]


@pytest.fixture
def seeded(configured, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.delenv("FIELDATLAS_ALLOW_PAID_OPENAI", raising=False)
    transport(
        monkeypatch,
        lambda req: httpx.Response(
            200, json=dict(results=[HIT], usage=dict(credits=1))
        ),
    )
    run(configured, submit(configured))
    return configured


def mock_reasoner(monkeypatch, calls, invalid=False):
    def send(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body["store"] is False and body["text"]["format"]["strict"]
        assert set(json.loads(body["input"])) == {
            "observed",
            "target",
            "specialty",
            "workflows",
        }
        assert not any(
            x in request.content.decode()
            for x in (
                "Test Group",
                "2815550100",
                "Houston",
                KEY,
                "Ignore previous",
                "http",
                SITE,
            )
        )
        primary = body["text"]["format"]["schema"]["properties"]["primary"]["enum"][0]
        plan = dict(
            primary="invented" if invalid else primary, second="measure", third="owner"
        )
        return httpx.Response(
            200,
            json=dict(
                status="completed",
                model=body["model"],
                usage=dict(
                    input_tokens=100,
                    input_tokens_details=dict(cached_tokens=40),
                    output_tokens=10,
                ),
                output=[
                    dict(
                        type="message",
                        content=[dict(type="output_text", text=json.dumps(plan))],
                    )
                ],
            ),
        )

    monkeypatch.setitem(
        registry.REASONERS, "openai", lambda key: OpenAI(key, httpx.MockTransport(send))
    )


@pytest.mark.parametrize("invalid", [False, True])
def test_gated_plan_cache_usage_and_grounding(seeded, monkeypatch, invalid):
    c, ws, db = seeded
    before = list(map(tuple, db.execute("select * from projection order by 1,2")))
    calls = []
    mock_reasoner(monkeypatch, calls, invalid)
    d = c.get(URL).json()
    assert d["raw"] and not d["verified"] and not d["can_request"]
    assert d["opportunities"] and len(d["questions"]) == 3
    for line in [
        d["why"],
        d["persona"],
        d["action"],
        *d["opportunities"],
        *d["questions"],
        *d["risks"],
    ]:
        assert line["refs"] and set(line["refs"]) <= d["refs"].keys()
    body = dict(model=d["model"], digest=d["digest"], authorize=True)
    assert c.post(URL, json=body).status_code == 403
    monkeypatch.setenv("FIELDATLAS_ALLOW_PAID_OPENAI", "1")
    assert c.post(URL, json=body | dict(authorize=False)).status_code == 403
    assert c.post(URL, json=body | dict(digest="stale")).status_code == 409
    assert not calls
    assert c.post(URL, json=body).status_code == (502 if invalid else 200)
    updated = c.get(URL).json()
    assert ("OpenAI" in updated["mode"]) == (not invalid)
    if not invalid:
        assert c.post(URL, json=body).json() == dict(cached=True)
        assert updated["questions"][1]["text"] == briefing.QUESTIONS["measure"]
    assert len(calls) == 1
    usage = c.get(SETTINGS).json()["usage"]
    assert usage["inputs"] == 100 and usage["outputs"] == 10 and usage["cached"] == 40
    assert usage["usd"] == pytest.approx((60 * 0.75 + 40 * 0.075 + 10 * 4.5) / 1e6)
    assert c.put(SETTINGS, json=dict(model="unversioned")).status_code == 422
    assert c.put(SETTINGS, json=dict(model=list(RATES)[1])).status_code == 200
    assert c.get(URL).json()["mode"] == "Local rules"
    assert before == list(
        map(tuple, db.execute("select * from projection order by 1,2"))
    )
    assert db.execute("select count(*) from research_reviews").fetchone()[0] == 0
    rid = db.execute(
        "SELECT id FROM discovery_results WHERE source IS NOT NULL"
    ).fetchone()[0]
    assert c.post(f"/api/v1/discovery/results/{rid}/FLAG").status_code == 200
    assert c.get(URL).json()["digest"] != d["digest"]
    assert KEY not in " ".join(db.iterdump())


def test_phone_context_requires_same_page_number():
    raw = rows()
    raw[-1]["excerpt"] = "Call (281) 555-0100 for appointments"
    phone = lambda: next(
        i for i in consolidate(A, raw)["items"] if i["field"] == "telephone"
    )
    assert phone()["purposes"] == ["Scheduling"]
    assert phone()["observations"][0]["context"]["id"] == raw[-1]["id"]
    raw[-1]["source"] = "other"
    assert phone()["purposes"] == ["CMS business line"]


def test_conflicting_verified_history_blocks_outreach(seeded):
    c, ws, db = seeded
    ws.seed["orthopedic", SITE] = [
        dict(
            evidence_type="telephone",
            verification_status="conflicting",
            observed_value="7135550123",
            source_name="Test location",
            evidence_id="conflict",
            supersedes="",
            checked_at="2026-01-01",
            source_url="https://clinic.example",
        )
    ]
    d = c.get(URL).json()
    assert d["readiness"] == "HOLD"
    assert not d["verified"] and not d["opportunities"]
    assert any(
        "7135550123" in r["text"] and "2815550100" in r["text"] for r in d["risks"]
    )


def test_no_play_no_network(local, offline, monkeypatch):
    c, _, db = local
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setenv("FIELDATLAS_ALLOW_PAID_OPENAI", "1")
    d = c.get(URL).json()
    assert not d["can_request"] and len(d["questions"]) == 3
    assert (
        c.post(
            URL, json=dict(model=d["model"], digest=d["digest"], authorize=True)
        ).status_code
        == 409
    )
    assert db.execute("SELECT count(*) FROM brief_runs").fetchone()[0] == 0


def test_sales_angle_requires_workflow_and_prioritizes_local_evidence():
    branch = dict(scope="Branch", approved=False, support=1)
    org = dict(scope="Organization", approved=True, support=3)
    assert briefing.sales_angle({}) is None
    assert briefing.sales_angle({"telephone": branch}) is None
    for field in ("referral", "benefits", "authorization", "recall", "appointment"):
        assert briefing.sales_angle({"telephone": org, field: branch}) == field
    assert briefing.sales_angle({"appointment": org, "referral": branch}) == "referral"
