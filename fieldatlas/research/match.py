"""Conservative site attribution. Similarity is a rule score, never a probability."""
import re
from urllib.parse import urlsplit
from .quality import street
from .extract import phone, UNIT


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower().replace("orthopaed", "orthoped"))) - {
        "pa",
        "pllc",
        "llp",
        "inc",
        "llc",
        "of",
        "the",
        "and",
    }


def unit(s):
    m = re.search(UNIT, s, re.I)
    return m[1].upper() if m else ""


def line(value):
    v = re.split(r"(?:\b(?:ste\.?|suite|unit)\s*#?|#)\s*\w+", value, 1, flags=re.I)[0]
    return street(v)


def address_agrees(a, v):
    city = re.escape(a.get("city") or "Houston")
    region = a.get("state") or "TX"
    state = r"(?:TX|Texas)" if region == "TX" else re.escape(region)
    postal = (a.get("zip_code") or "")[:5]
    if not re.fullmatch(r"\d{5}", postal):
        return False
    suffix = re.search(
        r"\b" + city + r"[,\s]+" + state + r"\.?[,\s]+" + postal + r"\b", v, re.I
    )
    return bool(suffix and line(v[: suffix.start()]) == line(a["adr_ln_1"] or ""))


def compare(a, page, shared=False):
    facts = page["facts"]

    def values(k):
        return [f["value"] for f in facts if f["field"] == k]

    name = words(a["facility_name"] or "")
    candidates = [
        page["title"],
        page["organization"],
        *values("operating_name"),
        *values("legal_name"),
    ]
    similarity = max(
        (len(name & words(v)) / max(1, len(name)) for v in candidates), default=0
    )
    host = urlsplit(page["url"]).hostname
    domain = any(w in host for w in name if len(w) > 4)
    suite = unit(" ".join(filter(None, [a["adr_ln_1"], a["adr_ln_2"]])))
    addresses = values("address")

    hits = [v for v in addresses if address_agrees(a, v)]
    same_unit = bool(suite and any(unit(v) == suite for v in hits))
    wrong_unit = bool(suite and any(unit(v) and unit(v) != suite for v in hits))
    branch_count = len({(line(v), unit(v)) for v in addresses})
    numbers = {phone(v) for v in values("telephone")}
    exact = bool(a["phone"] in numbers)
    specialty = any(
        w in " ".join(values("specialty") + [page["title"]]).lower()
        for w in {
            "orthopedic": ("orthop",),
            "cardiology": ("cardio", "heart"),
            "gastroenterology": ("gastro", "digestive"),
            "pain": ("pain",),
            "dermatology": ("derm", "skin"),
        }[a["target"]]
    )
    reasons = [
        f"Name overlap {similarity:.0%}",
        "Domain token matches" if domain else "Domain unconfirmed",
        "Street, city and ZIP agree" if hits else "Branch address unconfirmed",
        "Suite conflict"
        if wrong_unit
        else "Suite agrees"
        if same_unit
        else "Suite unconfirmed",
        "Same phone" if exact else "Phone unconfirmed",
        "Specialty mentioned" if specialty else "Specialty unconfirmed",
    ]
    if shared:
        reasons.append("Shared CMS phone")
    if a["group_count"] > 1:
        reasons.append("Shared building")
    if branch_count > 1:
        reasons.append("Multiple branches or suites")
    if len(numbers) > 1:
        reasons.append("Multiple published numbers")
    ok = bool(
        hits
        and similarity >= 0.8
        and (len(name) > 1 or (exact and not shared))
        and not wrong_unit
        and (same_unit or (not suite and a["group_count"] == 1 and not a["ln_2_sprs"]))
    )
    score = round(
        30 * similarity
        + 30 * bool(hits)
        + 10 * same_unit
        + 15 * (exact and not shared)
        + 5 * specialty
        + 5 * domain
        + 5 * (branch_count == 1)
    )
    conflicts = []
    for f in facts:
        k, v = f["field"], f["value"]
        reason = check = verdict = None
        if k == "address":
            if not address_agrees(a, v):
                reason = "Different street, city or ZIP. Check branch identity."
            elif suite and unit(v) and unit(v) != suite:
                reason = "Different suite"
            elif ok:
                check, verdict = "public_address", "verified"
        if k == "telephone":
            if phone(v) != a["phone"]:
                reason = (
                    "Different or unresolved CMS number. Verify department and branch."
                )
            if (
                ok
                and branch_count == 1
                and not shared
                and len(numbers) == 1
                and a["phone"]
            ):
                check, verdict = "telephone", "conflicting" if reason else "verified"
        if reason:
            conflicts.append(reason)
        f.update(conflict=reason, check_type=check, verdict=verdict)
    return dict(
        score=min(score, 85 if len(numbers) > 1 or branch_count > 1 else 100)
        if ok
        else min(score, 59),
        outcome="BRANCH" if ok else "UNCERTAIN",
        reasons=reasons,
        conflicts=sorted(set(conflicts)),
        address_agrees=bool(hits),
        phone_agrees=exact,
    )
