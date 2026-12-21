"""Reproducible paired simulations against the local, frozen driving matrix."""
from pathlib import Path
from contextlib import closing
from random import Random
from statistics import median
import json
import sqlite3
import sys
from ..markets import DATA
from ..markets.catalog import HOME, Catalog
from ..markets.expansion import Expansion, allocate, reconcile
from .optimizer import Day, Visit, Schedule
from .provider import Roads

MARKETS = {"Houston": HOME, "Austin": "city:4805000", "Seattle": "city:5363000"}
OUT = Path("outputs/planning")


def sample(db, market, provider):
    rows = db.execute(
        """select id,specialty,fit,lat,lon from projection join territory_sites using(id)
     where market=? and eligible and status='MATCHED'
     order by id,fit desc,target_count desc,observed desc,specialty""",
        [market],
    )
    distinct = {}
    for row in rows:
        distinct.setdefault((row["lat"], row["lon"]), dict(row))
    if len(distinct) < 9:
        raise ValueError("Need nine distinct eligible, mapped locations in " + market)
    rng = Random(604)
    points = rng.sample(list(distinct), min(20, len(distinct)))
    matrix = provider.request("matrix", points)
    days = []
    for trial in range(12):
        indices = rng.sample(range(len(points)), 9)
        sites = [distinct[points[i]] for i in indices[1:-1]]
        visits = [
            Visit(id=s["id"], specialty=s["specialty"], duration=25) for s in sites
        ]
        if trial % 2:
            visits[0].window = (550, 660)
            visits[1].window = (800, 910)
        day = Day(
            origin=points[indices[0]],
            destination=points[indices[-1]],
            visits=visits,
            hours=(510, 1050),
            breaks=[(720, 750)],
            maximum=7,
        )
        sub = [[matrix[i][j] for j in indices] for i in indices]
        days.append(
            dict(
                trial=trial,
                indices=indices,
                plan=day.model_dump(),
                methods=Schedule(day, sub).compare(sites),
            )
        )
    return dict(
        market=market, sites=[distinct[p] for p in points], matrix=matrix, days=days
    )


def summarize(days):
    result = {}
    for method in ("commercial", "nearest", "optimized"):
        all_rows = [d["methods"][method] for d in days]
        valid = [x for x in all_rows if x["feasible"]]
        pairs = [
            (d["methods"][method], d["methods"]["optimized"])
            for d in days
            if d["methods"][method]["feasible"]
            and d["methods"]["optimized"]["feasible"]
        ]
        stats = dict(feasible=len(valid), total=len(days), paired=len(pairs))
        for metric in ("drive", "km"):
            delta = [
                100 * (a[metric] - b[metric]) / a[metric] for a, b in pairs if a[metric]
            ]
            stats[metric] = dict(
                median=round(median(x[metric] for x in valid), 2) if valid else None,
                all_orders=round(median(x[metric] for x in all_rows), 2)
                if all(metric in x for x in all_rows)
                else None,
                improvement=round(median(delta), 2) if delta else None,
                worse=sum(x < 0 for x in delta),
                ties=delta.count(0),
                worst=round(min(delta), 2) if delta else None,
            )
        result[method] = stats
    return result


def replay(path):
    """Re-evaluate recorded days without a live workspace or a road installation."""
    data = json.loads(path.read_text())
    results = []
    for name, sample_data in data["samples"].items():
        matrix = sample_data["matrix"]
        for d in sample_data["days"]:
            indices = d["indices"]
            sites = [sample_data["sites"][i] for i in indices[1:-1]]
            day = Day.model_validate(d["plan"])
            if [s["id"] for s in sites] != [v.id for v in day.visits]:
                raise ValueError("Visit and matrix identities differ")
            sub = [[matrix[i][j] for j in indices] for i in indices]
            actual = Schedule(day, sub).compare(sites)
            if actual != d["methods"]:
                raise ValueError(f"Changed route for {name} trial {d['trial']}")
            results.append(dict(methods=actual))
    return summarize(results)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--replay":
        print(json.dumps(replay(Path(sys.argv[2])), indent=2))
        return
    provider = Roads()
    c = Catalog(DATA / "national.duckdb")
    OUT.mkdir(parents=True, exist_ok=True)
    with closing(
        sqlite3.connect(f"file:{DATA}/workspace.sqlite?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        samples = {name: sample(db, k, provider) for name, k in MARKETS.items()}
    summary = {name: summarize(s["days"]) for name, s in samples.items()}
    summary["Overall"] = summarize([d for s in samples.values() for d in s["days"]])
    reports = dict(
        benchmark=dict(
            seed=604, cms=c.meta["sha256"], roads=provider.meta, samples=samples
        ),
        summary=summary,
        houston=reconcile(c),
        expansion={
            s: allocate(c, Expansion(strategy=s))
            for s in ("balanced", "regional", "opportunity", "concentrated")
        },
    )
    for name, content in reports.items():
        (OUT / (name + ".json")).write_text(json.dumps(content, indent=2) + "\n")
    print(json.dumps(summary["Overall"], indent=2))


if __name__ == "__main__":
    main()
