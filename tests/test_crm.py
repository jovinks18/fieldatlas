"""Commercial integration tests use a temporary workspace, in-memory keyring and HTTP fixtures."""
import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from fieldatlas.integrations.crm import api, client
from fieldatlas.integrations.crm.contract import Config, Resource
from test_research import local, SITE

ROOT = "/api/v1/integrations/crm"
HEAD = {"Content-Type": "application/octet-stream", "X-Fieldatlas": "local"}
TOKEN = "offline-credential-fixture"
ORIGIN = "https://commercial.example:8443/v2"
RES = dict(
    path="/groups",
    items="result.items",
    fields={
        "external_id": "key",
        "name": "business.name",
        "cms_org_id": "business.pac",
    },
)
CFG = dict(base_url=ORIGIN, resources={"organizations": RES})
ROW = dict(
    key="one",
    business=dict(name="Test Group", pac="0000000001"),
    notes="never-store",
    patient={"name": "never-read"},
)


def page(*rows, **other):
    return {"result": dict(items=list(rows)), **other}


class Response(io.BytesIO):
    def __init__(self, data):
        self.status = data if isinstance(data, int) else 200
        super().__init__(data if isinstance(data, bytes) else json.dumps(data).encode())

    def getheader(self, k, default=None):
        return default


class Keychain:
    def __init__(self):
        self.data = {}

    def get_password(self, s, k):
        return self.data.get((s, k))

    def set_password(self, s, k, v):
        self.data[s, k] = v

    def delete_password(self, s, k):
        del self.data[s, k]


@pytest.fixture
def fixture(monkeypatch):
    chain = Keychain()
    requests = []
    replies = []

    class Connection:
        def __init__(self, host, port, timeout, context):
            assert (host, port) == ("commercial.example", 8443)
            assert 0 < timeout <= 20 and context.check_hostname

        def request(self, method, path, headers):
            assert method == "GET" and path.startswith("/v2/")
            requests.append((path, headers))

        def getresponse(self):
            item = replies.pop(0)
            if isinstance(item, Exception):
                raise item
            return Response(item)

        def close(self):
            pass

    monkeypatch.setattr(client.http.client, "HTTPSConnection", Connection)
    monkeypatch.setattr(client, "sleep", lambda _: None)
    monkeypatch.setattr(api, "keychain", lambda: chain)
    return requests, replies, chain


def enable(c, fixture, cfg=CFG):
    assert c.put(ROOT, json=cfg).is_success
    assert c.put(ROOT + "/credential", headers=HEAD, content=TOKEN).status_code == 204
    assert c.post(ROOT + "/sync").status_code == 409
    fixture[1].append(
        page() if next(iter(cfg["resources"].values())).get("items") else []
    )
    assert c.post(ROOT + "/test").is_success


def test_connection_preview_safety_and_disconnect(local, fixture):
    c, _, db = local
    requests, replies, chain = fixture
    assert c.get(ROOT).json()["health"] == "Disconnected"
    assert c.post(ROOT + "/test").status_code == 409
    assert not requests
    assert c.put(ROOT + "/credential", content=TOKEN).status_code == 403
    enable(c, fixture)
    assert requests[0][1]["Authorization"] == "Bearer " + TOKEN
    assert TOKEN not in c.get(ROOT).text
    assert (
        c.put(ROOT, json=CFG | dict(base_url="https://other.example")).status_code
        == 409
    )
    assert c.put(ROOT, json=CFG | dict(auth="api_key")).status_code == 409
    replies.append(page(ROW))
    p = c.post(ROOT + "/preview")
    assert p.json()["paths"]["business.name"] == "text"
    assert not any(
        v in p.text for v in ("never-", "Test Group", "notes", "patient", TOKEN)
    )
    assert not db.execute("SELECT * FROM crm_organizations").fetchall()
    assert c.delete(ROOT + "/credential", headers=HEAD).is_success
    assert not chain.data
    assert c.post(ROOT + "/sync").status_code == 409
    assert c.get(ROOT).json()["health"] == "Disconnected"
    assert len(requests) == 2
    assert TOKEN not in str(list(db.iterdump()))


def test_retry_cursor_archive_and_atomic_checkpoint(local, fixture):
    c, _, db = local
    requests, replies, _ = fixture
    cfg = CFG | dict(
        auth="api_key",
        header="X-Business-Key",
        resources={
            "organizations": RES
            | dict(
                fields=RES["fields"] | dict(archived="gone", updated_at="modified"),
                since="after",
                pagination="cursor",
                parameter="cursor",
                next_cursor="meta.next",
            )
        },
    )
    enable(c, fixture, cfg)
    first = ROW | dict(modified="2026-01-01T00:00:00Z")
    second = first | dict(key="two")
    replies.extend([503, page(first, first, meta={"next": "abc&x=1"}), page(second)])
    d = c.post(ROOT + "/sync").json()
    assert d["requests"] == 3 and d["imported"] == 2
    path, h = requests[-1]
    assert h["X-Business-Key"] == TOKEN and "Authorization" not in h
    assert parse_qs(urlsplit(path).query) == {"cursor": ["abc&x=1"]}
    mark = db.execute("SELECT updated_at FROM crm_watermarks").fetchone()[0]
    replies.append(page(first, second))
    assert c.post(ROOT + "/sync").json()["unchanged"] == 2
    assert parse_qs(urlsplit(requests[-1][0]).query)["after"] == [mark]
    tombstone = dict(key="two", modified="2026-01-02T00:00:00Z", gone=True)
    replies.extend(
        [
            page(tombstone, meta={"next": "later"}),
            TimeoutError(TOKEN),
            TimeoutError(TOKEN),
        ]
    )
    failure = c.post(ROOT + "/sync")
    assert failure.status_code == 422 and TOKEN not in failure.text
    assert db.execute("SELECT sum(archived) FROM crm_organizations").fetchone()[0] == 0
    assert db.execute("SELECT updated_at FROM crm_watermarks").fetchone()[0] == mark
    assert c.get(ROOT).json()["runs"][0]["status"] == "failed"
    replies.append(page(tombstone))
    assert c.post(ROOT + "/sync").json()["archived"] == 1
    replies.append(page(second))
    assert c.post(ROOT + "/sync").json()["unchanged"] == 1
    assert tuple(
        db.execute(
            "SELECT name, archived FROM crm_organizations WHERE external_id='two'"
        ).fetchone()
    ) == ("Test Group", 1)
    assert db.execute("SELECT count(*) FROM crm_matches").fetchone()[0] == 1
    assert "never-store" not in str(list(db.iterdump()))


def test_normalized_events_and_branch_review(local, fixture):
    c, ws, db = local
    rows = {
        "organizations": [dict(external_id="org", cms_org_id="0000000001")],
        "locations": [
            dict(
                external_id="matched",
                address="100 Test Boulevard",
                suite="100",
                zip="77001",
                organization_id="org",
                name="Test Group",
            ),
            dict(
                external_id="review",
                phone="2815550100",
                address="100 Test Blvd Suite 200",
                zip="77001",
            ),
            dict(external_id="direct", cms_site_id=SITE),
        ],
        "opportunities": [
            dict(
                external_id="opp",
                stage="Deal closed",
                owner_id="r1",
                reason_code="contract",
            )
        ],
        "stage_history": [
            dict(
                external_id="s1",
                opportunity_id="opp",
                stage="Unknown",
                occurred_at="2026-02-01T12:00:00Z",
            )
        ],
        "ownership_history": [
            dict(
                external_id="h1",
                opportunity_id="opp",
                owner_id="r0",
                occurred_at="2026-01-01T00:00:00Z",
            )
        ],
        "representatives": [dict(external_id="r1", start_date="2026-01-01")],
        "contacts": [dict(external_id="contact", role="Manager", decision_maker=False)],
        "activities": [
            dict(external_id=str(i), kind=k, occurred_at="2026-01-01T00:00:00Z")
            for i, k in enumerate(["call", "visit", "meeting", "presentation"])
        ],
        "partners": [dict(external_id="partner")],
        "introductions": [dict(external_id="intro", partner_id="partner")],
        "tasks": [dict(external_id="task", due_at="2026-03-04T12:00:00Z")],
    }
    resources = {
        k: dict(path="/" + k, fields={f: f for r in v for f in r})
        for k, v in rows.items()
    }
    initial = c.get("/api/v1/accounts").json()
    enable(
        c,
        fixture,
        CFG
        | dict(
            resources=resources,
            stages={"Deal closed": "won"},
            activity_types={"presentation": "demo"},
        ),
    )
    fixture[1].extend(rows.values())
    res = c.post(ROOT + "/sync")
    assert res.is_success, res.text
    assert c.get("/api/v1/accounts").json() == initial
    matches = dict(db.execute("SELECT external_id,target FROM crm_matches"))
    assert matches == dict(org="0000000001", matched=SITE, review=None, direct=SITE)
    assert c.get(ROOT + "/review").json()[0]["candidates"] == [SITE]
    assert (
        db.execute("SELECT stage_class FROM crm_opportunities").fetchone()[0] == "won"
    )
    assert [x[0] for x in db.execute("SELECT stage_class FROM crm_stage_history")] == [
        None
    ]
    assert [x[0] for x in db.execute("SELECT owner_id FROM crm_ownership_history")] == [
        "r0"
    ]
    assert {x[0] for x in db.execute("SELECT kind FROM crm_activities")} == {
        "call",
        "visit",
        "meeting",
        "demo",
    }
    assert c.get(ROOT).json()["metrics"]["Rep start dates"] == []


def test_security_failures_and_budget(local, fixture):
    c, _, db = local
    requests, replies, _ = fixture
    enable(
        c,
        fixture,
        CFG
        | dict(
            budget=2,
            resources={"organizations": RES | dict(pagination="page", parameter="pg")},
        ),
    )
    for value in [
        301,
        307,
        401,
        403,
        429,
        b"{" + TOKEN.encode(),
        b"z" * (client.LIMIT + 1),
        page(dict(key=TOKEN)),
    ]:
        replies.append(value)
        result = c.post(ROOT + "/sync")
        assert result.status_code == 422 and TOKEN not in result.text
    replies.extend([page(ROW), page(ROW)])
    assert "budget" in c.post(ROOT + "/sync").text
    assert requests[-1][0].endswith("pg=2")
    assert not db.execute("SELECT * FROM crm_organizations").fetchall()
    assert TOKEN not in c.get(ROOT).text
    assert TOKEN not in str(list(db.iterdump()))


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://a:b@host.org",
        "https://host.org?token=x",
        "https://host.org#fragment",
        "https://127.0.0.1",
        "https://host.org/../bad",
        "https://host.org%2fexample.net",
    ],
)
def test_origin_validation(url):
    with pytest.raises(ValidationError):
        Config.model_validate(CFG | dict(base_url=url))


@pytest.mark.parametrize(
    "value",
    [
        "//other.example",
        "https://other.example",
        "/../x",
        "/x?y=z",
        "/x#h",
        "/%2f",
        "/a\\b",
        "/patients",
        "/clinical-notes",
    ],
)
def test_path_validation(value):
    with pytest.raises(ValidationError):
        Resource(path=value)


@pytest.mark.parametrize(
    "value",
    [
        "patient.name",
        "data.medicalRecord",
        "recordings",
        "notes",
        "fullText.description",
        "meta.auth_token",
        "clinical.date",
        "SSN",
        "free_text",
        "transcript",
        "patient_id",
    ],
)
def test_no_sensitive_fields(value):
    with pytest.raises(ValidationError):
        Resource(path="/people", fields={"name": value})


def test_atomic_import_recovery_and_duplicate_conflicts(local, fixture, monkeypatch):
    from fieldatlas.integrations.crm import store

    c, _, db = local
    _, replies, _ = fixture
    enable(c, fixture)
    replies.append(page(ROW, ROW | dict(business={"name": "Other"})))
    assert c.post(ROOT + "/sync").status_code == 422
    with monkeypatch.context() as changes:

        def crash(*args):
            raise RuntimeError("sensitive service response")

        changes.setattr(store, "reconcile", crash)
        replies.append(page(ROW))
        res = c.post(ROOT + "/sync")
        assert res.status_code == 422 and "sensitive" not in res.text
        assert db.execute("SELECT count(*) FROM crm_organizations").fetchone()[0] == 0
    replies.append(page(ROW))
    assert c.post(ROOT + "/sync").json()["imported"] == 1
    assert [r["status"] for r in c.get(ROOT).json()["runs"]] == [
        "completed",
        "failed",
        "failed",
    ]


def test_offset_pages_and_preview_before_mapping(local, fixture):
    c, _, db = local
    requests, replies, _ = fixture
    res = RES | dict(
        fields={},
        pagination="offset",
        start=0,
        parameter="offset",
        size_parameter="n",
        size=2,
    )
    cfg = CFG | dict(resources={"organizations": res})
    enable(c, fixture, cfg)
    assert c.post(ROOT + "/sync").status_code == 422
    replies.append(page(ROW))
    assert c.post(ROOT + "/preview").json()["populated"]["business.name"] == 1
    assert not db.execute("SELECT * FROM crm_runs").fetchall()
    assert c.put(
        ROOT,
        json=CFG | dict(resources={"organizations": res | dict(fields=RES["fields"])}),
    ).is_success
    assert c.post(ROOT + "/sync").status_code == 409
    replies.extend(
        [{"error": TOKEN}, page(), page(ROW), page(ROW | dict(key="two")), page()]
    )
    assert c.post(ROOT + "/test").status_code == 422
    assert c.post(ROOT + "/test").is_success
    assert c.post(ROOT + "/sync").json()["imported"] == 2
    assert [parse_qs(urlsplit(v[0]).query)["offset"] for v in requests[-3:]] == [
        ["0"],
        ["1"],
        ["2"],
    ]


def test_cursor_link_loop_and_injection_rejected(local, fixture):
    c, _, db = local
    requests, replies, _ = fixture
    res = RES | dict(pagination="cursor", parameter="cursor", next_cursor="meta.next")
    enable(c, fixture, CFG | dict(resources={"organizations": res}))
    replies.append(page(ROW, meta={"next": "https://other.example/path"}))
    assert c.post(ROOT + "/sync").status_code == 422
    assert len(requests) == 2
    replies.extend([page(ROW, meta={"next": "again"})] * 2)
    assert c.post(ROOT + "/sync").status_code == 422
    assert not db.execute("SELECT * FROM crm_organizations").fetchall()
    for field in (
        "Host",
        "X-HTTP-Method-Override",
        "Cookie",
        "X-Forwarded-Host",
        "X-One\r\nOther",
    ):
        assert c.put(ROOT, json=CFG | dict(header=field)).status_code == 422
    for path in (
        "clinicalRecord",
        "account.contactDOB",
        "notes.body",
        "mrn",
        "freeText",
        "text",
    ):
        r = c.put(
            ROOT,
            json=CFG
            | dict(resources={"organizations": RES | dict(fields={"name": path})}),
        )
        assert r.status_code == 422 and path not in r.text
