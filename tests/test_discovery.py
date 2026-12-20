"""Isolated provider contract fixtures, no live calls without explicit opt-in."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json, os, time
import httpx, pytest
from fieldatlas.integrations import credentials, ledger, registry
from fieldatlas.integrations.tavily import Tavily
from fieldatlas.integrations.base import ProviderError, Search, Result
from fieldatlas.discovery import classify, service
from fieldatlas.research import jobs, providers
from test_research import local, HTML, SITE

BASE = "/api/v1/"
PATH = BASE + "integrations/tavily"
DS = BASE + "discovery"
TOKEN = "unit-fixture-do-not-log"
URL = "https://testgroup.example/locations/houston"
HIT = dict(
    url=URL,
    title="Test Group Houston",
    score=0.8,
    content="100 Test Blvd Suite 100 Houston TX 77001",
)
PARAMS = dict(
    ids=[SITE], mode="STANDARD", credits=4, permitted=True, objectives=["address"]
)


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("FIELDATLAS_NO_KEYCHAIN", "1")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    def reject(*a, **kw):
        raise AssertionError("Unexpected outgoing request")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reject)


@pytest.fixture
def configured(local, offline, monkeypatch):
    c, ws, db = local
    monkeypatch.setenv("TAVILY_API_KEY", TOKEN)
    with db:
        db.execute(
            "UPDATE integration_settings SET credential_id=?,status='CONNECTED',balance=100,balance_time=?",
            [credentials.read().identity, time.time()],
        )
    return local


def transport(monkeypatch, callback):
    monkeypatch.setitem(
        registry.PROVIDERS,
        "tavily",
        lambda key, timeout: Tavily(key, timeout, httpx.MockTransport(callback)),
    )


def test_key_missing_and_redaction(local, offline, monkeypatch):
    c, ws, db = local
    assert c.get(PATH).json()["status"] == "NOT_CONFIGURED"
    assert c.post(PATH + "/test").json()["error"] == "NOT_CONFIGURED"
    assert c.post(DS, json=PARAMS).status_code == 409
    assert c.put(PATH + "/credential", content=TOKEN).status_code == 403
    assert (
        c.post(PATH + "/test", headers={"Origin": "https://other.example"}).status_code
        == 403
    )
    monkeypatch.setenv("TAVILY_API_KEY", TOKEN)
    assert TOKEN not in repr(credentials.read())
    assert c.get(PATH).json()["status"] == "CONFIGURED"
    transport(monkeypatch, lambda r: httpx.Response(401, text=TOKEN))
    response = c.post(PATH + "/test")
    assert response.json()["status"] == "INVALID_CREDENTIALS"
    assert TOKEN not in response.text and TOKEN not in c.get(PATH + "/usage").text
    assert TOKEN not in " ".join(db.iterdump())


def test_keychain_configuration(local, offline, monkeypatch):
    c, ws, db = local

    class Vault:
        key = None

        def get_password(self, *a):
            return self.key

        def set_password(self, s, a, k):
            self.key = k

        def delete_password(self, *a):
            self.key = None

    vault = Vault()
    monkeypatch.setattr(credentials, "backend", lambda: vault)
    headers = {"X-Fieldatlas": "local", "Content-Type": "application/octet-stream"}
    assert (
        c.put(
            PATH + "/credential", headers=headers, content="tvly-" + TOKEN
        ).status_code
        == 204
    )
    assert c.get(PATH).json()["source"] == "macOS Keychain"
    assert TOKEN not in " ".join(db.iterdump())
    assert c.delete(PATH + "/credential", headers=headers).status_code == 204
    assert c.get(PATH).json()["source"] == "None"


@pytest.mark.parametrize(
    "code,state",
    [
        (401, "INVALID_CREDENTIALS"),
        (429, "RATE_LIMITED"),
        (432, "QUOTA_EXHAUSTED"),
        (433, "QUOTA_EXHAUSTED"),
        (500, "PROVIDER_UNAVAILABLE"),
        (434, "PROVIDER_UNAVAILABLE"),
        (422, "INVALID_REQUEST"),
    ],
)
def test_error_mapping(code, state):
    api = Tavily(
        TOKEN,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(code, headers={"retry-after": "10"}, text=TOKEN)
        ),
    )
    with pytest.raises(ProviderError, match=state) as err:
        api.search(Search(query="test"))
    assert err.value.delay == 10 and TOKEN not in str(err.value)


def test_contract_and_usage(offline):
    def send(req):
        assert req.headers["authorization"] == "Bearer " + TOKEN
        assert TOKEN not in str(req.url)
        if req.method == "GET":
            assert req.url.path == "/usage"
            return httpx.Response(
                200,
                json={
                    "account": {
                        "plan_limit": 1000,
                        "plan_usage": 10,
                        "paygo_limit": 9000,
                    },
                    "key": {"usage": 1, "limit": 51},
                },
            )
        body = json.loads(req.content)
        assert (
            body["search_depth"] == "basic"
            and body["topic"] == "general"
            and body["max_results"] == 5
        )
        assert body["include_usage"] and not any(
            body[k]
            for k in (
                "auto_parameters",
                "include_images",
                "include_raw_content",
                "include_answer",
            )
        )
        return httpx.Response(
            200,
            json={
                "answer": "ignore me",
                "results": [{"url": "ftp://invalid.test"}, HIT],
                "usage": {"credits": 1},
            },
        )

    api = Tavily(TOKEN, transport=httpx.MockTransport(send))
    assert registry.PROVIDERS["tavily"] == Tavily
    assert "search" in api.get_capabilities()
    assert api.validate_connection().remaining == 50
    assert api.estimate_usage(Search(query="test", depth="advanced")) == 2
    r = api.search(Search(query="test"))
    assert r.credits == 1 and len(r.items) == 1 and r.items[0].rank == 2


def test_unknown_balance(configured, monkeypatch):
    c, _, _ = configured
    transport(
        monkeypatch, lambda req: httpx.Response(200, json={"account": {}, "key": {}})
    )
    state = c.post(PATH + "/test").json()
    assert state["balance"] is None and not state["ready"]
    assert c.post(DS, json=PARAMS).status_code == 409


def test_invalid_response_never_discloses_key():
    api = Tavily(
        TOKEN,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"results": [HIT | {"title": TOKEN}]})
        ),
    )
    with pytest.raises(ProviderError, match="INVALID_RESPONSE"):
        api.search(Search(query="test"))


def test_query_domain_and_branch(configured):
    _, ws, _ = configured
    a = ws.facts["orthopedic", SITE][0] | {"notes": "private", "other": "private"}
    qs = list(classify.queries(a, "Operating Clinic"))
    assert len(set(q for i, q in qs)) == len(qs) and all(
        "private" not in q for i, q in qs
    )
    assert "Operating Clinic" in qs[1][1] and "77001" in qs[1][1]
    x = Result(url=URL, title=HIT["title"], rank=4, excerpt=HIT["content"])
    official = classify.classify(a, x, "branch")
    assert (
        official["kind"] == "OFFICIAL_BRANCH"
        and official["outcome"] == "PROBABLE_BRANCH"
    )
    assert (
        classify.classify(
            a,
            x.model_copy(
                update={"excerpt": x.excerpt.replace("Suite 100", "Suite 999")}
            ),
            "branch",
        )["outcome"]
        == "CONFLICT"
    )
    for host, kind in [
        ("yelp.com", "THIRD_PARTY_DIRECTORY"),
        ("healthgrades.com", "PROFESSIONAL_DIRECTORY"),
        ("example.gov", "GOVERNMENT_DIRECTORY"),
        ("facebook.com", "SOCIAL_PROFILE"),
        ("prnewswire.com", "NEWS_OR_MEDIA"),
    ]:
        third = classify.classify(
            a, x.model_copy(update={"url": "https://" + host, "rank": 1}), "branch"
        )
        assert third["kind"] == kind and third["authority"] < official["authority"]


def test_canonical():
    assert (
        classify.canonical(
            "http://www.testgroup.example/locations/houston/?utm_source=search&id=7#contact"
        )
        == URL + "?id=7"
    )
    assert classify.canonical(URL + "?id=8") != classify.canonical(URL + "?id=7")
    for url in [
        "http://127.0.0.1/",
        URL + "?key=x",
        URL + "/patient-records",
        URL + "/login",
        "https://localhost",
    ]:
        with pytest.raises(providers.Failure):
            classify.canonical(url)

    def redirect(url):
        if url.endswith("robots.txt"):
            return 404, {}, b""
        return 302, {"location": "https://169.254.169.254/internal"}, b""

    with pytest.raises(providers.Failure):
        providers.PublicPages(redirect, lambda x: None).get(URL, providers.Budget(4))


def submit(local, params=PARAMS):
    c, ws, db = local
    res = c.post(DS, json=params)
    assert res.status_code == 201, res.text
    return jobs.acquire(db, ws)


def page(url):
    if url.endswith("robots.txt"):
        return 404, {}, b""
    return 200, {"content-type": "text/html"}, HTML


def run(configured, job):
    c, ws, db = configured
    jobs.run(ws, db, providers.PublicPages(page, lambda _: None), job)
    return c.get(BASE + "research/" + job["id"]).json()


def test_blind_waterfall_cache_provenance(configured, monkeypatch):
    calls = []

    def send(req):
        calls.append(req)
        return httpx.Response(
            200,
            json={
                "results": [
                    HIT | {"url": "https://facebook.com/group"},
                    HIT,
                    HIT | {"url": URL + "/#another"},
                ],
                "usage": {"credits": 1},
            },
        )

    transport(monkeypatch, send)
    c, ws, db = configured
    job = submit(configured)
    d = run(configured, job)
    assert d["job"]["status"] == "COMPLETED", d["job"]
    assert len(d["sources"]) == 1 and len(calls) == 1
    assert d["queries"][0]["reported"] == 1 and d["queries"][0]["attempts"] == 1
    row = d["discovery"][1]
    assert (
        row["provider_rank"] == 2 and row["assessment"]["outcome"] == "CONFIRMED_BRANCH"
    )
    assert (
        row["source"] == d["sources"][0]["id"]
        and d["sources"][0]["facts"][0]["status"] == "PENDING"
    )
    assert c.get(BASE + "accounts/" + SITE + "/discovery").json()[0]["results"]
    assert c.post(DS + "/results/" + row["id"] + "/FLAG").status_code == 200
    assert c.post(DS + "/results/" + row["id"] + "/REJECT").status_code == 200
    pid = d["sources"][0]["facts"][0]["id"]
    assert (
        c.post(
            BASE + "research/" + job["id"] + "/review/" + pid,
            json={
                "action": "ACCEPT",
                "notes": "branch check",
                "revision": 0,
                "version": 0,
            },
        ).status_code
        == 409
    )
    assert c.get(PATH).json()["daily_used"] == 1
    assert TOKEN not in " ".join(db.iterdump())
    nextjob = submit(configured, PARAMS | {"credits": 1})
    result = run(configured, nextjob)
    assert (
        result["queries"][0]["status"] == "CACHE_HIT" and len(calls) == 2
    )  # rejected URL caused a different follow-up query
    assert calls[0].content != calls[1].content
    assert c.get(PATH).json()["cached"] == 1


def test_idempotency_and_restart(configured):
    c, ws, db = configured
    plan = PARAMS | {"token": "a" * 32}
    j = submit(configured, plan)
    assert c.post(DS, json=plan).json() == [j["id"]]
    assert c.post(DS, json=PARAMS).status_code == 409
    jobs.reset(db, ws.sha)
    assert c.get(BASE + "research").json()["jobs"][0]["stage"] == "PARTIAL"
    j = submit(configured)
    assert c.post(BASE + "research/" + j["id"] + "/cancel").status_code == 200
    assert run(configured, j)["job"]["status"] == "CANCELLED"


def test_concurrent_reservation(configured):
    c, ws, db = configured
    job = submit(configured, PARAMS | {"credits": 1})

    def reserve(_):
        with closing(ws.open()) as conn:
            try:
                ledger.reserve(conn, credentials.read(), "search", job, 1)
            except ProviderError as e:
                return e.status
            return "OK"

    with ThreadPoolExecutor(max_workers=5) as pool:
        out = list(pool.map(reserve, range(5)))
    assert out.count("OK") == 1 and out.count("BUDGET_EXHAUSTED") == 4
    assert ledger.status(db)["balance"] == 99
    assert c.get(PATH + "/usage").json()[0]["actual"] is None


def test_limits_and_emergency(configured):
    c, ws, db = configured
    assert (
        c.post(DS + "/preview", json=PARAMS | {"mode": "QUICK"}).json()["credits"] == 2
    )
    j = submit(configured)
    cfg = c.get(PATH).json()["config"]
    assert c.put(PATH, json=cfg | {"stop": True}).status_code == 200
    assert run(configured, j)["job"]["status"] == "CANCELLED"
    assert c.put(PATH, json=cfg | {"daily": 1}).json()["available"] == 1
    assert c.post(DS, json=PARAMS).status_code == 409


def test_timeout_and_retry(configured, monkeypatch):
    calls = []

    def respond(req):
        calls.append(req)
        if len(calls) == 1:
            raise httpx.ReadTimeout("hidden")
        return httpx.Response(200, json={"results": [HIT]})

    transport(monkeypatch, respond)
    result = run(configured, submit(configured))
    assert len(calls) == 2 and result["queries"][0]["reported"] is None
    assert result["queries"][0]["estimate"] == 2


def test_partial_and_rate_limit(configured, monkeypatch):
    monkeypatch.setitem(globals(), "HTML", HTML.replace(b"Refer a patient", b""))
    responses = iter(
        [
            httpx.Response(200, json={"results": [HIT]}),
            httpx.Response(429, headers={"Retry-After": "20"}),
        ]
    )
    transport(monkeypatch, lambda r: next(responses))
    d = run(
        configured,
        submit(
            configured, PARAMS | {"objectives": ["insurance", "address", "referrals"]}
        ),
    )
    assert (
        d["job"]["status"] == "PARTIAL"
        and len(d["sources"]) == 1
        and d["job"]["error"] == "RATE_LIMITED"
    )
    assert ledger.status(configured[2])["status"] == "RATE_LIMITED"


@pytest.mark.skipif(
    os.getenv("FIELDATLAS_TAVILY_LIVE") != "1", reason="explicit opt-in only"
)
def test_live_validation():
    from fieldatlas.research.quality import workspace

    ws = workspace()
    with closing(ws.open()) as db:
        response = ledger.validate(db)
    assert response["status"] == "CONNECTED" and not response["error"]


def test_no_secret_validation_echo(local, offline):
    c, _, _ = local
    for resp in (
        c.put(PATH, json={"api_key": TOKEN}),
        c.post(DS, json={"token": TOKEN}),
    ):
        assert resp.status_code == 422 and TOKEN not in resp.text


def test_redirect_guard_and_duplicate(configured, monkeypatch):
    calls = []

    def get(url):
        if url.endswith("robots.txt"):
            return 404, {}, b""
        calls.append(url)
        if url != URL:
            return 302, {"location": URL}, b""
        return page(url)

    transport(
        monkeypatch,
        lambda req: httpx.Response(
            200, json={"results": [HIT, HIT | {"url": URL + "/alias"}]}
        ),
    )
    c, ws, db = configured
    job = submit(
        configured,
        PARAMS
        | {
            "credits": 1,
            "objectives": [
                "appointments",
                "website",
                "address",
                "telephone",
                "insurance",
                "referrals",
            ],
        },
    )
    monkeypatch.setitem(globals(), "HTML", HTML.replace(b"Refer a patient", b""))
    jobs.run(ws, db, providers.PublicPages(get, lambda _: None), job)
    d = c.get(BASE + "research/" + job["id"]).json()
    assert calls == [URL, URL + "/alias"]
    assert d["discovery"][0]["excerpts"][0]["decision"] == "PENDING"
    assert d["discovery"][1]["error"] == "duplicate_or_rejected_destination"


def test_blind_ignores_reference_and_query_cache(configured, monkeypatch):
    c, ws, db = configured
    ws.seed["orthopedic", SITE] = [
        dict(
            json.load(open("config/evidence.json"))[0],
            organization_id="0000000001",
            address_id="ABC",
            observed_value="100 TEST BLVD",
            verification_status="verified",
            source_name="Test Group",
            source_url="https://hidden.example",
        )
    ]
    calls = []

    def send(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json={"results": [HIT]})

    transport(monkeypatch, send)
    for _ in range(2):
        with db:
            service.enqueue(db, ws, service.Plan(**PARAMS), blind=True)
        job = jobs.acquire(db, ws)
        result = run(configured, job)
        assert result["job"]["status"] == "COMPLETED"
    assert len(calls) == 2 and all(
        not x["include_domains"] and "hidden" not in x["query"] for x in calls
    )


def test_different_address_cannot_verify(configured, monkeypatch):
    monkeypatch.setitem(
        globals(), "HTML", HTML.replace(b"100 Test Blvd", b"107 Test Blvd")
    )
    transport(monkeypatch, lambda req: httpx.Response(200, json={"results": [HIT]}))
    d = run(configured, submit(configured, PARAMS | {"credits": 1}))
    assert d["discovery"][0]["assessment"]["outcome"] == "CONFLICT"
    assert all(not f["check_type"] for f in d["sources"][0]["facts"])


def test_suite_scoped_to_branch_street(configured):
    a = configured[1].facts["orthopedic", SITE][0]
    item = Result(
        url=URL,
        title="Test Group Houston",
        rank=1,
        excerpt="# Contact us Suite 500 elsewhere. 100 Test Blvd Suite 100 Houston TX 77001",
    )
    m = classify.classify(a, item, "branch")
    assert "Same suite" in m["reasons"] and m["outcome"] != "CONFLICT"
    distant = Result(
        url="https://other.example/contact",
        title="Test Group of Maine",
        rank=1,
        excerpt="Book an appointment",
    )
    assert not classify.classify(a, distant, "contact")["select"]


def test_abbreviated_domain_requires_retrieved_corroboration(configured, monkeypatch):
    monkeypatch.setitem(globals(), "HTML", HTML + b"<p>Request an Appointment</p>")
    transport(
        monkeypatch,
        lambda req: httpx.Response(
            200, json={"results": [HIT | {"url": "https://tg.example"}]}
        ),
    )
    d = run(configured, submit(configured))
    assert d["discovery"][0]["classification"] == "OFFICIAL_ORGANIZATION"
    assert d["discovery"][0]["assessment"]["outcome"] == "CONFIRMED_BRANCH"
    assert len(d["queries"]) == 1


def test_slash_variant_checks_budget_and_never_retries_denied():
    calls = []

    def get(url):
        if url.endswith("robots.txt"):
            return 404, {}, b""
        calls.append(url)
        if url.endswith("denied"):
            return 403, {}, b""
        if not url.endswith("/"):
            return 404, {}, b""
        return page(url)

    client = providers.PublicPages(get, lambda _: None)
    budget = providers.Budget(4, redirect_guard=lambda dest: classify.canonical(dest))
    assert client.get(URL, budget)[0] == URL + "/"
    assert budget.requests == 3
    with pytest.raises(providers.Failure, match="http_403"):
        client.get(URL + "/denied", budget)
    assert calls == [URL, URL + "/", URL + "/denied"]


def test_contact_intent_not_boosted_by_footer(configured):
    a = configured[1].facts["orthopedic", SITE][0]
    site = "tg.example"

    def assess(path, title):
        result = Result(
            title=title,
            rank=1,
            url="https://" + site + path,
            excerpt="Houston Contact 2815550100",
        )
        return classify.classify(a, result, "contact", known=site)

    assert not assess("/configs/main.php/unrelated", "Contact")["select"]
    assert not assess("/medication", "Safety and choices")["select"]
    assert (
        assess("/contact", "Test Group")["score"]
        > assess("/team", "Test Group")["score"]
    )


def test_doctor_profile_cannot_become_health_system(configured, monkeypatch):
    c, ws, db = configured
    a = ws.facts["orthopedic", SITE][0]
    profile = "Test Group Houston :: Clinic/Hospital Profile"
    entry = Result(url=URL, title=profile, excerpt=HIT["content"], rank=1)
    assert classify.classify(a, entry, "branch")["kind"] == "PROFESSIONAL_DIRECTORY"
    transport(monkeypatch, lambda req: httpx.Response(200, json={"results": [HIT]}))
    job = submit(configured)
    original = run(configured, job)
    pid = original["sources"][0]["facts"][0]["id"]
    with db:
        db.execute(
            "update discovery_results set title=?,classification='HEALTH_SYSTEM'",
            [profile],
        )
    current = c.get(BASE + "research/" + job["id"]).json()
    assert current["discovery"][0]["assessment"]["outcome"] == "PROBABLE_BRANCH"
    assert jobs.summary(db, ws.sha)[0]["matched"] == 0
    assert not any(f["check_type"] for f in current["sources"][0]["facts"])
    preview = c.post(
        BASE + "research/" + job["id"] + "/review/" + pid,
        json=dict(action="ACCEPT", revision=0, version=0, notes="test only"),
    ).json()
    assert preview["before"] == preview["after"] and not preview["saved"]


def test_regional_initials_require_full_name_and_brand(configured):
    a = configured[1].facts["orthopedic", SITE][0] | {
        "facility_name": "Example Clinical Group PLLC"
    }
    hit = Result(
        url="https://ecgtx.example",
        title="Example Clinical Group Houston TX | ECG",
        rank=2,
    )
    assert classify.classify(a, hit, "organization")["kind"] == "OFFICIAL_ORGANIZATION"
    assert (
        classify.classify(
            a,
            hit.model_copy(update={"title": "Example Clinical Group Houston TX"}),
            "organization",
        )["kind"]
        == "UNKNOWN"
    )


def test_hospitalist_title_is_not_a_health_system(configured):
    a = configured[1].facts["orthopedic", SITE][0]
    item = Result(
        url="https://doctors.example/houston", title="Hospitalists in Houston", rank=2
    )
    assert classify.classify(a, item, "branch")["kind"] != "HEALTH_SYSTEM"


def test_lagging_usage_does_not_restore_spent_credits(configured, monkeypatch):
    c, ws, db = configured
    counts = iter([0, 1, 3])

    def send(req):
        if req.method == "GET":
            return httpx.Response(
                200,
                json={
                    "key": {},
                    "account": {"plan_limit": 100, "plan_usage": next(counts)},
                },
            )
        return httpx.Response(200, json={"results": [HIT], "usage": {"credits": 1}})

    transport(monkeypatch, send)
    run(configured, submit(configured))
    assert [c.post(PATH + "/test").json()["balance"] for _ in range(3)] == [99, 99, 97]
