"""Allocate one city area per rep, using CMS group-location and group identities."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
from typing import Literal
from pydantic import Field
from ..workspace.queries import Target
from ..workspace.verification import Body, check
from .scores import qualifying, SQL, copy_rows
from .catalog import HOME

CITY = "city:4835000"


class Expansion(Body):
    existing: list[str] = Field(default=[HOME], max_length=50)
    reps: int = Field(7, ge=1, le=50)
    specialties: list[Target] = Field(
        default=["orthopedic", "cardiology", "gastroenterology"],
        min_length=1,
        max_length=3,
    )
    minimum_orgs: int = Field(1, ge=1, le=100000)
    minimum: int = Field(20, ge=1, le=100000)
    states: list[str] = Field(default=[], max_length=60)
    strategy: Literal[
        "balanced", "concentrated", "opportunity", "regional"
    ] = "balanced"


@lru_cache(maxsize=2)
def universe(c):
    with closing(c.db.cursor()) as db:
        records = list(qualifying(db, c.cfg))
    sites = c.query(
        """select s.id,s.org_pac_id,s.facility_name,s.adr_ln_1,s.adr_ln_2,s.city,s.state,s.zip_code,
      list(m.key order by m.key) as scopes
      from sites s join membership m using(id) where s.id in (select unnest(?))
      group by all order by s.id""",
        [sorted({r[0] for r in records})],
    )
    return records, sites


def scope(s, level):
    return next((k for k in s["scopes"] if k.startswith(level + ":")), None)


def reconcile(c):
    postal, city = [], []
    shared = 0
    for s in universe(c)[1]:
        a, b = HOME in s["scopes"], CITY in s["scopes"]
        if a and b:
            shared += 1
        elif a or b:
            place = scope(s, "city")
            reason = (
                "Postal city " + s["city"]
                if b
                else c.query("select label from markets where key=?", [place])[0][
                    "label"
                ]
                if place
                else "No assigned Census place"
            )
            (postal if a else city).append(dict(s, reason=reason))
    return dict(
        shared=shared,
        postal_only=postal,
        city_only=city,
        postal=shared + len(postal),
        city=shared + len(city),
    )


@lru_cache(maxsize=24)
def ranked(c, targets, scenario):
    with closing(c.db.cursor()) as db:
        if 1 < len(targets) < len(c.cfg["specialties"]):
            # Recompute the peer distribution for the union, without changing the release.
            db.execute(
                "create temp table qualifying(id varchar,specialty varchar,fit double)"
            )
            copy_rows(db, "qualifying", (r for r in universe(c)[0] if r[1] in targets))
            db.execute(
                (SQL / "market_factors.sql")
                .read_text()
                .replace("CREATE OR REPLACE TABLE", "CREATE TEMP TABLE")
            )
        return c.rank(
            "city",
            targets[0] if len(targets) == 1 else "all",
            scenario,
            limit=100000,
            cursor=db,
        )


def allocate(c, p):
    targets = tuple(sorted(set(p.specialties)))
    existing = set(p.existing)
    markets = c.query(
        "select key,label,kind,state,offices from markets where key in (select unnest(?)) order by key",
        [sorted(existing)],
    )
    check(len(markets) == len(existing), "Unknown existing market", 422)
    states = {s.upper() for s in p.states}
    check(
        states
        <= {
            r["state"] for r in c.query("select state from markets where kind='state'")
        },
        "Use state abbreviations",
        422,
    )
    local = {r["state"] for r in markets if r["state"]}
    reserved = {k for k in existing if k.startswith("metro:")}
    # Even a ZIP with zero eligible groups can occupy part of a metro.
    if existing:
        for r in c.query(
            """select distinct s.state, m.key from membership a join sites s using(id)
            left join membership m on m.id=a.id and m.key like 'metro:%'
            where a.key in (select unnest(?))""",
            [sorted(existing)],
        ):
            local.add(r["state"])
            if r["key"]:
                reserved.add(r["key"])
    cities = defaultdict(dict)
    metros = defaultdict(set)
    taken = {}
    records, sites = universe(c)
    eligible = {sid for sid, t, _ in records if t in targets}
    for s in sites:
        city, metro = scope(s, "city"), scope(s, "metro")
        current = existing.intersection(s["scopes"])
        if s["id"] not in eligible:
            continue
        if current:
            taken[s["id"]] = s["org_pac_id"]
        if city:
            cities[city][s["id"]] = s["org_pac_id"]
            if metro:
                metros[city].add(metro)
    regional = p.strategy == "regional"
    check(
        not regional or local,
        "Regional expansion needs an existing market with a known state",
        422,
    )
    ranking = ranked(c, targets, "balanced" if regional else p.strategy)
    candidates = [
        m
        for m in ranking["items"]
        if m["score"] is not None
        and m["eligible"] >= p.minimum
        and m["orgs"] >= p.minimum_orgs
        and (not states or m["state"] in states)
    ]
    if regional:
        candidates.sort(key=lambda m: m["state"] not in local)
    assigned = set()
    orgs = set(taken.values())
    previous = orgs.copy()
    skipped = []
    picks = []
    for m in candidates:
        key = m["key"]
        overlap = cities[key].keys() & taken.keys()
        common = metros[key] & reserved
        if key in existing or common or overlap:
            skipped.append(
                dict(label=m["label"], sites=len(overlap), shared_metros=sorted(common))
            )
            continue
        if len(picks) >= p.reps:
            continue
        accounts = set(cities[key].values())
        picks.append(
            dict(
                m,
                new_orgs=len(accounts - orgs),
                shared_orgs=len(accounts & orgs),
                metros=sorted(metros[key]),
                regional=regional and m["state"] in local,
            )
        )
        assigned.update(cities[key])
        orgs.update(accounts)
        reserved.update(metros[key])
    return dict(
        items=picks,
        existing=markets,
        existing_sites=len(taken),
        existing_orgs=len(previous),
        new_sites=len(assigned),
        new_orgs=len(orgs - previous),
        total_orgs=len(orgs),
        total_sites=len(assigned) + len(taken),
        skipped=skipped,
        weights=ranking["weights"],
        unassigned=p.reps - len(picks),
    )
