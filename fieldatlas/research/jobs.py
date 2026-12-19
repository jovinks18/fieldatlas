"""Single local worker. Never hold a write transaction during remote I/O."""
from contextlib import closing
import json
import time
from uuid import uuid4

from ..source import now
from ..workspace.state import log
from .providers import Budget, Failure, PublicPages, discover, validate, CATEGORIES
from .extract import extract, augment
from .match import compare


def enqueue(db, ws, site, specialty, options, batch=None):
    if (specialty, site) not in ws.facts:
        raise ValueError("Unknown location")
    job = uuid4().hex
    db.execute(
        """INSERT INTO research_jobs(id,snapshot,site,specialty,status,options,created,batch)
                VALUES(?,?,?,?,'QUEUED',?,?,?)""",
        [job, ws.sha, site, specialty, json.dumps(options), now(), batch],
    )
    log(db, "queue", job, site)
    return job


def acquire(db, ws, batches=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        job = db.execute(
            "SELECT * FROM research_jobs WHERE status='QUEUED' AND snapshot=? AND (NOT ? OR batch IS NOT NULL) ORDER BY created LIMIT 1",
            [ws.sha, batches],
        ).fetchone()
        if job:
            db.execute(
                "UPDATE research_jobs SET status='RUNNING',started=? WHERE id=?",
                [now(), job["id"]],
            )
            return dict(job)


def reset(db, sha):
    with db:
        db.execute(
            """UPDATE research_jobs SET status='PARTIAL',error='Interrupted. Review retained results and retry.',finished=?
                      WHERE status='RUNNING'""",
            [now()],
        )
        db.execute(
            """UPDATE research_jobs SET status='CANCELLED',error='Snapshot changed',finished=?
                     WHERE status='QUEUED' AND snapshot<>?""",
            [now(), sha],
        )


def cancel(db, job):
    changed = db.execute(
        """UPDATE research_jobs SET status='CANCELLED',finished=? WHERE id=?
                     AND status IN ('QUEUED','RUNNING')""",
        [now(), job],
    ).rowcount
    if changed:
        log(db, "cancel", job, {})
    return changed


def active(db, job):
    return (
        db.execute("SELECT status FROM research_jobs WHERE id=?", [job]).fetchone()[0]
        == "RUNNING"
    )


def error(ex):
    return str(ex) if isinstance(ex, Failure) else type(ex).__name__


def retrieve(db, client, url, budget):
    validate(url)
    entry = db.execute(
        "SELECT payload FROM research_cache WHERE url=? AND expires>?",
        [url, time.time()],
    ).fetchone()
    if entry:
        return json.loads(entry[0]), True
    dest, body = client.get(url, budget)
    page = extract(dest, body)
    with db:
        db.execute(
            "INSERT OR REPLACE INTO research_cache VALUES(?,?,?)",
            [url, time.time() + 86400, json.dumps(page)],
        )
    return page, False


def run(ws, db, client, job):
    jid = job["id"]
    opts = json.loads(job["options"])
    budget = Budget(opts["limit"], opts["usd"])
    budget.cancelled = lambda: not active(db, jid)
    started = time.monotonic()
    failures = []
    good = 0
    try:
        site = dict(
            db.execute(
                "SELECT * FROM projection WHERE id=? and specialty=?",
                [job["site"], job["specialty"]],
            ).fetchone()
        )
        a = ws.facts[job["specialty"], job["site"]][0]
        shared = db.execute(
            "SELECT count(distinct id)>1 FROM projection WHERE phone=?", [site["phone"]]
        ).fetchone()[0]
        urls = discover(site, opts["urls"], budget, opts["provider"])
        with db:
            db.execute("UPDATE research_jobs SET total=? WHERE id=?", [len(urls), jid])
        for url, category in urls:
            if not active(db, jid):
                break
            page = match = None
            cached = False
            err = None
            try:
                page, cached = retrieve(db, client, url, budget)
                if category in ("Practice", "Location"):
                    page["facts"].append(
                        dict(
                            field="website",
                            value=page["url"],
                            excerpt=page["title"] or page["url"],
                            method="Operator-classified source",
                            signal=None,
                        )
                    )
                if opts.get("model"):
                    try:
                        augment(page, budget)
                    except Exception as ex:
                        err = error(ex)
                match = compare(a, page, shared)
                if not any(
                    f["field"] not in ("website", "page_title") for f in page["facts"]
                ):
                    err = "no_supported_fields"
                else:
                    good += 1
            except Exception as ex:
                err = error(ex)
            if err:
                failures.append(err)
            with db:
                db.execute("BEGIN IMMEDIATE")
                if not active(db, jid):
                    break
                sid = uuid4().hex
                facts = page.pop("facts") if page and match else []
                db.execute(
                    "INSERT INTO research_sources VALUES(?,?,?,?,?,?,?,?)",
                    [
                        sid,
                        jid,
                        url,
                        category,
                        json.dumps(page if match else None),
                        json.dumps(match),
                        err,
                        cached,
                    ],
                )
                for f in facts:
                    db.execute(
                        "INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?,?)",
                        [
                            uuid4().hex,
                            sid,
                            f["field"],
                            f["value"],
                            f["excerpt"],
                            f["method"],
                            json.dumps(f["signal"]),
                            f["conflict"],
                            f["check_type"],
                            f["verdict"],
                        ],
                    )
                db.execute(
                    "UPDATE research_jobs SET done=done+1,requests=?,failed=?,cost=?,tokens=? WHERE id=?",
                    [budget.requests, budget.failed, budget.cost, budget.tokens, jid],
                )
    except Exception as ex:
        failures.append(error(ex))
    status = ("PARTIAL" if good else "FAILED") if failures else "COMPLETED"
    with db:
        db.execute(
            """UPDATE research_jobs SET requests=?, failed=?,tokens=?,cost=?,elapsed=? WHERE id=?""",
            [
                budget.requests,
                budget.failed,
                budget.tokens,
                budget.cost,
                time.monotonic() - started,
                jid,
            ],
        )
        db.execute(
            """UPDATE research_jobs SET status=?,error=?,finished=? WHERE id=? AND status='RUNNING'""",
            [status, ", ".join(failures) or None, now(), jid],
        )
        log(
            db,
            "research",
            jid,
            dict(
                status=db.execute(
                    "SELECT status FROM research_jobs WHERE id=?", [jid]
                ).fetchone()[0],
                errors=failures,
            ),
        )


def worker(ws, stop):
    client = PublicPages()
    with closing(ws.open()) as db:
        while not stop.is_set():
            job = acquire(db, ws)
            if job:
                run(ws, db, client, job)
            else:
                stop.wait(0.7)


def summary(db, sha):
    return [
        dict(r)
        for r in db.execute(
            """SELECT j.*,a.name,a.address,
       count(p.id) proposals,count(p.conflict) conflicts,count(distinct s.id) sources,
       count(p.id) FILTER(WHERE NOT EXISTS (SELECT 1 FROM research_reviews r WHERE r.proposal=p.id
                 AND decision IN ('ACCEPT','REJECT'))) pending
       FROM research_jobs j JOIN projection a ON a.id=j.site AND a.specialty=j.specialty
       LEFT JOIN research_sources s ON j.id=s.job LEFT JOIN proposals p ON p.source=s.id
       WHERE j.snapshot=? GROUP BY j.id ORDER BY j.created DESC""",
            [sha],
        )
    ]


def source_details(db, job):
    result = []
    for row in db.execute(
        "SELECT * FROM research_sources WHERE job=? ORDER BY rowid", [job]
    ):
        item = dict(row)
        item["priority"] = CATEGORIES.index(item["category"]) + 1
        for k in ("metadata", "match_info"):
            item[k] = json.loads(item[k])
        item["facts"] = []
        for p in db.execute(
            "SELECT * FROM proposals WHERE source=? ORDER BY check_type IS NULL,conflict IS NULL,rowid",
            [row["id"]],
        ):
            fact = dict(p)
            fact["signal"] = json.loads(p["signal"])
            fact["history"] = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM research_reviews WHERE proposal=? ORDER BY seq DESC",
                    [p["id"]],
                )
            ]
            fact["status"] = (
                fact["history"][0]["decision"] if fact["history"] else "PENDING"
            )
            item["facts"].append(fact)
        result.append(item)
    return result
