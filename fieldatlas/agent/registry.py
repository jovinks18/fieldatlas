"""Who a practice names as its authorized official in the public NPI registry.

Free, official and separate from paid search. Only the practice name leaves the machine.
A registration can be out of date, so a web source that names a hospital or an investor
always wins over it.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import re

import httpx

from .prospects import words

URL = "https://npiregistry.cms.hhs.gov/api/"
YEARS = 5


def queries(name):
    """The registry spells AND as &, so search only the words before it."""
    head = re.split(r"\s+(?:AND|&)\s+", re.sub(r"[.,]", "", name.upper()))[0].split()
    return dict.fromkeys(" ".join(head[:n]) + "*" for n in (3, 2) if head[:n])


def describe(record):
    basic = record["basic"]
    title = basic.get("authorized_official_title_or_position") or ""
    person = " ".join(
        filter(
            None,
            (
                basic.get("authorized_official_" + k)
                for k in ("first_name", "last_name", "credential")
            ),
        )
    )
    return dict(
        url="https://npiregistry.cms.hhs.gov/provider-view/" + str(record["number"]),
        title=basic["organization_name"] + " in the national provider registry",
        text=f"{basic['organization_name']}. Authorized official: {person}. "
        f"Title: {title}. Updated {basic.get('last_updated')}.",
        quote=f"Authorized official: {person}. Title: {title}",
        owner=bool(re.search(r"\bowner\b", title, re.I)),
    )


def lookup(name, state, client):
    """The registration under exactly this name, preferring one that names an owner."""
    mine = words(name)
    try:
        for query in queries(name):
            r = client.get(
                URL,
                params=dict(
                    version="2.1",
                    enumeration_type="NPI-2",
                    organization_name=query,
                    state=state,
                    limit=200,
                ),
            )
            r.raise_for_status()
            found = [
                describe(x)
                for x in r.json().get("results") or []
                if words(x["basic"].get("organization_name")) == mine
                and x["basic"].get("status") == "A"
                and int((x["basic"].get("last_updated") or "0")[:4])
                >= date.today().year - YEARS
            ]
            if found:
                # Offices of one group can name different people. Then nobody is the owner.
                if not all(f["owner"] for f in found):
                    found = [f for f in found if not f["owner"]]
                return found[0]
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        # A bonus source. The run goes on without it.
        return None


def find(sites):
    """Look up many practices at once. sites maps an id to (name, state)."""
    with httpx.Client(timeout=15, trust_env=False) as client:
        with ThreadPoolExecutor(4) as team:
            found = team.map(lambda s: lookup(*s, client), sites.values())
            return {k: f for k, f in zip(sites, found) if f}
