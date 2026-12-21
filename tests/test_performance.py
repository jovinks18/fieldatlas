"""Commercial reporting. Isolated workspace, memory keyring and in-process HTTP fixtures only."""
import pytest

from commercial_fixture import STAGES, configuration, dataset
from fieldatlas.integrations.crm.contract import REQUIRED
from fieldatlas.performance import api
from test_crm import HEAD, ORIGIN, ROOT, TOKEN, fixture  # noqa: F401
from test_research import local  # noqa: F401

BASE = "/api/v1/performance"
NOW = "2026-08-14T17:00:00+00:00"  # Friday noon in Houston, third quarter
Q3 = dict(start="2026-07-01", end="2026-08-14")


@pytest.fixture
def crm(local, fixture, monkeypatch):  # noqa: F811
    c, _, db = local
    monkeypatch.setattr(api, "clock", lambda: NOW)

    def sync(rows, names=None, drop=(), **settings):
        rows = {k: rows.get(k, []) for k in (names or rows)}
        cfg = configuration(rows, ORIGIN, names, drop)
        for name, r in cfg["resources"].items():
            r["fields"].setdefault("external_id", "external_id")
            for k in REQUIRED.get(name, []):
                r["fields"].setdefault(k, k)
            if name == "ownership_history":
                r["fields"].setdefault("opportunity_id", "opportunity_id")
        res = c.put(ROOT, json=cfg)
        assert res.is_success, res.text
        c.put(ROOT + "/credential", headers=HEAD, content=TOKEN)
        first = next(iter(cfg["resources"]))
        fixture[1].append(rows[first])
        assert c.post(ROOT + "/test").is_success
        fixture[1].extend(rows[k] for k in cfg["resources"])
        res = c.post(ROOT + "/sync")
        assert res.is_success, res.text
        if settings:
            res = c.put(BASE + "/settings", json=settings)
            assert res.is_success, res.text

    def get(path="", **params):
        res = c.get(BASE + path, params=params)
        assert res.is_success, res.text
        return res.json()

    def rows(metric, role=None, **params):
        items = get("/records", metric=metric, **(Q3 | params))["items"]
        return [r for r in items if role in (None, r["role"])]

    def value(metric, **params):
        return get("/records", metric=metric, **(Q3 | params))

    crm = lambda: None  # noqa: E731
    crm.client, crm.db, crm.sync, crm.get, crm.rows, crm.value = (
        c,
        db,
        sync,
        get,
        rows,
        value,
    )
    crm.requests = fixture[0]
    return crm


def deal(eid, org="o1", stage="Signed", owner="r1", **k):
    return dict(external_id=eid, organization_id=org, owner_id=owner, stage=stage) | k


def moved(eid, opp, stage, day):
    return dict(
        external_id=eid, opportunity_id=opp, stage=stage, occurred_at=stamp(day)
    )


def stamp(day):
    return day if "T" in day else day + "T17:00:00+00:00"


def org(eid, **k):
    return dict(external_id=eid, name="Test " + eid) | k


def base(**k):
    return (
        dict(
            organizations=[org("o1"), org("o2"), org("o3")],
            representatives=[
                dict(external_id="r1", name="Test One", start_date="2026-06-01"),
                dict(external_id="r2", name="Test Two", start_date="2026-07-20"),
            ],
        )
        | k
    )


def test_disconnected_state_explains_setup_without_values(local):  # noqa: F811
    c, _, db = local
    before = db.total_changes
    d = c.get(BASE).json()
    assert d["state"] == "disconnected" and not d["connected"]
    assert d["reps"] == d["territories"] == []
    for item in [*d["kpis"], *d["funnel"], *d["period"]]:
        assert item["value"] is None and item["status"] == "unavailable"
        assert item["missing_fields"] and item["definition"]
    setup = {x["key"]: x for x in d["setup"]["metrics"]}
    assert "representatives" in setup["ramp"]["resources"]
    assert not any(x["ready"] for x in setup.values())
    assert c.get(BASE + "/pipeline").json()["items"] == []
    assert c.get(BASE + "/partners").json()["items"] == []
    assert c.get(BASE + "/records?metric=signed").json()["items"] == []
    assert c.get(BASE + "/records?metric=bogus").status_code == 404
    assert c.put(BASE + "/settings", json={}).status_code == 409
    assert db.total_changes == before


def test_signatures_deduplicate_practices_branches_and_cms_groups(crm):
    crm.sync(
        base(
            organizations=[
                org("o1"),
                org("o2"),
                org("a", cms_org_id="0000000001", name="Test Group"),
                org("b", cms_org_id="0000000001", name="Test Group"),
            ],
            locations=[
                dict(external_id="l1", organization_id="o1", city="HOUSTON", state="tx")
            ],
            opportunities=[
                deal("d1", closed_at=stamp("2026-07-10")),
                deal("d2", closed_at=stamp("2026-07-20"), owner="r2"),
                deal("d3", None, location_id="l1", closed_at=stamp("2026-08-01")),
                deal("d4", "a", closed_at=stamp("2026-07-11")),
                deal("d5", "b", closed_at=stamp("2026-07-12")),
                deal("d6", None, closed_at=stamp("2026-07-13")),
                deal("d7", "o2", stage="Mystery"),
            ],
        )
    )
    d = crm.value("signed")
    assert d["value"] == 2
    roles = {r["id"]: r["role"] for r in d["items"]}
    assert roles == dict(
        d1="counted",
        d4="counted",
        d2="context",
        d3="context",
        d5="context",
        d6="missing",
        d7="missing",
    )
    assert {x["note"] for x in d["coverage"]} == {
        "No organization or location link",
        "Stage is not classified",
    }
    # The unlinked signature is dated in July, so it cannot affect August.
    august = crm.rows("signed", start="2026-08-01")
    assert "d6" not in {r["id"] for r in august}
    # A second representative cannot collect the same practice.
    assert crm.value("signed", rep="r2")["counted"] == 0
    assert crm.value("signed", rep="r1")["counted"] == 2


def test_historical_owner_keeps_credit(crm):
    history = [
        dict(
            external_id="h1",
            opportunity_id="d1",
            owner_id="r1",
            occurred_at=stamp("2026-06-05"),
        ),
        dict(
            external_id="h2",
            opportunity_id="d1",
            owner_id="r2",
            occurred_at=stamp("2026-07-25"),
        ),
        dict(
            external_id="h3",
            opportunity_id="d2",
            owner_id="r2",
            occurred_at=stamp("2026-08-01"),
        ),
        dict(
            external_id="h4",
            organization_id="o3",
            owner_id="r1",
            occurred_at=stamp("2026-06-01"),
        ),
    ]
    crm.sync(
        base(
            opportunities=[
                deal("d1", owner="r2", closed_at=stamp("2026-07-10")),
                deal("d2", "o2", owner="r2", closed_at=stamp("2026-07-10")),
                deal("d3", "o3", owner=None, closed_at=stamp("2026-07-10")),
            ],
            ownership_history=history,
        )
    )
    signed = {r["id"]: r["rep"] for r in crm.rows("signed", "counted")}
    # d2 changed hands after signing, so today's owner is not assumed.
    assert signed == dict(d1="r1", d2=None, d3="r1")
    d = crm.value("per_rep")
    assert (d["counted"], d["over"], d["value"], d["missing"]) == (2, 2, 1, 1)
    page = crm.get(**Q3)
    cells = {r["id"]: r["cells"]["signed"]["counted"] for r in page["reps"]}
    assert cells == {"r1": 2, "r2": 0, None: 1}
    assert crm.value("signed", rep="__none__")["value"] == 1


def test_reopened_deals_and_stage_runs(crm):
    crm.sync(
        base(
            opportunities=[
                deal("again", closed_at=stamp("2026-07-02")),
                deal("open", "o2", stage="Proposal", closed_at=stamp("2026-07-03")),
                deal("stale", "o3", closed_at=stamp("2026-07-01")),
            ],
            stage_history=[
                moved("1", "again", "Signed", "2026-05-01"),
                moved("2", "again", "Proposal", "2026-06-15"),
                moved("3", "again", "Signed", "2026-07-05"),
                moved("4", "again", "Signed", "2026-07-30"),
                moved("5", "open", "Proposal", "2026-06-01"),
                moved("6", "open", "Signed", "2026-07-03"),
                moved("7", "open", "Proposal", "2026-08-10"),
                moved("8", "stale", "Signed", "2026-07-01"),
                moved("9", "stale", "Proposal", "2026-07-09"),
            ],
        ),
        stage_days=5,
    )
    rows = {r["id"]: r for r in crm.rows("signed")}
    assert rows["again"]["role"] == "counted"
    assert rows["again"]["dates"][0]["date"] == "2026-07-05"
    assert rows["open"]["role"] == "context"
    # Reopened in the history with an older close date: the signature is undated.
    assert rows["stale"]["role"] == "missing"
    assert crm.value("signed", start="2026-05-01", end="2026-05-31")["counted"] == 0
    # The stage clock restarts on 10 August, four days ago.
    item = crm.get("/pipeline")["items"][0]
    assert item["id"] == "open" and item["stage_since"] == "2026-08-10"
    assert "stalled" not in {x["type"] for x in item["flags"]}
    crm.client.put(
        BASE + "/settings", json=dict(stage_days=5, stage_limits={"Proposal": 3})
    )
    item = crm.get("/pipeline")["items"][0]
    assert "4 days in Proposal, limit 3" in [x["reason"] for x in item["flags"]]


def test_date_boundaries_use_the_local_day_and_quarter(crm):
    crm.sync(
        base(
            opportunities=[
                # 30 June 23:59 and 1 July 00:00 in Houston
                deal("june", "o1", closed_at="2026-07-01T04:59:59+00:00"),
                deal("july", "o2", closed_at="2026-07-01T05:00:00+00:00"),
                deal("future", "o3", closed_at="2026-08-15T17:00:00+00:00"),
            ],
        )
    )
    assert [r["id"] for r in crm.rows("signed", "counted")] == ["july"]
    q2 = crm.rows("signed", "counted", start="2026-04-01", end="2026-06-30")
    assert [r["id"] for r in q2] == ["june"]
    assert crm.client.put(BASE + "/settings", json=dict(timezone="UTC")).is_success
    assert len(crm.rows("signed", "counted")) == 2
    d = crm.get()
    assert (d["start"], d["end"]) == ("2026-07-01", "2026-08-14")
    assert crm.get(end="2030-01-01")["end"] == "2026-08-14"
    window = next(k for k in d["kpis"] if k["key"] == "active_partners")["window"]
    assert (window["start"], window["end"]) == ("2026-04-01", "2026-06-30")
    for end, start in (("2026-01-01", "2025-10-01"), ("2026-06-30", "2026-01-01")):
        k = crm.get(start="2025-01-01", end=end)["kpis"][2]["window"]
        assert k["start"] == start
    assert crm.client.get(BASE + "?start=2026-08-10&end=2026-08-01").status_code == 422


def test_ramp_keeps_unsigned_reps_out_of_the_median(crm):
    crm.sync(
        base(
            representatives=[
                dict(external_id="r1", start_date="2026-06-01"),
                dict(external_id="r2", start_date="2026-07-17"),
                dict(external_id="r3", start_date=None),
                dict(external_id="r4", start_date="2026-08-20"),
                dict(external_id="r5", start_date="2026-08-01"),
                dict(external_id="r6", start_date="2026-01-01", archived=True),
            ],
            opportunities=[
                deal("d1", closed_at=stamp("2026-06-29")),
                deal("d2", "o2", closed_at=stamp("2026-07-20")),
                deal("d3", "o3", owner="r5", closed_at=stamp("2026-07-20")),
            ],
        ),
    )
    d = crm.value("ramp")
    assert (d["value"], d["counted"], d["ramping"], d["missing"]) == (4, 1, 1, 2)
    rows = {r["id"]: r for r in d["items"]}
    assert rows["r2"]["role"] == "ramping" and rows["r2"]["value"] == 4
    assert "r4" not in rows and rows["r6"]["role"] == "context"
    # The cohort reaches back past the range start, but never past its end.
    early = crm.value("ramp", start="2026-06-01", end="2026-06-15")
    assert (
        early["value"] is None and early["status"] == "empty" and early["ramping"] == 1
    )
    # Other filters are reported as not applied.
    k = crm.get(territory="Nowhere, TX", **Q3)["kpis"][0]
    assert k["value"] == 4 and k["ignored"] == ["territory"]
    reps = {r["id"]: r["cells"] for r in crm.get(**Q3)["reps"]}
    assert reps["r2"]["ramp"]["value"] is None and reps["r2"]["ramp"]["ramping"] == 1


def intro(eid, partner, opp=None, day=None, **k):
    return (
        dict(
            external_id=eid,
            partner_id=partner,
            opportunity_id=opp,
            occurred_at=stamp(day) if day else None,
        )
        | k
    )


def test_partner_attribution_never_doubles(crm):
    orgs = [org("o" + str(i)) for i in range(1, 9)]
    crm.sync(
        base(
            organizations=orgs,
            partners=[dict(external_id="p" + i, name="Test P" + i) for i in "1234"],
            opportunities=[
                deal(
                    "d1",
                    "o1",
                    closed_at=stamp("2026-07-10"),
                    amount=1000.10,
                    currency="USD",
                ),
                deal(
                    "d2",
                    "o2",
                    closed_at=stamp("2026-07-10"),
                    amount="500",
                    currency="CAD",
                ),
                deal(
                    "d3",
                    "o3",
                    closed_at=stamp("2026-07-10"),
                    amount=700,
                    currency="USD",
                ),
                deal(
                    "d4",
                    "o4",
                    closed_at=stamp("2026-07-10"),
                    amount=900,
                    currency="USD",
                ),
                deal("d5", "o5", closed_at=stamp("2026-07-10")),
                deal(
                    "d6",
                    "o1",
                    closed_at=stamp("2026-07-12"),
                    amount=1000.10,
                    currency="USD",
                ),
                deal("d7", "o6", stage="New", opened_at=stamp("2026-06-10")),
                deal("d8", "o7", stage="New", opened_at=stamp("2026-06-10")),
                deal("d9", "o7", stage="New", opened_at=stamp("2026-06-10")),
            ],
            introductions=[
                intro("i1", "p1", "d1", "2026-05-01"),
                intro("i2", "p2", "d1", "2026-05-20"),
                intro("i3", "p1", "d1", "2026-05-25"),
                intro("i4", "p2", "d2", "2026-04-02"),
                intro("i5", "p3", "d3", "2026-07-11"),
                intro("i6", "p1", "d4", "2026-06-01"),
                intro("i7", "p2", "d4", "2026-06-01"),
                intro("i8", "p1", "d5", None),
                intro("i9", "p1", "d6", "2026-05-01"),
                intro("i10", "p3", None, "2026-06-05", organization_id="o6"),
                intro("i11", "p4", None, "2026-06-05", organization_id="o7"),
                intro("i12", "p4", None, "2026-06-05", organization_id="o8"),
            ],
        ),
    )
    d = crm.value("partner_signed")
    signed = {r["id"]: r["partner"] for r in d["items"] if r["role"] == "counted"}
    # d3 was introduced after signing. d4 is a tie. d6 repeats a signed practice.
    assert signed == {"d1": "Test P1", "d2": "Test P2", "d4": None, "d5": "Test P1"}
    assert (d["value"], d["over"]) == (4, 5)
    money = crm.value("partner_revenue")
    assert money["value"] == [
        dict(currency="CAD", cents=50000),
        dict(currency="USD", cents=190010),
    ]
    assert money["missing"] == 1
    active = crm.value("active_partners")
    # p1 and p2 lead a deal, p3 brought o6 by organization. p4 stays ambiguous.
    assert active["value"] == 3
    notes = {r["id"]: r["note"] for r in active["items"]}
    assert notes["i11"] == "Several opportunities could match"
    assert notes["i12"] == "No opportunity yet"
    assert notes["i2"] == "Opportunity was introduced earlier"
    page = crm.get("/partners", **Q3)
    rows = {r["id"]: r for r in page["items"]}
    assert {k: v["status"] for k, v in rows.items()} == dict(
        p1="active", p2="active", p3="active", p4="unknown"
    )
    counts = {k: v["cells"]["partner_signed"]["counted"] for k, v in rows.items()}
    assert counts == dict(p1=2, p2=1, p3=0, p4=0)
    spring = crm.value("introductions", start="2026-04-01", end="2026-06-30")
    # Two partners may introduce one practice, but a repeat by the same one is ignored.
    assert spring["counted"] == 8
    filtered = crm.get("/records", metric="partner_signed", partner="p1", **Q3)
    assert {r["id"] for r in filtered["items"] if r["role"] == "counted"} == {
        "d1",
        "d5",
    }


def activity(eid, kind, org, day, contact=None, rep="r1", **k):
    return (
        dict(
            external_id=eid,
            kind=kind,
            organization_id=org,
            occurred_at=stamp(day),
            contact_id=contact,
            representative_id=rep,
        )
        | k
    )


def test_conversion_cohorts_and_decision_makers(crm):
    crm.sync(
        base(
            organizations=[org("o" + str(i)) for i in range(1, 7)],
            contacts=[
                dict(external_id="yes", organization_id="o1", decision_maker=True),
                dict(external_id="no", organization_id="o2", decision_maker=False),
                dict(external_id="unknown", organization_id="o3", decision_maker=None),
            ],
            opportunities=[
                deal(
                    "d1",
                    "o1",
                    closed_at=stamp("2026-08-01"),
                    opened_at=stamp("2026-07-02"),
                ),
                deal(
                    "d2",
                    "o5",
                    closed_at=stamp("2026-07-02"),
                    opened_at=stamp("2026-07-12"),
                ),
            ],
            activities=[
                activity("1", "call", "o1", "2026-07-02", "no"),
                activity("2", "visit", "o1", "2026-07-03", "yes"),
                activity("3", "demo", "o1", "2026-07-20", "yes", rep="r2"),
                activity("4", "call", "o2", "2026-07-05", "no"),
                activity("5", "call", "o3", "2026-07-05", "unknown"),
                activity("6", "demo", "o3", "2026-08-20"),
                activity("7", "call", "o4", "2026-06-05"),
                activity("8", "call", "o4", "2026-07-05"),
                activity("9", "demo", "o4", "2026-07-06"),
                activity("10", "call", "o5", "2026-07-20"),
                activity("11", "demo", "o6", "2026-07-04"),
                activity("12", "call", "o6", "2026-07-20"),
                activity("13", "call", None, "2026-07-20"),
            ],
        )
    )
    d = crm.value("outreach_demo")
    # Cohort is o1, o2, o3. o4 began in June, o5 had signed, o6 had its demo first.
    assert (d["counted"], d["over"], d["missing"]) == (1, 3, 1)
    assert round(d["value"], 1) == 33.3
    d = crm.value("demo_signature")
    assert (d["counted"], d["over"]) == (1, 3)
    d = crm.value("decision_maker")
    assert (d["counted"], d["over"]) == (1, 2)
    d = crm.value("cycle")
    assert (d["value"], d["counted"], d["missing"]) == (30, 1, 1)
    assert crm.value("demos")["value"] == 3
    # Each comparison cell equals its own drill-down.
    page = crm.get(**Q3)
    for row in page["reps"]:
        for key, cell in row["cells"].items():
            records = crm.value(key, rep=row["id"] or "__none__")
            assert (cell["value"], cell["counted"], cell["missing"]) == (
                records["value"],
                records["counted"],
                records["missing"],
            ), (row["id"], key)


def test_pipeline_exceptions_and_thresholds(crm):
    def opened(eid, org_id, **k):
        return deal(eid, org_id, stage="New") | dict(opened_at=stamp("2026-08-01")) | k

    crm.sync(
        base(
            organizations=[org("o" + str(i)) for i in range(1, 9)],
            representatives=[
                dict(external_id="r1", archived=False),
                dict(external_id="gone", archived=True),
            ],
            opportunities=[
                opened("clean", "o1"),
                opened("nobody", "o2", owner_id=None),
                opened("left", "o3", owner_id="gone"),
                opened("late", "o4"),
                opened("quiet", "o5", opened_at=stamp("2026-07-01")),
                opened("blank", "o6", opened_at=None),
                deal("won", "o7", closed_at=stamp("2026-07-01")),
                opened("shared", "o8"),
            ],
            tasks=[
                dict(
                    external_id="t" + k,
                    opportunity_id=k,
                    due_at=stamp("2026-08-20"),
                    completed_at=None,
                )
                for k in ("clean", "nobody", "left", "quiet")
            ]
            + [
                dict(
                    external_id="t1",
                    opportunity_id="late",
                    due_at=stamp("2026-08-13"),
                    completed_at=None,
                ),
                dict(
                    external_id="t2",
                    opportunity_id="blank",
                    due_at=stamp("2026-08-01"),
                    completed_at=stamp("2026-08-01"),
                ),
                dict(
                    external_id="t3",
                    opportunity_id=None,
                    organization_id="o8",
                    due_at=stamp("2026-08-14"),
                    completed_at=None,
                ),
            ],
            activities=[
                activity("a1", "call", None, "2026-08-10", opportunity_id="clean"),
                activity("a2", "demo", None, "2026-08-21", opportunity_id="clean"),
                activity("a3", "demo", None, "2026-08-22", opportunity_id="late"),
                activity("a4", "call", "o5", "2026-07-30"),
            ],
        )
    )
    d = crm.get("/pipeline")
    flags = {r["id"]: {x["type"] for x in r["flags"]} for r in d["items"]}
    assert flags == dict(
        clean={"upcoming_demo"},
        nobody={"missing_owner"},
        left={"missing_owner"},
        late={"overdue"},
        quiet={"inactive"},
        blank={"missing_next"},
        shared=set(),
    )
    rules = {r["key"]: r for r in d["rules"]}
    assert (
        rules["stalled"]["status"] == "unavailable"
        and rules["stalled"]["value"] is None
    )
    assert rules["inactive"]["unknown"] == 1
    late = next(r for r in d["items"] if r["id"] == "late")
    assert late["flags"][0]["reason"] == "Follow-up was due 1 day ago"
    assert (
        late["flags"][0]["action"]
        and late["next_due"] == "2026-08-13"
        and late["link"] is None
    )
    res = crm.client.put(
        BASE + "/settings",
        json=dict(
            overdue_grace_days=1,
            demo_window_days=8,
            inactive_days=15,
            links={"opportunities": "https://crm.example/deals/{id}"},
        ),
    )
    assert res.is_success
    d = crm.get("/pipeline")
    flags = {r["id"]: {x["type"] for x in r["flags"]} for r in d["items"]}
    assert flags["late"] == {"upcoming_demo"} and flags["quiet"] == set()
    assert d["items"][0]["link"].startswith("https://crm.example/deals/")
    # Threshold changes leave the validated CRM connection alone.
    assert crm.client.get(ROOT).json()["validated"]
    assert crm.get("/pipeline", rep="gone")["items"][0]["id"] == "left"


def test_partial_crm_blocks_only_dependent_metrics(crm):
    rows = base(
        opportunities=[
            deal("d1", closed_at=stamp("2026-07-10")),
            deal("d2", "o2", stage="New"),
        ]
    )
    crm.sync(rows)
    page = crm.get(**Q3)
    by = {k["key"]: k for k in [*page["kpis"], *page["funnel"], *page["period"]]}
    assert by["signed"]["value"] == 1 and by["ramp"]["status"] == "ok"
    for key in ("active_partners", "partner_signed", "outreach_demo", "decision_maker"):
        assert by[key]["status"] == "unavailable" and by[key]["value"] is None
    assert "introductions.partner_id" in by["active_partners"]["missing_fields"]
    d = crm.get("/pipeline")
    states = {r["key"]: r["status"] for r in d["rules"]}
    assert states["missing_owner"] == "ok"
    assert states["missing_next"] == states["inactive"] == "unavailable"
    assert len(d["items"]) == 1


def test_zero_is_distinct_from_empty_unlinked_and_unavailable(crm):
    rows = base(
        opportunities=[
            deal("d1", closed_at=stamp("2026-01-10")),
            deal("d2", "o2", stage="New"),
        ],
        introductions=[],
        activities=[],
    )
    crm.sync(rows)
    d = crm.value("signed")
    assert (d["value"], d["status"]) == (0, "ok")
    # A mapped feed with no rows proves nothing.
    assert crm.value("introductions")["status"] == "empty"
    assert crm.value("outreach")["value"] is None
    crm.sync(
        rows
        | dict(
            opportunities=[deal("d1", closed_at=stamp("2026-01-10")), deal("d3", "o3")]
        )
    )
    d = crm.value("signed")
    assert (d["value"], d["status"]) == (None, "unconfirmed")
    assert d["coverage"] == [dict(note="Signature date is not recorded", count=1)]


def test_settings_validation_and_amounts(crm):
    crm.sync(base(opportunities=[deal("d1", closed_at=stamp("2026-07-10"))]))
    for bad in (
        dict(links={"opportunities": "http://crm.example/{id}"}),
        dict(links={"opportunities": "https://crm.example/deals"}),
        dict(links={"opportunities": "https://a:b@crm.example/{id}"}),
        dict(links={"opportunities": "https://{id}.example/"}),
        dict(links={"opportunities": "javascript:alert('{id}')"}),
        dict(timezone="Mars/Base"),
        dict(inactive_days=0),
        dict(stage_limits={"New": 0}),
        dict(surprise=1),
    ):
        assert crm.client.put(BASE + "/settings", json=bad).status_code == 422, bad
    from fieldatlas.integrations.crm.contract import Problem, cents

    assert (cents(10.1), cents("12.34"), cents(0)) == (1010, 1234, 0)
    for bad in (-1, "NaN", "1e99", "abc", True, 1.001, "Infinity"):
        with pytest.raises(Problem):
            cents(bad)


def test_populated_fixture_reconciles_without_requests_or_writes(crm):
    rows = dataset(NOW)
    crm.sync(rows, qualified_stages=["Qualified"])
    sent, before = (
        len(crm.requests),
        crm.db.execute("SELECT count(*) FROM audit").fetchone()[0],
    )
    dump = {
        t: [tuple(r) for r in crm.db.execute("SELECT * FROM " + t)]
        for t in ("crm_opportunities", "crm_matches", "projection")
    }
    page, people = crm.get(**Q3), crm.get("/partners", **Q3)
    pipeline = crm.get("/pipeline")
    assert page["state"] == "ready" and all(
        m["ready"] for m in page["setup"]["metrics"]
    )
    signed = next(k for k in page["period"] if k["key"] == "signed")
    for group in ("reps", "territories"):
        assert (
            sum(r["cells"]["signed"]["counted"] for r in page[group]) == signed["value"]
        )
    for row in page["territories"]:
        for key, cell in row["cells"].items():
            assert crm.value(key, territory=row["name"])["value"] == cell["value"]
    sourced = next(k for k in page["kpis"] if k["key"] == "partner_signed")
    assert (
        sum(r["cells"]["partner_signed"]["counted"] for r in people["items"])
        == sourced["value"]
    )
    assert {x["type"] for r in pipeline["items"] for x in r["flags"]} == set(api.RULES)
    assert set(STAGES) == set(crm.get("/settings")["stages"])
    channel = crm.value("signed", channel="Partner")
    assert 0 < channel["value"] < signed["value"]
    # Reports are read-only and never call the CRM.
    assert len(crm.requests) == sent
    assert crm.db.execute("SELECT count(*) FROM audit").fetchone()[0] == before
    for t, old in dump.items():
        assert [tuple(r) for r in crm.db.execute("SELECT * FROM " + t)] == old
