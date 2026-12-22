"""Reproducible national market comparison using only the local index."""
from contextlib import closing
from pathlib import Path
import json
from statistics import median
import tempfile
from time import perf_counter
from .catalog import Catalog
from . import DATA
from .territory import prepare
from ..workspace.queries import Filters, query
from ..workspace.state import Workspace

CITIES = (
    "Houston, TX",
    "Dallas, TX",
    "Austin, TX",
    "San Francisco, CA",
    "Los Angeles, CA",
    "San Diego, CA",
    "New York, NY",
    "Miami, FL",
    "Chicago, IL",
    "Boston, MA",
    "Atlanta, GA",
    "Seattle, WA",
)


def timing(fn):
    start = perf_counter()
    value = fn()
    return value, round((perf_counter() - start) * 1000, 2)


def comparison(c):
    keys = []
    for city in CITIES:
        match = [m["key"] for m in c.search(city, "city") if m["label"] == city]
        if len(match) != 1:
            raise ValueError("Unresolved city " + city)
        keys.extend(match)
    return c.rank(keys=keys)["items"]


def table(items):
    result = [
        "| US rank | Market | Score | Eligible sites | Groups | High fit | Land mi² | Sites / 100 mi² | Multi-site | Complete |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in items:
        result.append(
            f'| {r["rank"]} | {r["label"]} | {r["score"]:.2f} | {r["eligible"]} | {r["orgs"]} | {r["high_count"]} | {r["area"]:.1f} | {r["density"]:.2f} | {r["multi"]} | {r["complete"]:.1%} |'
        )
    return result


def report(data, out):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        ws = Workspace(data, Path(tmp) / "validate.sqlite")
        c = ws.catalog
        selected = comparison(c)
        top = c.rank(limit=20)["items"]
        measurements = {}
        for name, fn in [
            ("Search", lambda: c.search("New York")),
            ("Top 20", lambda: c.rank(limit=20)),
            ("12-market comparison", lambda: c.rank(keys=[r["key"] for r in selected])),
        ]:
            measurements[name] = median(timing(fn)[1] for _ in range(11))
        times = []
        with closing(ws.open()) as db:
            for r in selected:
                key = r["key"]

                def load():
                    prepare(ws, db, key)
                    return query(db, Filters(market=key, specialty="all"), True)

                cold, ms = timing(load)
                warm, repeat = timing(load)
                items = cold["items"]
                if (
                    cold != warm
                    or len(items) != r["eligible"]
                    or len({s["org"] for s in items}) != r["orgs"]
                    or sum(s["fit"] >= c.high for s in items) != r["high_count"]
                ):
                    raise RuntimeError("Aggregate and territory mismatch for " + key)
                times.append(dict(city=r["label"], initial_ms=ms, cached_ms=repeat))
        measurements["First territory"] = round(
            median(r["initial_ms"] for r in times), 2
        )
        measurements["Cached territory"] = round(
            median(r["cached_ms"] for r in times), 2
        )
        audit = c.query(
            "select disposition,sum(n) as n from audit group by disposition order by 1"
        )
        totals = c.query(
            "select count(*) sites,count(distinct org_pac_id) groups_total,count(distinct adrs_id) locations from sites"
        )[0]
        scopes = c.query(
            """select kind,count(*) as markets,count(n.key) as ranked,sum(g.offices) as covered,
          sum(m.eligible) as eligible from markets g left join measures m using(key)
          left join normalized n on n.key=g.key and n.specialty=m.specialty
          where coalesce(m.specialty,'all')='all' group by kind order by kind"""
        )
        size = c.path.stat().st_size
        payload = dict(
            snapshot=ws.sha,
            release=c.meta["release"],
            source=c.meta["origin"],
            rows=c.meta["source_rows"],
            audit=audit,
            totals=totals,
            bytes=size,
            coverage=scopes,
            settings=c.conf,
            median_ms=measurements,
            territory_timings=times,
            comparison=selected,
            top20=top,
        )
        (out / "results.json").write_text(json.dumps(payload, indent=2))
        lines = [
            "# Market Explorer · National validation",
            "",
            f'CMS {c.meta["release"]} · {c.meta["source_rows"]:,} records · {totals["groups_total"]:,} groups · {totals["locations"]:,} address IDs · {totals["sites"]:,} group-locations · {size/2**20:.1f} MiB national index.',
            "",
            "Balanced scenario across all three target specialties. Each eligible group-location counts once. A city area combines whole ZIP catchments assigned to the Census place with the largest land overlap. These are estimates, distinct from municipal limits, postal names and metros. New York includes multiple boroughs.",
            "",
            "## Requested markets",
            "",
            *table(selected),
            "",
            "## Top 20 city areas",
            "",
            *table(top),
            "",
            "## Measured local latency",
            "",
            "Median milliseconds for 11 warm catalogue calls or the 12 selected territories using a fresh isolated projection cache. Excludes network and rendering.",
            "",
        ]
        lines.extend(f"- {k} · {v:.2f} ms" for k, v in measurements.items())
        lines += [
            "",
            "## Geography coverage",
            "",
            "| Level | Searchable | Scored | CMS group-locations | Eligible |",
            "|---|---:|---:|---:|---:|",
        ]
        lines.extend(
            f'| {s["kind"]} | {s["markets"]:,} | {s["ranked"]:,} | {s["covered"]:,} | {s["eligible"]:,} |'
            for s in scopes
        )
        lines += [
            "",
            "Counts overlap across geographic levels. See [methodology and sources](../../reference/MILESTONE_5C.md) and [full results](results.json).",
        ]
        (out / "report.md").write_text("\n".join(lines) + "\n")
        print("\n".join(lines))
        c.db.close()


if __name__ == "__main__":
    report(DATA, Path("outputs/markets"))
