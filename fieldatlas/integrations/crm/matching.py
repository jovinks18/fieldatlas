"""Conservative CRM links. No writes to CMS, verification, research or scoring tables."""
from collections import defaultdict
import json
import re


def norm(s):
    return re.sub("[^A-Z0-9]", "", (s or "").upper())


def phone(value):
    n = re.sub(r"\D", "", value or "")
    if len(n) == 11 and n.startswith("1"):
        n = n[1:]
    return n if len(n) == 10 else ""


def street(a, suite=""):
    if suite and not re.match(r"^(?:#|suite|ste|unit)", suite, re.I):
        suite = "STE " + suite
    value = ((a or "") + " " + (suite or "")).upper().replace("#", " STE ")
    for long, short in (
        ("STREET", "ST"),
        ("AVENUE", "AVE"),
        ("ROAD", "RD"),
        ("DRIVE", "DR"),
        ("BOULEVARD", "BLVD"),
        ("SUITE", "STE"),
        ("UNIT", "STE"),
    ):
        value = re.sub(r"\b" + long + r"\b", short, value)
    return norm(value)


def candidates(ws, db, orgs, locations):
    if not ws.catalog:
        return db.execute(
            """SELECT DISTINCT id,org,name,address,phone,city,state,zip
          FROM projection JOIN locality USING(id)"""
        )
    records = [*orgs.values(), *locations]

    def values(key, fn=lambda x: x):
        return list({fn(r[key]) for r in records if r.get(key)}) or [None]

    return ws.catalog.query(
        """SELECT id,org_pac_id AS org,facility_name AS name,
        concat_ws(' ',adr_ln_1,adr_ln_2) AS address,phone,city,state,zip_code AS zip
        FROM sites WHERE id IN (SELECT unnest(?)) OR org_pac_id IN (SELECT unnest(?))
        OR phone IN (SELECT unnest(?)) OR left(zip_code,5) IN (SELECT unnest(?))
        OR regexp_replace(upper(facility_name),'[^A-Z0-9]','','g') IN (SELECT unnest(?))""",
        [
            values("cms_site_id"),
            values("cms_org_id"),
            values("phone", phone),
            values("zip", lambda z: z[:5]),
            values("name", norm),
        ],
    )


def reconcile(ws, db, source):
    def active(kind):
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM crm_" + kind + " WHERE source=? AND archived=0", [source]
            )
        ]

    orgs = {o["external_id"]: o for o in active("organizations")}
    locations = active("locations")
    db.execute("DELETE FROM crm_matches WHERE source=?", [source])
    if not orgs and not locations:
        return
    sites = {}
    by_org, by_name, by_phone, by_address = [defaultdict(set) for _ in range(4)]
    buildings = defaultdict(set)
    for s in candidates(ws, db, orgs, locations):
        sid = s["id"]
        sites[sid] = s
        by_org[s["org"]].add(sid)
        if n := norm(s["name"]):
            by_name[n].add(sid)
        if p := phone(s["phone"]):
            by_phone[p].add(sid)
        address, zipcode = street(s["address"]), (s["zip"] or "")[:5]
        by_address[address, zipcode].add(sid)
        buildings[address.split("STE")[0], zipcode].add(sid)

    def save(kind, r, ids, link, reason):
        status = "linked" if link else "review" if ids else "unmatched"
        db.execute(
            "INSERT INTO crm_matches VALUES (?,?,?,?,?,?,?,?)",
            [
                source,
                kind,
                r["external_id"],
                ws.sha,
                status,
                link,
                reason,
                json.dumps(sorted(ids)[:10]),
            ],
        )

    linked = {}
    for key, r in orgs.items():
        pac = r["cms_org_id"]
        n, p = norm(r["name"]), phone(r["phone"])

        def groups(ids):
            return {sites[s]["org"] for s in ids}

        names, phones = groups(by_name[n]), groups(by_phone[p])
        possible = names | phones
        if pac in by_org:
            possible.add(pac)
        link = None
        reason = "Check organization identifiers and name"
        if (
            pac
            and pac in by_org
            and (not n or pac in names)
            and (not p or pac in phones)
        ):
            link = pac
            reason = "CMS organization identifier"
        elif not pac and len(names) == 1 and names == phones:
            link = next(iter(names))
            reason = "Unique organization name and business phone"
        if link:
            linked[key] = link
        save("organizations", r, possible, link, reason)
    for r in locations:
        parent = r["organization_id"]
        n = norm(r["name"] or orgs.get(parent, {}).get("name"))
        p = phone(r["phone"])
        pac = r["cms_org_id"] or linked.get(parent)
        direct = r["cms_site_id"]
        address = street(r["address"], r["suite"])
        zipcode = (r["zip"] or "")[:5]
        at = by_address[(address, zipcode)] if address and zipcode else set()
        possible = at | by_phone[p] | by_name[n] | by_org.get(pac, set())
        if address and zipcode:
            # Include other suites for review only, never as exact matches.
            possible |= buildings[address.split("STE")[0], zipcode]
        if direct in sites:
            possible.add(direct)
        choices = {direct} & sites.keys() if direct else at
        exact = set()
        for sid in choices:
            s = sites[sid]
            if (pac and pac != s["org"]) or (parent and linked.get(parent) != s["org"]):
                continue
            if any(r[k] and norm(r[k]) != norm(s[k]) for k in ("city", "state")):
                continue
            if (n and sid not in by_name[n]) or (p and sid not in by_phone[p]):
                continue
            if (address and street(s["address"]) != address) or (
                zipcode and (s["zip"] or "")[:5] != zipcode
            ):
                continue
            if direct or (n and (pac or p and len(by_phone[p]) == 1)):
                exact.add(sid)
        link = next(iter(exact)) if len(exact) == 1 else None
        reason = (
            (
                "CMS location identifier"
                if direct
                else "Exact branch, ZIP and corroborating organization or phone"
            )
            if link
            else "Check branch, suite and parent organization"
        )
        save("locations", r, possible, link, reason)
