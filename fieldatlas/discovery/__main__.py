"""Explicitly invoked local tools. No CLI argument accepts a secret."""
from contextlib import closing
from datetime import datetime
from types import SimpleNamespace
from pathlib import Path
from statistics import median
import json
import os
import sys
from urllib.parse import urlsplit
from ..integrations import ledger
from ..integrations.base import ProviderError
from ..research.quality import workspace
from ..research import jobs
from ..research.providers import PublicPages, Failure
from . import service
from .classify import queries, classify

OUT = Path("outputs/discovery")


def select(db):
    """Stratify on prior coverage, multi-site status and conflicts. Never use a URL."""
    chosen = []
    seen = set()
    for target in ("orthopedic", "gastroenterology", "cardiology"):
        rows = [
            dict(x)
            for x in db.execute(
                """SELECT p.*,EXISTS(SELECT 1 FROM research_jobs j
        WHERE j.site=p.id AND j.batch='pilot') prior FROM projection p WHERE eligible AND specialty=?
        ORDER BY fit DESC,id""",
                [target],
            )
        ]
        for condition in (
            lambda r: r["readiness"] == "HOLD",
            lambda r: r["prior"],
            lambda r: not r["prior"] and r["branches"] > 1,
            lambda r: not r["prior"],
            lambda r: True,
        ):
            eligible = [r for r in rows if r["org"] not in seen]
            r = next(
                (r for r in eligible if condition(r)), eligible[0] if eligible else None
            )
            if r:
                seen.add(r["org"])
                chosen.append(r)
    return chosen


def manual_audit(db, ws):
    """Read-only review of prior M4 pages. Never fed to pilot selection or search."""
    output = []
    for job in db.execute(
        "SELECT * FROM research_jobs WHERE batch='pilot' AND snapshot=? ORDER BY site",
        [ws.sha],
    ):
        a = ws.facts[job["specialty"], job["site"]][0]
        shared = db.execute(
            "SELECT count(distinct id)>1 FROM projection WHERE phone=?", [a["phone"]]
        ).fetchone()[0]
        for s in jobs.source_details(db, job["id"]):
            result = dict(
                site=job["site"],
                name=a["facility_name"],
                specialty=job["specialty"],
                manual_job=job["id"],
                unexecuted_queries=list(queries(a))[:4],
                url=s["url"],
                error=s["error"],
                retrieval=s["metadata"],
                historical_match=s["match_info"],
                proposals=[
                    {k: f[k] for k in ("id", "field", "excerpt", "conflict", "status")}
                    for f in s["facts"]
                ],
            )
            if s["metadata"]:
                # No simulated provider snippet, rank or relevance. Use just the retained title and URL.
                page = SimpleNamespace(
                    title=s["metadata"]["title"], url=s["metadata"]["url"], excerpt=""
                )
                try:
                    result["title_and_url_only"] = classify(
                        a, page, "branch", shared=shared
                    )
                except Failure:
                    result["restricted"] = True
            output.append(result)
    return output


def report(db, ws):
    OUT.mkdir(exist_ok=True, parents=True)
    cohort = select(db)
    dry = [
        dict(
            site=r["id"],
            organization=r["name"],
            address=r["address"],
            specialty=r["specialty"],
            queries=list(queries(ws.facts[r["specialty"], r["id"]][0]))[:4],
        )
        for r in cohort
    ]
    batch = db.execute(
        "SELECT id FROM discovery_batches WHERE blind AND snapshot=? ORDER BY created DESC LIMIT 1",
        [ws.sha],
    ).fetchone()
    details = []
    if batch:
        for j in jobs.summary(db, ws.sha):
            if j["discovery_batch"] != batch[0]:
                continue
            trace = service.trace(db, j["id"])
            # Compare only after discovery. Approval of a contact does not certify a domain.
            refs = {
                urlsplit(x["source_url"]).hostname
                for x in ws.seed.get((j["specialty"], j["site"]), [])
                if x["verification_status"] == "verified"
            }
            refs.discard(None)
            details.append(
                dict(
                    job=j,
                    queries=service.queries_for(db, j["id"]),
                    results=trace,
                    references=sorted(refs),
                    overlap=sorted(
                        {x["domain"] for x in trace}
                        & {r.removeprefix("www.") for r in refs}
                    ),
                    usage=[
                        dict(u)
                        for u in db.execute(
                            "SELECT * FROM provider_usage WHERE job=? ORDER BY epoch",
                            [j["id"]],
                        )
                    ],
                )
            )
    runs = [d["job"] for d in details]
    urls = [r for d in details for r in d["results"]]
    total = lambda k: sum(j[k] or 0 for j in runs)
    elapsed = [j["elapsed"] for j in runs if j["elapsed"] is not None]
    signals = db.execute(
        """SELECT count(*) FROM proposals p JOIN research_sources s ON s.id=p.source
        JOIN discovery_runs d ON d.job=s.job WHERE d.batch=? AND p.signal!='null'""",
        [batch[0] if batch else None],
    ).fetchone()[0]
    actual = [j["reported"] for j in runs if j["reported"] is not None]
    times = [datetime.fromisoformat(j["started"]) for j in runs if j["started"]]
    ends = [datetime.fromisoformat(j["finished"]) for j in runs if j["finished"]]
    summary = dict(
        attempted=len({j["site"].split("-")[0] for j in runs if j["started"]}),
        generated=sum(len(d["queries"]) for d in details),
        executed=total("searches"),
        candidates=len(urls),
        domains=len({r["domain"] for r in urls}),
        official_candidates=len(
            {r["domain"] for r in urls if r["classification"].startswith("OFFICIAL")}
        ),
        branch_pages=sum(
            r["assessment"]["outcome"] == "CONFIRMED_BRANCH" for r in urls
        ),
        retrieved=total("retrieved"),
        proposals=total("proposals"),
        workflow_signals=signals,
        flags=total("conflicts"),
        failures=sum(j["status"] == "FAILED" for j in runs),
        partial=sum(j["status"] == "PARTIAL" for j in runs),
        jobs_with_errors=sum(bool(j["error"]) for j in runs),
        median_seconds=median(elapsed) if elapsed else None,
        total_worker_seconds=sum(elapsed),
        wall_seconds=(max(ends) - min(times)).total_seconds()
        if times and len(ends) == len(runs)
        else None,
        requests_without_credit_report=sum(
            u["actual"] is None and not u["cached"] for d in details for u in d["usage"]
        ),
        estimated_credits=total("estimated"),
        reported_credits=sum(actual) if actual else None,
        estimated_usd_per_account=total("estimated") * ledger.PRICE / len(elapsed)
        if elapsed
        else None,
    )
    result = dict(
        snapshot=ws.sha,
        live_batch=batch[0] if batch else None,
        metrics=summary,
        planned_only=dry,
        traces=details,
        historical_manual_pages_only=manual_audit(db, ws),
    )
    (OUT / "report.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(summary, indent=2))
    print(
        "outputs/discovery/report.json",
        "Live batch recorded" if batch else "Planning only. No live pilot.",
    )
    return result


def pilot(db, ws, credits=4):
    if not 1 <= credits <= 4:
        raise ProviderError("Pilot credits per site must be between 1 and 4.")
    cohort = select(db)
    if len(cohort) != 15:
        raise ProviderError("INSUFFICIENT_COHORT")
    if db.execute(
        "SELECT 1 FROM discovery_batches WHERE blind AND snapshot=?", [ws.sha]
    ).fetchone():
        raise ProviderError(
            "Pilot already recorded for this release. Use discovery-report."
        )
    info = ledger.validate(db)
    if info["error"] or not info["ready"]:
        raise ProviderError(info["error"] or "No verified plan allowance")
    targets = {r["id"]: r["specialty"] for r in cohort}
    plan = service.Plan(
        ids=list(targets), credits=credits, permitted=True, refresh=True
    )
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM discovery_batches WHERE blind AND snapshot=?", [ws.sha]
        ).fetchone():
            raise ProviderError(
                "Pilot already recorded for this release. Use discovery-report."
            )
        service.enqueue(db, ws, plan, targets, blind=True)
    client = PublicPages()
    while job := jobs.acquire(db, ws, discovery_batch=plan.token):
        jobs.run(ws, db, client, job)
    report(db, ws)


def main(cmd):
    ws = workspace()
    with closing(ws.open()) as db:
        if cmd == "pilot":
            cap = os.environ.get("PILOT_CREDITS_PER_SITE", "4")
            if cap not in ("1", "2", "3", "4"):
                raise ProviderError("PILOT_CREDITS_PER_SITE must be 1, 2, 3 or 4.")
            maximum = 15 * int(cap)
            print(
                f"Opt-in blind pilot · up to {maximum} basic search credits (${maximum*ledger.PRICE:.2f} pay-as-you-go equivalent), plus non-search usage validation.",
                flush=True,
            )
            pilot(db, ws, int(cap))
        elif cmd == "report":
            report(db, ws)
        elif cmd == "usage":
            print(
                json.dumps(
                    [
                        dict(r)
                        for r in db.execute(
                            "SELECT * FROM provider_usage ORDER BY epoch DESC"
                        )
                    ],
                    indent=2,
                )
            )
        else:
            if cmd == "check":
                print("GET /usage · 0 estimated search credits")
            result = ledger.validate(db) if cmd == "check" else ledger.status(db)
            print(json.dumps(result, indent=2))
            if cmd == "check" and (result["status"] != "CONNECTED" or result["error"]):
                raise SystemExit(1)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except ProviderError as ex:
        raise SystemExit(ex.status)
