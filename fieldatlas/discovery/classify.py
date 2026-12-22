"""Pure account queries and independent, explainable discovery scores."""
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, unquote

from ..research.providers import validate, Failure
from ..research.match import words, unit, line
from ..research.quality import street

OBJECTIVES = (
    "website",
    "address",
    "telephone",
    "appointments",
    "referrals",
    "insurance",
)
DIRECTORIES = (
    "healthgrades.com",
    "zocdoc.com",
    "webmd.com",
    "vitals.com",
    "doximity.com",
    "npiprofile.com",
    "opennpi.com",
    "npino.com",
    "medifind.com",
    "superdoctors.com",
    "practo.com",
    "medicalslot.com",
    "medicarelist.com",
    "ourhealthnetwork.com",
    "cortico.health",
    "unicallmed.com",
    "vitadox.com",
    "everydayhealth.care",
    "npino.org",
    "providerwire.com",
    "hipaaspace.com",
    "ehealthscores.com",
    "castleconnolly.com",
)
THIRD = (
    "yelp.com",
    "mapquest.com",
    "yellowpages.com",
    "google.com",
    "waze.com",
    "bbb.org",
    "bing.com",
    "zoominfo.com",
    "local.yahoo.com",
    "visualvisitor.com",
    "datanyze.com",
    "usearch.com",
)
SOCIAL = (
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "linkedin.com",
    "youtube.com",
    "x.com",
    "tiktok.com",
)
PRESS = ("prnewswire.com", "businesswire.com", "chron.com", "houstonchronicle.com")
SPECIALTY = {
    "orthopedic": "orthopedics",
    "cardiology": "cardiology",
    "gastroenterology": "gastroenterology",
    "pain": "pain management",
    "dermatology": "dermatology",
}


def canonical(url):
    u = validate(url)
    if re.search(
        r"tvly-|@|(?:patient[-_]?records?|medical[-_]?records?|mychart|password|signin|patient[-_]?portal|sign-in|/ehr/|/auth/)",
        unquote(url),
        re.I,
    ) or re.search(r"\.(pdf|mp4|jpg|png|zip|exe|svg|docx?)$", u.path, re.I):
        raise Failure("ineligible_url")
    # Keep the original retrieval URL separate from the equality key.
    q = sorted(
        (k, v)
        for k, v in parse_qsl(u.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
        and k.lower() not in ("gclid", "fbclid", "msclkid", "mc_cid", "mc_eid")
    )
    path = re.sub(r"/(?:index\.html?)?$", "", u.path)
    return urlunsplit(
        ("https", u.hostname.rstrip(".").removeprefix("www."), path, urlencode(q), "")
    )


def clean(value):
    return re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z0-9 &.,#-]", " ", value or "")).strip()


def queries(a, operating="", objectives=OBJECTIVES):
    name = clean(a["facility_name"])
    name = (
        re.sub(
            r"(?:[ ,]+(?:P\.?L\.?L\.?C|LLP|LLC|INC|LTD|P\.?A|PC|CORP)\.?)+$",
            "",
            name,
            flags=re.I,
        )
        or name
    )
    brand = clean(operating)[:70] or name
    place = f'{clean(a["city"])} {clean(a["state"])}'
    addr = clean(a["adr_ln_1"])
    suite = unit(a["adr_ln_2"] or "")
    detail = " Suite " + suite if suite and not unit(addr) else ""
    zip5 = clean(a["zip_code"])[:5]
    tel = clean(a["phone"])
    spec = SPECIALTY[a["target"]]
    terms = [
        ("organization", f'"{name}" {place} {spec} official website'),
        ("branch", f'"{brand}" "{addr}"{detail} {place} {zip5}'),
    ]
    if {"telephone", "appointments"} & set(objectives):
        terms.append(("contact", f'"{brand}" {addr} {tel} appointments contact'))
    for k, term in [
        ("referrals", "referral form refer a patient"),
        ("insurance", "insurance eligibility benefits forms"),
        ("appointments", "appointment booking scheduling"),
        ("address", "locations provider directory"),
        ("telephone", "practice management office phone"),
    ]:
        if k in objectives:
            terms.append((k, f'"{brand}" {place} {spec} {term}'))
    seen = set()
    for intent, text in terms:
        text = " ".join(text.split())[:380]
        if text.lower() not in seen and not re.search(r"tvly-", text, re.I):
            seen.add(text.lower())
            yield intent, text


def professional_listing(host, title):
    return any(host == d or host.endswith("." + d) for d in DIRECTORIES) or bool(
        re.search(
            r"\b(?:clinic/hospital profile|hospital profile|NPI [0-9]{10}|NPI registry|physician directory)\b",
            title,
            re.I,
        )
    )


def directory(host, title):
    host = (host or "").lower().rstrip(".")
    return (
        professional_listing(host, title or "")
        or any(host == h or host.endswith("." + h) for h in THIRD)
        or bool(
            re.search(
                r"\b(directory|reviews|best doctors|find a doctor|provider profiles?)\b",
                title or "",
                re.I,
            )
        )
    )


def classify(a, item, intent, known="", operating="", failed=False, shared=False):
    url = canonical(item.url)
    u = urlsplit(url)
    host = u.hostname

    def is_host(domains):
        return any(host == h or host.endswith("." + h) for h in domains)

    title = words(item.title)
    candidates = [words(a["facility_name"] or ""), words(operating)]
    overlap = max(len(v & title) / max(1, len(v)) for v in candidates)
    tokens = set.union(*candidates) - {
        "health",
        "medical",
        "group",
        "clinic",
        "physicians",
        "center",
        "care",
        "associates",
        *words(a["city"] or ""),
        "texas",
        "orthopedic",
        "heart",
        "specialists",
    }
    domain_token = any(
        (len(t) > 3 and t in host.split(".")[0])
        or (len(t) == 3 and t == host.split(".")[0])
        for t in tokens
    )
    # Require the expanded name AND its initials in the title before using
    # a regional acronym as a domain signal.
    parts = [
        w
        for w in re.findall("[a-z0-9]+", (a["facility_name"] or "").lower())
        if w not in ("llc", "pllc", "inc", "llp", "pa", "pc", "and", "of", "the")
    ]
    initials = "".join(w[0] for w in parts)
    acronym = (
        len(initials) >= 3
        and initials in title
        and overlap == 1
        and host.split(".")[0] in (initials, initials + (a["state"] or "").lower())
    )
    domain_token = domain_token or acronym
    confirmed = bool(known and host == known)
    org = min(100, round(65 * overlap) + 25 * domain_token + 40 * confirmed)
    text = " ".join([item.title, item.excerpt, unquote(u.path).replace("-", " ")])
    normalized = street(text)
    addr = line(a["adr_ln_1"])
    same = bool(addr and (" " + addr + " ") in " " + normalized + " ")
    house = addr.split(" ")[0]
    number = bool(re.search(r"\b" + re.escape(house) + r"\b", normalized))
    zip5 = (a["zip_code"] or "")[:5]
    postal = bool(zip5 and re.search(r"\b" + zip5 + r"\b", text))
    locality = re.escape(a["city"] or "")
    city = bool(locality and re.search(r"\b" + locality + r"\b", text, re.I))
    region = r"(TX|Texas)" if a["state"] == "TX" else re.escape(a["state"] or "")
    state = bool(region and re.search(r"\b" + region + r"\b", text, re.I))
    phone = bool(a["phone"] and a["phone"] in re.sub(r"\D", "", text))
    expected = unit(" ".join(filter(None, [a["adr_ln_1"], a["adr_ln_2"]])))
    # Snippets frequently include Markdown headings and other locations.
    # Only consider a suite immediately following the target street.
    adjacent = (
        re.search(
            r"\b" + re.escape(addr) + r" (?:STE|SUITE|UNIT) ([A-Z0-9]+)\b", normalized
        )
        if same
        else None
    )
    observed = adjacent[1] if adjacent else ""
    collision = bool(same and expected and observed and expected != observed)
    exact_unit = bool(expected and observed == expected)
    specialist = SPECIALTY[a["target"]][:6] in text.lower().replace(
        "orthopaed", "orthoped"
    )
    branch = min(
        100,
        40 * same
        + 5 * number
        + 10 * postal
        + 8 * city
        + 2 * state
        + 20 * exact_unit
        + 15 * (phone and not shared),
    )
    path = bool(
        re.search(
            r"locat|branch|office|contact|clinic|" + locality,
            u.path.replace("-", " "),
            re.I,
        )
    )
    system = bool(
        re.search(
            r"\b(?:health system|hospital|healthcare system|medical center)\b",
            item.title,
            re.I,
        )
    )
    # Don't mistake a site-wide header/footer in a search snippet for the
    # purpose of a page. In particular, exclude script/config subpaths.
    topic = item.title + " " + u.path.replace("-", " ")
    business = re.search(
        r"\b(contact|appointments?|location[s]?|insurance|referr?als?|forms?|book|hours|about|providers?|office[s]?|patient info)\b",
        topic,
        re.I,
    )
    if re.search(r"/(?:configs?|wp-admin|cgi-bin)/|\.php/", u.path, re.I) or (
        confirmed and u.path and not overlap and not business and not same
    ):
        kind = "IRRELEVANT"
    elif is_host(SOCIAL):
        kind = "SOCIAL_PROFILE"
    elif is_host(PRESS) or re.search(r"/(news|press|blog)/", u.path):
        kind = "NEWS_OR_MEDIA"
    elif host.endswith(".gov"):
        kind = "GOVERNMENT_DIRECTORY"
    elif professional_listing(host, item.title):
        kind = "PROFESSIONAL_DIRECTORY"
    elif directory(host, item.title):
        kind = "THIRD_PARTY_DIRECTORY"
    elif system and not confirmed:
        kind = "HEALTH_SYSTEM"
    elif confirmed or (org >= 68 and domain_token and (city or specialist or same)):
        kind = (
            "OFFICIAL_BRANCH"
            if path and same and (city or postal)
            else "OFFICIAL_ORGANIZATION"
        )
    elif not (overlap or same or phone or specialist):
        kind = "IRRELEVANT"
    else:
        kind = "UNKNOWN"
    authority = {
        "OFFICIAL_BRANCH": 95,
        "OFFICIAL_ORGANIZATION": 90,
        "HEALTH_SYSTEM": 72,
        "GOVERNMENT_DIRECTORY": 68,
        "PROFESSIONAL_DIRECTORY": 40,
        "THIRD_PARTY_DIRECTORY": 22,
        "UNKNOWN": 15,
    }.get(kind, 0)
    intent_pattern = {
        "branch": "location|contact|clinic",
        "contact": "contact|appoint",
        "referrals": "refer",
        "insurance": "insurance|benefit",
        "appointments": "appoint|book",
    }.get(intent, intent)
    purpose = bool(re.search(intent_pattern, topic, re.I))
    relevance = min(
        100, 55 * purpose + 15 * specialist + 10 * city + 15 * same + 5 * path
    )
    score = (
        round(0.32 * org + 0.24 * branch + 0.28 * authority + 0.16 * relevance)
        - 30 * failed
        - 20 * collision
    )
    if collision:
        outcome = "CONFLICT"
    elif same and org >= 55 and (postal or city):
        outcome = "PROBABLE_BRANCH"
    elif org >= 65:
        outcome = "ORGANIZATION_ONLY"
    elif phone or same or org >= 20:
        outcome = "AMBIGUOUS"
    else:
        outcome = "NO_MATCH"
    reasons = [f"Name overlap {overlap:.0%}", kind.replace("_", " ").title()]
    for ok, desc in [
        (confirmed, "Known domain"),
        (acronym, "Expanded name and initials agree with domain"),
        (domain_token and not acronym, "Distinct name in domain"),
        (same, "Street matches"),
        (postal, "ZIP agrees"),
        (city, "CMS city mentioned"),
        (exact_unit, "Same suite"),
        (collision, "Conflicting suite"),
        (a["group_count"] > 1, "Shared building"),
        (phone, "Shared phone" if shared else "Phone appears"),
        (specialist, "Specialty appears"),
        (purpose, "Title or path matches query intent"),
        (failed, "Prior retrieval failed"),
    ]:
        if ok:
            reasons.append(desc)
    local = city or postal or same or phone
    if not (confirmed or local):
        reasons.append("No local address, city or matching telephone")
    return dict(
        kind=kind,
        domain=host,
        outcome=outcome,
        organization=org,
        authority=authority,
        branch=branch,
        relevance=relevance,
        score=score,
        reasons=reasons,
        select=bool(
            authority
            and (confirmed or local)
            and (
                kind not in ("PROFESSIONAL_DIRECTORY", "THIRD_PARTY_DIRECTORY")
                or overlap >= 0.5
            )
            and outcome != "NO_MATCH"
            and score >= 29
            and (org >= 30 or same or phone)
        ),
    )
