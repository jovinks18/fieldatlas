"""Run a reproducible, URL-seeded pilot with the development server stopped."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from statistics import median
import sys

from . import jobs
from .providers import PublicPages
from .quality import workspace, measure, baseline, OUT


def report(ws, db):
    details = []
    for r in jobs.summary(db, ws.sha):
        r["results"] = jobs.source_details(db, r["id"])
        details.append(r)
    pilot = [r for r in details if r["batch"] == "pilot"]
    sources = [s for r in pilot for s in r["results"] if s["metadata"]]
    facts = [f for s in sources for f in s["facts"]]
    metrics = dict(
        organizations=len({r["site"].split("-")[0] for r in pilot}),
        jobs=Counter(r["status"] for r in pilot),
        sources=len(sources),
        fields=Counter(f["field"] for f in facts),
        proposals=len(facts),
        decisions=Counter(f["status"] for f in facts),
        signals=sum(bool(f["signal"]) for f in facts),
        flags=sum(bool(f["conflict"]) for f in facts),
        flagged_sites=sum(bool(r["conflicts"]) for r in pilot),
        matching=Counter(s["match_info"]["outcome"] for s in sources),
        address_overlap=sum(s["match_info"]["address_agrees"] for s in sources),
        phone_overlap=sum(s["match_info"]["phone_agrees"] for s in sources),
        seconds=round(sum(r["elapsed"] or 0 for r in pilot), 2),
        median_seconds=round(
            median([r["elapsed"] for r in pilot if r["elapsed"] is not None] or [0]), 2
        ),
        requests=sum(r["requests"] for r in pilot),
        failed=sum(r["failed"] for r in pilot),
        usd=sum(r["cost"] for r in pilot),
        tokens=sum(r["tokens"] for r in pilot),
    )
    out = dict(
        before=baseline(ws), after=measure(ws, db), metrics=metrics, jobs=details
    )
    (OUT / "evaluation.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(metrics, indent=2))


def main():
    ws = workspace()
    baseline(ws)
    with closing(ws.open()) as db:
        if "pilot" in sys.argv:
            client = PublicPages()
            with db:
                for x in json.loads(Path("config/research_sources.json").read_text()):
                    if db.execute(
                        "SELECT 1 FROM research_jobs WHERE snapshot=? AND site=? AND batch=?",
                        [ws.sha, x["site"], x["cohort"]],
                    ).fetchone():
                        continue
                    jobs.enqueue(
                        db,
                        ws,
                        x["site"],
                        x["specialty"],
                        dict(
                            urls={x["url"]: x["category"]},
                            provider="manual",
                            limit=10,
                            usd=0,
                        ),
                        x["cohort"],
                    )
            while job := jobs.acquire(db, ws, batches=True):
                print(job["site"], flush=True)
                jobs.run(ws, db, client, job)
        report(ws, db)


if __name__ == "__main__":
    main()
