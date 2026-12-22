"""Which practices the agent may consider, and how each one scores.

Rules that must never depend on a model live here: current customers, large groups,
ownership and the score. The model supplies judgement about public web text only.
"""
import re

from .settings import config

NEEDS = {
    "phones": "Patients mention trouble reaching the office",
    "hiring": "Hiring front desk or scheduling staff",
    "growth": "New office or new clinicians",
}
OWNERS = {
    "independent": "Independently owned",
    "led": "Run by its own physician. Owner not confirmed",
    "hospital": "Owned by a hospital or health system",
    "investor": "Backed by an investor or management company",
    "unknown": "Ownership not confirmed",
}
LEGAL = {"pa", "pllc", "llc", "llp", "lp", "pc", "inc", "md", "do", "the", "of", "and"}


def words(text):
    text = re.sub(r"\b([A-Za-z])\.(?=[A-Za-z]\b)", r"\1", text or "")
    return [w for w in re.findall("[a-z0-9]+", text.lower()) if w not in LEGAL]


def customer(org, name):
    """An exact CMS group, or the same name once legal endings are dropped."""
    mine = words(name)
    for c in config()["customers"]:
        theirs = words(c["name"])
        if c.get("org") == org or mine[: len(theirs)] == theirs:
            return c["name"]


def signed(db):
    """Groups with a won deal in the connected CRM. Used here only, never sent out."""
    return {
        r[0].split("-")[0]
        for r in db.execute(
            """SELECT DISTINCT m.target FROM crm_opportunities o JOIN crm_matches m
            ON m.source=o.source AND m.target IS NOT NULL AND m.status='linked' AND (
              (m.resource='organizations' AND m.external_id=o.organization_id) OR
              (m.resource='locations' AND m.external_id=o.location_id))
            WHERE o.stage_class='won' AND o.archived=0"""
        )
    }


def base(site, size):
    p = config()["points"]
    small = (
        0.5
        if size is None
        else next(
            (v for top, v in ((20, 1), (50, 0.8), (100, 0.5), (200, 0.25)) if size <= top),
            0,
        )
    )
    n = site["observed"]
    return dict(
        group=round(p["group"] * small, 1),
        specialty=round(p["specialty"] * site["concentration"], 1),
        office=round(p["office"] * min(1, n / 5, 14 / n), 1),
    )


def pool(ws, db, market):
    """One office per group, best first. Everything removed keeps its reason."""
    sizes = {
        r["id"]: int(r["num_org_mem"]) if (r["num_org_mem"] or "").isdigit() else None
        for r in ws.catalog.query(
            "SELECT id,num_org_mem FROM sites JOIN membership USING(id) WHERE key=?",
            [market],
        )
    }
    groups = {}
    for r in db.execute(
        """SELECT p.*,l.city,l.state,l.zip FROM projection p JOIN locality l USING(id)
        JOIN territory_sites t USING(id) WHERE t.market=? AND p.eligible=1
        AND p.readiness<>'HOLD'""",
        [market],
    ):
        site = dict(r)
        size = sizes.get(site["id"])
        parts = base(site, size)
        item = dict(site=site, size=size, parts=parts, score=round(sum(parts.values()), 1))
        rank = (item["score"], site["target_count"], site["id"], site["specialty"])
        if site["org"] not in groups or rank > groups[site["org"]][0]:
            groups[site["org"]] = (rank, item)
    won = signed(db)
    keep, large, customers = [], [], []
    for _, item in sorted(groups.values(), key=lambda g: g[0], reverse=True):
        site = item["site"]
        if site["org"] in won or customer(site["org"], site["name"]):
            customers.append(item)
        elif (item["size"] or 0) > config()["large_group"]:
            large.append(item)
        else:
            keep.append(item)
    return dict(offices=len(sizes), keep=keep, large=large, customers=customers)


def facts(item):
    """Reasons that come straight from CMS."""
    site, size = item["site"], item["size"]
    label = {
        "orthopedic": "orthopedics",
        "pain": "pain management",
    }.get(site["specialty"], site["specialty"])
    return [
        dict(text=f"Group of {size} clinicians" if size else "Group size not reported"),
        dict(text=f"{site['target_count']} of {site['observed']} here in {label}"),
    ]


def finish(item, finding):
    """Add researched points and one plain reason for each."""
    p = config()["points"]
    owner = finding["owner"]
    needs = finding["needs"]
    parts = item["parts"] | dict(
        independent=p["independent"] if owner == "independent" else p["led"] if owner == "led" else 0,
        need=round(p["need"] * min(1, len(needs) / 2), 1),
    )
    source = finding["owner_source"]
    text = OWNERS[owner]
    if owner == "independent" and source.get("registry"):
        text = "Owner named in the national provider registry"
    reasons = [dict(text=text, source=source)]
    reasons += [dict(text=NEEDS[k], source=s) for k, s in needs.items()]
    return dict(
        id=item["site"]["id"],
        specialty=item["site"]["specialty"],
        size=item["size"],
        owner=owner,
        confirmed=owner == "independent",
        score=round(sum(parts.values())),
        parts=parts,
        reasons=reasons + facts(item),
    )
