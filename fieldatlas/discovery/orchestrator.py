"""Autonomous discovery path in the existing research worker."""
import hashlib
import json
import re
import time
from uuid import uuid4
from urllib.parse import urlsplit

from ..integrations import credentials, ledger
from ..integrations.base import ProviderError, Search, Result
from ..research import jobs
from ..research.match import compare, words
from ..research.providers import Budget, Failure, EXCLUDED
from ..source import now
from ..workspace.state import log
from .classify import canonical, classify, queries, directory


def knowledge(ws, db, job):
    site = job["site"]
    d = ws.detail(db, job["specialty"], site)
    past = list(
        db.execute(
            """SELECT s.url,s.category,s.error,s.match_info,s.metadata,j.finished,dr.domain,dr.title FROM research_sources s
         JOIN research_jobs j ON s.job=j.id LEFT JOIN discovery_results dr ON dr.source=s.id
         WHERE j.snapshot=? AND j.site=? AND (dr.id IS NULL OR json_extract(dr.assessment,'$.outcome')='CONFIRMED_BRANCH' OR s.error IS NOT NULL)
         ORDER BY j.created DESC""",
            [ws.sha, site],
        )
    )
    accepted = dict(
        db.execute(
            """SELECT p.field,p.value FROM proposals p JOIN research_reviews v ON p.id=v.proposal
        JOIN research_sources s ON p.source=s.id JOIN research_jobs j ON j.id=s.job
        WHERE j.snapshot=? AND j.site=? AND v.decision='ACCEPT' AND p.field IN ('website','operating_name') ORDER BY v.seq""",
            [ws.sha, site],
        )
    )
    rejected = {
        r[0]
        for r in db.execute(
            """SELECT DISTINCT dr.canonical FROM discovery_results dr JOIN discovery_reviews v ON dr.id=v.result
        JOIN discovery_queries q ON dr.query_id=q.id JOIN research_jobs j ON q.job=j.id WHERE j.site=? AND v.decision='REJECT'""",
            [site],
        )
    }
    known = ""
    if accepted.get("website"):
        try:
            url = canonical(accepted["website"])
            if url not in rejected:
                known = urlsplit(url).hostname
        except Failure:
            pass
    if not known:
        name = words(ws.facts[job["specialty"], site][0]["facility_name"] or "")
        for ref in ws.seed.get((job["specialty"], site), []):
            if (
                ref["verification_status"] != "verified"
                or len(name) < 2
                or name != words(ref["source_name"])
            ):
                continue
            try:
                key = canonical(ref["source_url"])
            except Failure:
                continue
            if key not in rejected:
                known = urlsplit(key).hostname
                break
    return d, past, accepted.get("operating_name", ""), known, rejected


class Waterfall:
    def __init__(self, ws, db, client, job, opts):
        self.ws, self.db, self.client, self.job, self.opts = ws, db, client, job, opts
        self.jid = job["id"]
        self.cfg = ledger.settings(db)
        self.cred = credentials.read()
        self.start = time.monotonic()
        self.deadline = self.start + self.cfg.duration
        self.a = ws.facts[job["specialty"], job["site"]][0]
        self.shared = bool(
            db.execute(
                "SELECT count(distinct id)>1 FROM projection WHERE phone=?",
                [self.a["phone"]],
            ).fetchone()[0]
        )
        self.missing = set(opts["objectives"])
        self.errors = []
        self.seen = set()
        self.bad = set()
        self.rejected = set()
        self.domain = self.brand = ""
        self.requests = self.pages = self.success = 0
        self.limit = min(opts["pages"], self.cfg.limits[opts["mode"]][1])
        self.budget = Budget(6 * self.limit, cancelled=self.interrupted)
        self.blind = opts.get("blind", False)
        self.refresh = opts.get("refresh", False)
        self.pool = []

    def interrupted(self):
        cfg = ledger.settings(self.db)
        return (
            time.monotonic() > self.deadline
            or not jobs.active(self.db, self.jid)
            or cfg.stop
            or not cfg.enabled
        )

    def check(self):
        if self.interrupted():
            if time.monotonic() > self.deadline:
                raise ProviderError("TIMEOUT")
            raise ProviderError("CANCELLED")

    def stage(self, name):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.check()
            self.db.execute(
                "UPDATE discovery_runs SET stage=?,remaining=?,domain=?,updated=? WHERE job=?",
                [name, json.dumps(sorted(self.missing)), self.domain, now(), self.jid],
            )

    def existing(self):
        self.stage("CHECKING_EXISTING_EVIDENCE")
        if self.blind:
            return
        d, past, self.brand, self.domain, self.rejected = knowledge(
            self.ws, self.db, self.job
        )
        if not self.refresh:
            for k, key in (
                ("telephone", "telephone_status"),
                ("address", "public_address_status"),
            ):
                if d["account"][key] == "verified":
                    self.missing.discard(k)
            if self.domain:
                self.missing.discard("website")
        for row in past:
            if row["domain"] and directory(row["domain"], row["title"] or ""):
                continue
            try:
                key = canonical(row["url"])
            except Failure:
                continue
            if self.refresh:
                continue
            if row["error"]:
                self.bad.add(key)
            elif (
                not self.refresh
                and self.db.execute(
                    "SELECT 1 FROM research_cache WHERE url=? AND expires>?",
                    [row["url"], time.time()],
                ).fetchone()
            ):
                if key in self.rejected or not row["metadata"]:
                    continue
                self.seen.add(key)
                if (json.loads(row["match_info"]) or {}).get("outcome") == "BRANCH":
                    self.success += 1
                    if row["category"] in ("Practice", "Location") and not self.domain:
                        self.domain = urlsplit(key).hostname
                    for f in self.db.execute(
                        """SELECT DISTINCT field FROM proposals p JOIN research_sources s ON p.source=s.id
                          JOIN research_jobs j ON s.job=j.id WHERE j.site=? AND j.snapshot=? AND s.url=?
                          AND NOT EXISTS(SELECT 1 FROM research_reviews r WHERE r.proposal=p.id AND decision='REJECT')
                          AND (p.check_type IS NOT NULL OR p.field IN ('appointment','referral','insurance','website'))""",
                        [self.job["site"], self.ws.sha, row["url"]],
                    ):
                        self.missing.discard(
                            {
                                "appointment": "appointments",
                                "referral": "referrals",
                            }.get(f[0], f[0])
                        )

    def search(self, intent, text, domain):
        spec = Search(
            query=text,
            include=[domain] if domain else [],
            exclude=[] if domain else list(EXCLUDED),
            maximum=self.cfg.results,
        )
        key = hashlib.sha256(spec.model_dump_json().encode()).hexdigest()
        qid = uuid4().hex
        with self.db:
            self.db.execute(
                "INSERT INTO discovery_queries VALUES(?,?,?,?,?,?,?)",
                [qid, self.jid, intent, text, domain, now(), "SEARCHING"],
            )
        try:
            self.stage("SEARCHING")
            cache = self.db.execute(
                "SELECT payload FROM discovery_cache WHERE k=? AND expires>?",
                [key, time.time()],
            ).fetchone()
            if cache and not self.blind and not self.refresh:
                ledger.reserve(self.db, self.cred, "search", self.job, cached=True)
                hits = [Result.model_validate(x) for x in json.loads(cache[0])]
                state = "CACHE_HIT"
            else:
                for retry in range(3):
                    self.check()
                    if self.requests >= self.opts["credits"]:
                        raise ProviderError("BUDGET_EXHAUSTED")
                    try:
                        response, _ = ledger.request(
                            self.db, self.cred, spec, self.job, retry
                        )
                        self.requests += 1
                        break
                    except ProviderError as e:
                        if (
                            e.status not in ("TIMEOUT", "PROVIDER_UNAVAILABLE", "BUSY")
                            or retry == 2
                        ):
                            raise
                        if e.status != "BUSY":
                            self.requests += 1
                        if self.requests >= self.opts["credits"]:
                            raise
                        time.sleep(2**retry)
                hits = []
                for item in response.items:
                    try:
                        canonical(item.url)
                    except Failure:
                        continue
                    if re.search(r"tvly-|\S+@\S+", item.title, re.I):
                        continue
                    if re.search(r"tvly-|\S+@\S+", item.excerpt, re.I):
                        item = item.model_copy(update={"excerpt": ""})
                    hits.append(item)
                state = "COMPLETED"
                if not self.blind:
                    with self.db:
                        self.db.execute(
                            "INSERT OR REPLACE INTO discovery_cache VALUES(?,?,?)",
                            [
                                key,
                                time.time() + 86400,
                                json.dumps([r.model_dump() for r in hits]),
                            ],
                        )
        except ProviderError as e:
            with self.db:
                self.db.execute(
                    "UPDATE discovery_queries SET status=? WHERE id=?", [e.status, qid]
                )
            raise
        self.stage("CLASSIFYING_SOURCES")
        with self.db:
            self.db.execute(
                "UPDATE discovery_queries SET status=? WHERE id=?", [state, qid]
            )
            for hit in hits:
                key = canonical(hit.url)
                metrics = classify(
                    self.a,
                    hit,
                    intent,
                    self.domain,
                    self.brand,
                    key in self.bad,
                    self.shared,
                )
                rid = uuid4().hex
                disposition = (
                    "REJECTED"
                    if key in self.rejected
                    else "DUPLICATE"
                    if key in self.seen
                    else "CANDIDATE"
                    if metrics["select"]
                    else "LOW_RELEVANCE"
                )
                self.db.execute(
                    "INSERT INTO discovery_results VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        rid,
                        qid,
                        hit.url,
                        key,
                        hit.title,
                        metrics["domain"],
                        hit.rank,
                        hit.relevance,
                        metrics["kind"],
                        json.dumps(metrics),
                        disposition,
                        None,
                    ],
                )
                if disposition == "CANDIDATE":
                    self.pool.append((metrics["score"], rid, hit, key, metrics))

    def pick(self):
        self.pool.sort(key=lambda p: (-p[0], p[2].rank, p[3]))
        while self.pool:
            _, rid, hit, key, m = self.pool.pop(0)
            if (
                self.domain
                and m["domain"] != self.domain
                and m["outcome"] != "PROBABLE_BRANCH"
            ):
                with self.db:
                    self.db.execute(
                        "UPDATE discovery_results SET disposition='OTHER_DOMAIN' WHERE id=?",
                        [rid],
                    )
                continue
            if key not in self.seen:
                self.seen.add(key)
                return rid, hit, m
            with self.db:
                self.db.execute(
                    "UPDATE discovery_results SET disposition='DUPLICATE' WHERE id=?",
                    [rid],
                )

    def page(self, rid, hit, m):
        self.stage("RETRIEVING_PAGES")
        self.pages += 1
        with self.db:
            self.db.execute(
                "UPDATE research_jobs SET total=? WHERE id=?", [self.pages, self.jid]
            )
            self.db.execute(
                "UPDATE discovery_results SET disposition='SELECTED' WHERE id=?", [rid]
            )
        category = {
            "OFFICIAL_ORGANIZATION": "Practice",
            "OFFICIAL_BRANCH": "Location",
            "HEALTH_SYSTEM": "Health system",
            "GOVERNMENT_DIRECTORY": "Government",
        }.get(m["kind"], "Directory")
        page = match = err = None
        cached = False

        def guard(dest):
            key = canonical(dest)
            if key in self.rejected or (key in self.seen and key != canonical(hit.url)):
                raise Failure("duplicate_or_rejected_destination")

        self.budget.redirect_guard = guard
        try:
            page, cached = jobs.retrieve(
                self.db,
                self.client,
                hit.url,
                self.budget,
                self.refresh,
                lambda: self.stage("EXTRACTING_EVIDENCE"),
            )
            guard(page["url"])
            self.seen.add(canonical(page["url"]))
            if directory(urlsplit(page["url"]).hostname, page["title"]) and not m[
                "kind"
            ].endswith("DIRECTORY"):
                m.update(kind="THIRD_PARTY_DIRECTORY", authority=22)
                m["reasons"].append("Directory identified on retrieval")
                category = "Directory"
            self.stage("MATCHING_BRANCH")
            match = compare(self.a, page, self.shared)
            if self.brand and match["outcome"] != "BRANCH":
                alt = compare(self.a | {"facility_name": self.brand}, page, self.shared)
                if alt["outcome"] == "BRANCH":
                    match = alt
                    match["reasons"].append("Human-approved operating name")
                else:
                    match = compare(self.a, page, self.shared)
            branch = match["outcome"] == "BRANCH"
            # Initials and brand domains may share no literal token with a legal name.
            # Require full title identity, a matching branch and first-party context
            # on the retrieved home page. A directory listing cannot qualify.
            legal = words(self.a["facility_name"] or "")
            if (
                branch
                and m["kind"] == "UNKNOWN"
                and m["outcome"] != "CONFLICT"
                and not urlsplit(canonical(page["url"])).path
                and len(legal) >= 2
                and legal <= words(page["title"])
                and not re.search(
                    r"directory|reviews|find a doctor|best doctors", page["title"], re.I
                )
                and any(
                    f["field"] == "appointment"
                    and re.search(r"request|book|schedule|make", f["value"], re.I)
                    for f in page["facts"]
                )
            ):
                category = "Practice"
                m.update(kind="OFFICIAL_ORGANIZATION", authority=90)
                m["reasons"].append(
                    "Homepage title, branch address and appointment invitation agree"
                )
            addresses = [f for f in page["facts"] if f["field"] == "address"]
            if (
                "Suite conflict" in match["reasons"]
                or m["outcome"] == "CONFLICT"
                or (
                    m["outcome"] == "PROBABLE_BRANCH"
                    and len(addresses) == 1
                    and not match["address_agrees"]
                )
            ):
                m["outcome"] = "CONFLICT"
            elif branch:
                m["outcome"] = (
                    "CONFIRMED_BRANCH" if m["authority"] >= 72 else "PROBABLE_BRANCH"
                )
            elif not match["address_agrees"] and m["organization"] >= 65:
                m["outcome"] = "ORGANIZATION_ONLY"
            else:
                m["outcome"] = "AMBIGUOUS"
            m["reasons"] += ["Retrieved page"] + match["reasons"] + match["conflicts"]
            if m["outcome"] != "CONFIRMED_BRANCH":
                for fact in page["facts"]:
                    fact.update(check_type=None, verdict=None)
            if not page["facts"]:
                err = "no_supported_fields"
            else:
                self.success += 1
                if category in ("Practice", "Location") and m["outcome"] in (
                    "ORGANIZATION_ONLY",
                    "CONFIRMED_BRANCH",
                ):
                    self.domain = m["domain"]
                    self.missing.discard("website")
                    page["facts"].append(
                        dict(
                            field="website",
                            value=page["url"],
                            excerpt=page["title"] or page["url"],
                            method="Retrieved website candidate",
                            signal=None,
                            conflict=None,
                            check_type=None,
                            verdict=None,
                        )
                    )
                if m["outcome"] == "CONFIRMED_BRANCH":
                    for fact in page["facts"]:
                        if fact["field"] in ("address", "telephone") and (
                            fact["conflict"] or not fact["check_type"]
                        ):
                            continue
                        self.missing.discard(
                            {
                                "appointment": "appointments",
                                "referral": "referrals",
                            }.get(fact["field"], fact["field"])
                        )
                if m["outcome"] == "CONFLICT":
                    self.errors.append("BRANCH_CONFLICT")
        except ProviderError:
            raise
        except Exception as e:
            err = jobs.error(e)
        if err:
            self.errors.append(err)
        self.check()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.check()
            sid = jobs.store_page(
                self.db,
                self.jid,
                hit.url,
                category,
                page,
                match,
                err,
                cached,
                self.budget,
            )
            self.db.execute(
                "UPDATE discovery_results SET disposition=?,assessment=?,classification=?,source=? WHERE id=?",
                [
                    "FAILED" if err else "CACHED" if cached else "RETRIEVED",
                    json.dumps(m),
                    m["kind"],
                    sid,
                    rid,
                ],
            )

    def execute(self):
        self.existing()
        self.stage("GENERATING_QUERIES")
        for intent, text in queries(self.a, self.brand, self.opts["objectives"]):
            if (
                not self.missing
                or self.pages >= self.limit
                or self.requests >= self.opts["credits"]
            ):
                break
            if intent == "organization" and self.domain:
                continue
            if (
                intent not in ("organization", "branch", "contact")
                and intent not in self.missing
            ):
                continue
            if intent == "contact" and not {"telephone", "appointments"} & self.missing:
                continue
            self.search(intent, text, self.domain if intent != "organization" else "")
            for _ in range(2):
                if not self.missing or self.pages >= self.limit:
                    break
                candidate = self.pick()
                if not candidate:
                    break
                self.page(*candidate)
        while self.pages < self.limit and self.missing:
            candidate = self.pick()
            if not candidate:
                break
            self.page(*candidate)


def run_discovery(ws, db, client, job, opts):
    flow = Waterfall(ws, db, client, job, opts)
    try:
        flow.execute()
    except ProviderError as ex:
        flow.errors.append(ex.status)
    except Exception as ex:
        flow.errors.append(type(ex).__name__)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not jobs.active(db, flow.jid):
            return
        for _, rid, _, key, _ in flow.pool:
            db.execute(
                "UPDATE discovery_results SET disposition=? WHERE id=?",
                [
                    "DUPLICATE"
                    if key in flow.seen
                    else "NOT_NEEDED"
                    if not flow.missing
                    else "LIMIT_REACHED",
                    rid,
                ],
            )
        status = (
            "CANCELLED"
            if "CANCELLED" in flow.errors
            else "PARTIAL"
            if flow.success and (flow.missing or flow.errors)
            else "COMPLETED"
            if flow.success or not flow.missing
            else "FAILED"
        )
        pending = db.execute(
            "SELECT count(*) FROM proposals p JOIN research_sources s ON p.source=s.id WHERE s.job=?",
            [flow.jid],
        ).fetchone()[0]
        stage = (
            "BUDGET_EXHAUSTED"
            if "BUDGET_EXHAUSTED" in flow.errors
            else "AWAITING_REVIEW"
            if pending and status != "CANCELLED"
            else status
        )
        db.execute(
            "UPDATE discovery_runs SET stage=?,remaining=?,domain=?,updated=? WHERE job=?",
            [stage, json.dumps(sorted(flow.missing)), flow.domain, now(), flow.jid],
        )
        if status == "FAILED" and not flow.errors:
            flow.errors.append("NO_CREDIBLE_SOURCE")
        db.execute(
            """UPDATE research_jobs SET status=?,error=?,requests=?,failed=?,elapsed=?,finished=? WHERE id=?""",
            [
                status,
                ", ".join(dict.fromkeys(flow.errors)) or None,
                flow.budget.requests,
                flow.budget.failed,
                time.monotonic() - flow.start,
                now(),
                flow.jid,
            ],
        )
        log(db, "discovery", flow.jid, dict(stage=stage, errors=flow.errors))
