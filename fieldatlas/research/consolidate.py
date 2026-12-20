"""Read-only grouping of discovery proposals for one release and CMS group-location."""
from collections import defaultdict
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit
from ..discovery.classify import canonical, directory, SOCIAL, PRESS
from .match import words, unit, address_agrees, compare
from .providers import Failure
from .quality import street

WORKFLOWS = {
    "appointment": "Appointment scheduling",
    "referral": "Referral coordination",
    "recall": "Patient recalls",
    "insurance": "Insurance eligibility",
    "authorization": "Prior authorization",
    "benefits": "Benefits verification",
}


def normalized_url(url):
    try:
        return canonical(url)
    except Failure:
        return url


def digits(value):
    n = re.sub(r"\D", "", value)
    return n[1:] if len(n) == 11 and n.startswith("1") else n


def phone_key(value):
    ext = re.search(r"(?:ext(?:ension)?\.?|x)\s*(\d+)\s*$", value, re.I)
    n = digits(value[: ext.start()] if ext else value)
    if len(n) != 10:
        return value.casefold().strip()
    return n + (" x" + ext[1] if ext else "")


def phone_purpose(value, excerpt, a, shared):
    for label, pattern in [
        ("Fax", r"\bfax\b"),
        ("Referrals", r"\breferrals?\b"),
        ("Billing", r"\bbilling\b"),
        ("Scheduling", r"appoint|schedul|booking"),
        ("After hours", r"after.hours|on.call"),
        ("Referrals", r"\breferrals?\b"),
        ("Insurance inquiries", r"\binsurance\b"),
        ("Main office", r"main (?:line|office)|reception|front desk"),
    ]:
        if re.search(pattern, excerpt, re.I):
            return label
    if a["phone"] and digits(value) == a["phone"]:
        return "Shared CMS line" if shared else "CMS business line"
    return "Purpose unknown"


def phone_context(p, rows):
    # Extraction often retains only a tel: link. Require the exact number in
    # a separate workflow excerpt from the same retrieval before using its label.
    number = phone_key(p["value"])
    if len(number) != 10:
        return None
    pattern = r"(?<!\d)(?:\+?1[\s.-]*)?\(?" + r"[\s().-]*".join(number) + r"(?!\d)"
    for other in rows:
        if other["decision"] not in ("PENDING", "ACCEPT") or other["review"]:
            continue
        if other["field"] not in WORKFLOWS:
            continue
        text = other["excerpt"]
        if re.search(pattern, text) and re.search(
            "call|schedul|appointment|referral|insurance", text, re.I
        ):
            return dict(id=other["id"], excerpt=text)
    return None


def identity(k, v):
    if k == "address":
        return street(
            re.sub(
                r"\b(?:ste|suite|unit)\b\.?\s*#?|#",
                " SUITE ",
                re.sub(r"\bTexas\b", "TX", v, flags=re.I),
                flags=re.I,
            )
        )
    if k == "suite":
        return unit(v) or street(v)
    if k == "telephone":
        return phone_key(v)
    if k in ("website", "url"):
        return normalized_url(v)
    if k in WORKFLOWS:
        if re.search(
            r"\b(?:no|not|cannot|never|unavailable|closed|without)\b", v, re.I
        ):
            return v.casefold()
        if k == "appointment":
            if re.search(r"9-1-1|reminder|guides?|bill pay", v, re.I):
                return v.casefold()
            if re.search(r"\bcancel|reschedul", v, re.I):
                return "Appointment changes"
            if re.search("online|website|portal", v, re.I):
                return "Online appointments"
            if re.search(r"\bcall|phone", v, re.I):
                return "Telephone appointments"
        if k == "referral" and re.search("form", v, re.I):
            return "Referral forms"
        return WORKFLOWS[k]
    return " ".join(v.casefold().split())


def evidence_rows(db, sha, site):
    return [
        dict(r)
        for r in db.execute(
            """
        SELECT p.id,p.field,p.value,p.excerpt,p.conflict,p.method,p.source,s.job,s.metadata,
        r.classification,r.domain,r.title,r.assessment,r.url,
        coalesce((select decision from research_reviews where proposal=p.id order by seq desc limit 1),'PENDING') decision,
        (select decision from discovery_reviews where result=r.id order by seq desc limit 1) review
        FROM research_jobs j JOIN discovery_runs dr ON dr.job=j.id
        JOIN research_sources s ON s.job=j.id JOIN proposals p ON p.source=s.id
        JOIN discovery_results r ON r.source=s.id
        WHERE j.site=? AND j.snapshot=? ORDER BY s.id,p.id""",
            [site, sha],
        )
    ]


def assess(a, rows, aliases, shared):
    r = rows[0]
    page = json.loads(r["metadata"])
    host = urlsplit(page["url"]).hostname.removeprefix("www.")
    blocked = (
        directory(host, page["title"])
        or directory(r["domain"], r["title"])
        or r["classification"].endswith("DIRECTORY")
    )
    other = any(
        host == h or host.endswith("." + h) for h in SOCIAL + PRESS
    ) or re.search(r"/(?:configs?|wp-admin|cgi-bin)/|\.php/", page["url"], re.I)
    facts = [
        dict(p)
        for p in rows
        if p["decision"] in ("PENDING", "ACCEPT") and not p["review"]
    ]
    page["facts"] = facts
    match = compare(a, page, shared)
    for alias in sorted(aliases):
        if match["outcome"] == "BRANCH":
            break
        alt = compare(a | dict(facility_name=alias), page, shared)
        if alt["outcome"] == "BRANCH":
            match = alt
            match["reasons"].append("Reviewed organization alias")
    previous = json.loads(r["assessment"])["outcome"]
    org = any(
        len(words(v)) >= 2 and words(v) <= words(page["title"])
        for v in [a["facility_name"] or "", *aliases]
    )
    addresses = {
        identity("address", p["value"]) for p in facts if p["field"] == "address"
    }
    numbers = {digits(p["value"]) for p in facts if p["field"] == "telephone"}
    exact = match["outcome"] == "BRANCH"
    conflict = previous == "CONFLICT" or "Suite conflict" in match["reasons"]
    strong = org and match["phone_agrees"] and not shared and len(numbers) == 1
    if blocked:
        authority = "Directory"
    elif other or not facts:
        authority = "Excluded"
    elif r["classification"] == "HEALTH_SYSTEM":
        authority = "Health system"
    elif r["classification"].startswith("OFFICIAL_") or (exact and strong):
        authority = "Practice candidate"
    else:
        authority = "Unconfirmed"
    trusted = authority in ("Health system", "Practice candidate")
    outcome = (
        "Conflict"
        if conflict
        else "Branch"
        if trusted and exact
        else "Probable"
        if exact
        else "Organization"
        if org and trusted and not addresses
        else "Unresolved"
    )
    if authority == "Excluded":
        outcome = "Excluded"
    return dict(
        outcome=outcome,
        authority=authority,
        prior=previous,
        reasons=match["reasons"],
        single=len(addresses) == 1,
        one_phone=len(numbers) == 1,
        domain=host,
        url=page["url"],
        retrieved=page["retrieved"],
    )


def scope(p, assessment, a, shared):
    k, v = p["field"], p["value"]
    if (
        p["decision"] in ("REJECT", "FLAG", "CORRECT")
        or p["review"]
        or assessment["outcome"] in ("Excluded", "Conflict")
    ):
        return "Unresolved"
    branch = assessment["outcome"] == "Branch"
    suite = unit(" ".join(filter(None, [a["adr_ln_1"], a["adr_ln_2"]])))
    if assessment["authority"] == "Directory":
        return "Directory"
    if k == "website":
        try:
            host = urlsplit(v).hostname
        except ValueError:
            return "Unresolved"
        if directory(host, ""):
            return "Directory"
    if k == "address":
        return (
            "Branch"
            if branch
            and not p["conflict"]
            and address_agrees(a, v)
            and (not suite or unit(v) == suite)
            else "Unresolved"
        )
    if k == "suite":
        return (
            "Branch"
            if branch
            and unit(v)
            and unit(v) == suite
            and address_agrees(a, p["excerpt"])
            else "Unresolved"
        )
    if k == "telephone":
        if p["conflict"] or digits(v) != a["phone"] or not branch:
            return "Unresolved"
        return (
            "Branch"
            if assessment["single"] and assessment["one_phone"] and not shared
            else "Organization"
        )
    if branch and assessment["single"] and (k in WORKFLOWS or k == "hours"):
        return "Branch"
    if branch or assessment["outcome"] == "Organization":
        return "Organization"
    return "Unresolved"


def consolidate(a, rows, shared=False, aliases=()):
    by_source = defaultdict(list)
    for p in rows:
        by_source[p["source"]].append(p)
    sources = {s: assess(a, ps, aliases, shared) for s, ps in by_source.items()}
    groups = {}
    for p in rows:
        s = sources[p["source"]]
        k, v = p["field"], p["value"]
        key = identity(k, v)
        where = scope(p, s, a, shared)
        # Distinguish scope for observations whose meaning depends on the entity.
        context = where if k in WORKFLOWS or k == "hours" else ""
        if context in ("Unresolved", "Directory"):
            context += " " + s["domain"]
        if k == "suite":
            context = identity("address", p["excerpt"])
        if k == "address" and not unit(v) and unit(p["excerpt"]):
            context = unit(p["excerpt"])
        token = (k, key, context)
        item = groups.setdefault(
            token,
            dict(
                field=k,
                value=key
                if k in WORKFLOWS or k in ("website", "telephone", "url")
                else v,
                observations=[],
            ),
        )
        context_phone = (
            phone_context(p, by_source[p["source"]]) if k == "telephone" else None
        )
        detail = (
            p["excerpt"]
            if not context_phone
            else p["excerpt"] + " " + context_phone["excerpt"]
        )
        item["observations"].append(
            dict(
                **{
                    f: p[f]
                    for f in (
                        "id",
                        "job",
                        "source",
                        "value",
                        "excerpt",
                        "conflict",
                        "method",
                        "decision",
                        "review",
                    )
                },
                scope=where,
                context=context_phone,
                purpose=phone_purpose(v, detail, a, shared)
                if k == "telephone"
                else None
            )
        )
    result = []
    for token, item in sorted(groups.items()):
        obs = item["observations"]
        item["id"] = "F" + sha256(json.dumps(token).encode()).hexdigest()[:10]
        item["scopes"] = sorted({p["scope"] for p in obs})
        item["purposes"] = sorted({p["purpose"] for p in obs if p["purpose"]})
        item["conflicts"] = sorted({p["conflict"] for p in obs if p["conflict"]})
        if len(item["purposes"]) > 1 and "Purpose unknown" in item["purposes"]:
            item["purposes"].remove("Purpose unknown")
        if (
            len(
                set(item["purposes"])
                - {"Purpose unknown", "CMS business line", "Shared CMS line"}
            )
            > 1
        ):
            item["conflicts"].append("Multiple telephone purposes. Check routing.")
        item["sources"] = len(
            {normalized_url(sources[p["source"]]["url"]) for p in obs}
        )
        item["pending"] = any(p["decision"] not in ("ACCEPT", "REJECT") for p in obs)
        result.append(item)
    result.sort(
        key=lambda i: (
            not "Branch" in i["scopes"],
            not "Organization" in i["scopes"],
            not bool(i["conflicts"]),
            i["field"],
            i["value"],
        )
    )
    return dict(
        raw=len(rows),
        pending=sum(i["pending"] for i in result),
        items=result,
        sources=sources,
    )


def reviewed_aliases(db, sha, org):
    rows = db.execute(
        """
        SELECT DISTINCT p.value,s.metadata FROM research_jobs j
        JOIN research_sources s ON s.job=j.id JOIN proposals p ON p.source=s.id
        JOIN research_reviews v ON v.proposal=p.id
        LEFT JOIN discovery_results r ON r.source=s.id
        WHERE j.snapshot=? AND j.site IN (SELECT id FROM projection WHERE org=?)
        AND s.category IN ('Practice','Location') AND p.field IN ('operating_name','legal_name')
        AND v.decision='ACCEPT' AND NOT EXISTS (SELECT 1 FROM discovery_reviews WHERE result=r.id)
        AND coalesce(r.classification,'') NOT LIKE '%DIRECTORY'
    """,
        [sha, org],
    )
    aliases = set()
    for value, meta in rows:
        page = json.loads(meta)
        if (
            page
            and len(words(value)) >= 2
            and not directory(urlsplit(page["url"]).hostname, page["title"])
        ):
            aliases.add(value)
    return aliases
