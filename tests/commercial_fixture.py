"""TEST-ONLY commercial records. Every name says Test. Never imported by the app.

Dates are offsets in days from a supplied moment, so the same story works with a
frozen clock in pytest and with today's clock in browser tests."""
from datetime import datetime, timedelta

from fieldatlas.integrations.crm.contract import FIELDS

STAGES = {
    "New": "open",
    "Qualified": "open",
    "Demo held": "open",
    "Proposal": "open",
    "Signed": "won",
    "Lost": "lost",
}


def dataset(moment):
    now = datetime.fromisoformat(moment)

    def at(days):
        return (now - timedelta(days=days)).isoformat()

    out = {k: [] for k in FIELDS}

    def add(resource, external_id, **fields):
        out[resource].append(dict(external_id=external_id, **fields))

    for rep, name, days in (
        ("r1", "Test Rep Avery", 400),
        ("r2", "Test Rep Blake", 210),
        ("r3", "Test Rep Casey", 120),
        ("r4", "Test Rep Devon", 45),
    ):
        add("representatives", rep, name=name, start_date=at(days)[:10])
    for p, name in (
        ("p1", "Test Partner North"),
        ("p2", "Test Partner South"),
        ("p3", "Test Partner West"),
    ):
        add("partners", p, name=name)

    # practice, rep, city, state, channel, opened, stage path [(stage, days ago)]
    deals = [
        (
            "01",
            "r1",
            "Houston",
            "TX",
            "Partner",
            330,
            [("New", 330), ("Qualified", 320), ("Demo held", 300), ("Signed", 280)],
            24000,
        ),
        (
            "02",
            "r1",
            "Houston",
            "TX",
            "Outbound",
            75,
            [("New", 75), ("Qualified", 66), ("Demo held", 50), ("Signed", 6)],
            18000,
        ),
        (
            "03",
            "r2",
            "Austin",
            "TX",
            "Partner",
            140,
            [("New", 140), ("Qualified", 130), ("Demo held", 118), ("Signed", 96)],
            30500,
        ),
        (
            "04",
            "r2",
            "Austin",
            "TX",
            "Partner",
            70,
            [("New", 70), ("Qualified", 60), ("Demo held", 41), ("Signed", 9)],
            27000,
        ),
        (
            "05",
            "r3",
            "Dallas",
            "TX",
            "Referral",
            62,
            [("New", 62), ("Qualified", 50), ("Demo held", 30), ("Signed", 4)],
            21000,
        ),
        (
            "06",
            "r1",
            "Houston",
            "TX",
            "Outbound",
            48,
            [("New", 48), ("Qualified", 44)],
            None,
        ),
        (
            "07",
            "r2",
            "Austin",
            "TX",
            "Partner",
            33,
            [("New", 33), ("Qualified", 25), ("Demo held", 8)],
            None,
        ),
        ("08", "r3", "Dallas", "TX", "Outbound", 29, [("New", 29)], None),
        (
            "09",
            "r4",
            "Seattle",
            "WA",
            "Partner",
            26,
            [("New", 26), ("Qualified", 12)],
            None,
        ),
        ("10", None, "Seattle", "WA", "Inbound", 20, [("New", 20)], None),
        (
            "11",
            "r3",
            "Dallas",
            "TX",
            "Outbound",
            90,
            [("New", 90), ("Qualified", 80), ("Demo held", 61), ("Proposal", 55)],
            None,
        ),
        (
            "12",
            "r4",
            "Seattle",
            "WA",
            "Outbound",
            18,
            [("New", 18), ("Qualified", 10)],
            None,
        ),
    ]
    count = 0
    for n, rep, city, state, channel, opened, path, amount in deals:
        org, loc, opp = "org" + n, "loc" + n, "opp" + n
        add(
            "organizations",
            org,
            name="Test Practice " + n,
            owner_id=rep,
            acquisition_source=channel,
        )
        add(
            "locations",
            loc,
            name="Test Practice " + n,
            organization_id=org,
            city=city,
            state=state,
        )
        add(
            "contacts",
            "dm" + n,
            organization_id=org,
            role="Practice Manager",
            decision_maker=True,
        )
        add(
            "contacts",
            "fd" + n,
            organization_id=org,
            role="Front Desk",
            decision_maker=False,
        )
        stage, since = path[-1]
        add(
            "opportunities",
            opp,
            organization_id=org,
            location_id=loc,
            owner_id=rep,
            stage=stage,
            opened_at=at(opened),
            closed_at=at(since) if stage == "Signed" else None,
            acquisition_source=channel,
            amount=amount,
            currency="USD" if amount else None,
        )
        for i, (name, days) in enumerate(path):
            add(
                "stage_history",
                f"{opp}-s{i}",
                opportunity_id=opp,
                stage=name,
                occurred_at=at(days),
            )
        add(
            "ownership_history",
            opp + "-o",
            opportunity_id=opp,
            owner_id=rep or "r1",
            occurred_at=at(opened),
        )

        def act(kind, days, contact):
            nonlocal count
            count += 1
            add(
                "activities",
                f"a{count:03}",
                kind=kind,
                representative_id=rep,
                organization_id=org,
                opportunity_id=opp,
                contact_id=contact,
                occurred_at=at(days),
            )

        act("call", opened + 5, "fd" + n)
        act("visit", opened + 1, "dm" + n if n not in ("08", "10") else "fd" + n)
        for name, days in path:
            if name == "Demo held":
                act("demo", days, "dm" + n)

    def activity(n, kind, days, rep):
        add(
            "activities",
            f"x{n}{kind}",
            kind=kind,
            representative_id=rep,
            organization_id="org" + n,
            opportunity_id="opp" + n,
            contact_id="dm" + n,
            occurred_at=at(days),
        )

    activity("07", "call", 3, "r2")
    activity("07", "demo", -2, "r2")
    activity("09", "meeting", 5, "r4")
    activity("12", "demo", -5, "r4")
    activity("12", "call", 2, "r4")
    add(
        "tasks",
        "t06",
        opportunity_id="opp06",
        representative_id="r1",
        due_at=at(6),
        completed_at=None,
    )
    add(
        "tasks",
        "t07",
        opportunity_id="opp07",
        representative_id="r2",
        due_at=at(-1),
        completed_at=None,
    )
    add(
        "tasks",
        "t09",
        opportunity_id="opp09",
        representative_id="r4",
        due_at=at(2),
        completed_at=None,
    )
    add(
        "tasks",
        "t08",
        opportunity_id="opp08",
        representative_id="r3",
        due_at=at(12),
        completed_at=at(12),
    )
    for i, partner, n, days in (
        ("i1", "p1", "01", 335),
        ("i2", "p1", "03", 142),
        ("i3", "p1", "04", 72),
        ("i4", "p2", "04", 60),
        ("i5", "p2", "07", 34),
        ("i6", "p1", "09", 27),
        ("i7", "p1", "09", 20),
    ):
        add(
            "introductions",
            i,
            partner_id=partner,
            organization_id="org" + n,
            opportunity_id="opp" + n,
            occurred_at=at(days),
        )
    return out


def configuration(rows, base_url, names=None, drop=()):
    """Map every populated field to itself. Drop fields to build a partial CRM."""
    resources = {}
    for name in names or rows:
        keys = {k for r in rows[name] for k in r} or set(FIELDS[name])
        keys = {k for k in keys if f"{name}.{k}" not in drop}
        resources[name] = dict(
            path="/" + name.replace("_", "-"), fields={k: k for k in sorted(keys)}
        )
    return dict(base_url=base_url, resources=resources, stages=STAGES)
