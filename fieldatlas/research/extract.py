"""Business-only, extractive page parsing. No navigation or script execution."""
import hashlib
import json
import re
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field
from .providers import Failure, model_extract
from ..source import now

PHONE = r"(?<!\d)(?:\+?1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]\s*[2-9]\d{2}[ .-]\d{4}(?!\d)"
UNIT = r"(?:\b(?:ste\.?|suite|unit)|#)\s*#?\s*([A-Za-z0-9-]+)"
ADDRESS = r"(?<![\d.-])\b\d{2,6}\s+(?!\d{2,6}\b)(?:[\w.'-]+\s+){0,6}[\w.'-]+(?:,?\s+(?:#|Suite|Ste\.?|Unit)\s*#?[\w-]+)?[,\s]+(?:[a-z.'-]+\s+){0,4}[a-z.'-]+[,\s]+(?:[a-z]{2}|Texas)\.?\s*,?\s*\d{5}\b"
PATTERNS = {
    "hours": r"\b(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|office hours)\b.{0,48}\d(?::\d\d)?\s*[ap]\.?m",
    "specialty": r"\b(?:orthop(?:ae|e)dic(?:s| surgery)?|cardiology|cardiovascular (?:medicine|disease|care)|gastroenterology|digestive health|sports medicine|hepatology)\b",
    "appointment": r"\b(?:schedule|request|book|make|call|online).{0,45}appointment|\bappointments?\s*(?:online|by phone|call)",
    "referral": r"\b(?:referral (?:form|request|instructions|process)|refer (?:a |your )?patient|fax.{0,30}referral)",
    "insurance": r"(?:check|verify|confirm).{0,35}(?:insurance|eligibility|coverage)|insurance verification",
    "benefits": r"(?:check|verify|confirm).{0,35}benefits|benefits verification",
    "authorization": r"(?:prior|pre)[ -]?(?:auth(?:orization)?|approval)\b",
    "recall": r"patient recall|recall reminders?|follow.up reminders?",
    "affiliation": r"(?:affiliated with|affiliations?:|a member of) .{3,70}",
    "ownership": r"(?:owned by|subsidiary of|physician.owned|a division of).{0,60}",
    "role": r"\b(?:practice administrator|practice manager|office manager|director of operations|referral coordinator|chief operating officer)\b",
}
CATEGORIES = {
    "telephone": "Patient calls",
    "appointment": "Appointment scheduling",
    "referral": "Referral coordination",
    "insurance": "Insurance eligibility",
    "benefits": "Benefits verification",
    "authorization": "Prior authorization",
    "recall": "Patient recalls",
}
PRIVATE = r"@|(?:personal|mobile|cell|direct|fax)\s*(?:phone|number|line)?\s*[:.]?\s*\+?\d|testimonial|medical record|date of birth|ignore (?:all |previous)|system prompt|javascript:|https?://|patient story"


def clean(value):
    return " ".join(str(value).split())


def phone(value):
    return re.sub(r"\D", "", value)[-10:]


def signal(field, value):
    if field not in CATEGORIES:
        return None
    label = CATEGORIES[field]
    return dict(
        category=label,
        fact=value,
        hypothesis=f"Explore whether Akomi could support {label.lower()} at this branch.",
        question=f"Who manages {label.lower()} here, and how is that work routed today?",
    )


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    field: str
    value: str = Field(min_length=3, max_length=140)
    ref: int = Field(ge=0)


class Claims(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    claims: list[Claim] = Field(max_length=30)


def grounded(result, snippets):
    for c in Claims.model_validate(result).claims:
        if (
            c.field not in PATTERNS
            or c.ref >= len(snippets)
            or c.value not in snippets[c.ref]
            or not re.search(PATTERNS[c.field], c.value, re.I)
            or re.search(PRIVATE, c.value, re.I)
        ):
            raise Failure("unsupported_model_claim")
        yield c.field, c.value, snippets[c.ref]


def objects(data):
    if isinstance(data, list):
        for item in data:
            yield from objects(item)
    elif isinstance(data, dict):
        yield data
        for k in (
            "@graph",
            "location",
            "department",
            "subOrganization",
            "provider",
            "mainEntity",
            "parentOrganization",
        ):
            yield from objects(data.get(k))


def extract(url, body):
    soup = BeautifulSoup(body, "html.parser")
    for tag in soup.select('meta[name="robots" i],meta[name="FieldatlasResearch" i]'):
        if re.search("noindex|noarchive|nosnippet|none", tag.get("content", ""), re.I):
            raise Failure("restricted_content")
    title = clean(soup.title.get_text(" ") if soup.title else "")[:160]
    host = urlsplit(url).hostname
    facts = {}

    def add(k, v, excerpt, method="HTML"):
        if not isinstance(v, str) or not clean(v):
            return
        v = clean(v)[:180]
        excerpt = clean(excerpt)
        if re.search(PRIVATE, excerpt, re.I) or v not in excerpt:
            return
        if k == "telephone":
            if len(phone(v)) != 10 or re.search(
                r"fax\s*[:.]?\s*$", excerpt.split(v)[0], re.I
            ):
                return
            key = phone(v)
        else:
            key = v.lower()
        if (k, key) in facts or sum(f["field"] == k for f in facts.values()) >= 10:
            return
        i = max(0, excerpt.index(v) - 28)
        facts[k, key] = dict(
            field=k,
            value=v,
            excerpt=excerpt[i : i + 210],
            method=method,
            signal=signal(k, v),
        )
        if k == "address":
            m = re.search(UNIT, v, re.I)
            if m:
                add("suite", m.group(0), v, method)

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, RecursionError):
            continue
        for obj in objects(data):
            if not re.search(
                "Organization|Clinic|Hospital|Business|MedicalCenter|MedicalGroup",
                str(obj.get("@type", "")),
                re.I,
            ):
                continue
            for k, field in [
                ("name", "operating_name"),
                ("legalName", "legal_name"),
                ("openingHours", "hours"),
                ("medicalSpecialty", "specialty"),
                ("telephone", "telephone"),
            ]:
                vals = obj.get(k, [])
                for v in vals if isinstance(vals, list) else [vals]:
                    if isinstance(v, str):
                        add(field, v, k + " " + v, "JSON-LD")
            a = obj.get("address")
            if isinstance(a, dict):
                v = " ".join(
                    clean(a.get(k, ""))
                    for k in (
                        "streetAddress",
                        "addressLocality",
                        "addressRegion",
                        "postalCode",
                    )
                )
                if re.search(r"\d", v):
                    add("address", v, v, "JSON-LD")
    for el in soup.select(
        "script,style,noscript,iframe,form,svg,[hidden],.testimonial,.review,blockquote,article.comment"
    ):
        el.decompose()
    for el in soup.select('meta[property="og:site_name"],[itemprop=legalName]'):
        v = el.get("content") or el.get_text(" ")
        add(
            "legal_name" if el.has_attr("itemprop") else "operating_name",
            v,
            v,
            "Metadata",
        )
    for el in soup.select("address,[itemprop=address]"):
        text = clean(el.get_text(" "))
        if re.search(r"\d+ .{2,110}\d{5}", text, re.I) and len(text) < 150:
            match = re.search(ADDRESS, text, re.I)
            if match:
                add("address", match[0], text, "Structured HTML")
    for el in soup.select('a[href^="tel:" i],[itemprop=telephone]'):
        v = el.get("href", el.get("content", el.get_text(" "))).removeprefix("tel:")
        if re.search(
            r"(?:fax|cell|mobile|direct)\s*[:.]?\s*$",
            str(el.previous_sibling or "")[-30:],
            re.I,
        ):
            continue
        if not re.search(
            "fax|mobile|cell|direct", el.get_text(" "), re.I
        ) and re.fullmatch(r"[0-9 ()+.-]{10,23}", v):
            add("telephone", v, "tel:" + v, "Telephone link")
    for el in soup.select('a[href*="referral" i],a[href*="appointment" i]'):
        v = clean(el.get_text(" "))
        if re.search(r"refer|appoint", v, re.I):
            add(
                "referral" if "refer" in v.lower() else "appointment",
                v,
                v,
                "Published link",
            )
    text = clean((soup.body or soup).get_text(" "))[:150000]
    if not text and not facts:
        raise Failure("empty_page")
    for field, pattern in {"address": ADDRESS, "telephone": PHONE, **PATTERNS}.items():
        for m in re.finditer(pattern, text, re.I):
            if (
                field == "address"
                and len(
                    re.findall(
                        r"\b\d{3,6}\b",
                        re.split(UNIT, m[0][:-5], flags=re.I)[0],
                    )
                )
                > 1
            ):
                continue
            if field == "telephone" and re.search(
                r"(?:fax|cell|direct|mobile|fax number|f)\s*[:.]?\s*$",
                text[: m.start()][-22:],
                re.I,
            ):
                continue
            v = m[0]
            if field in ("role", "specialty", "telephone", "address"):
                ex = v
            else:
                ex = text[m.start() : m.end() + 50]
            add(field, v, ex)
    if (
        title
        and re.search(
            r"clinic|orthop|heart|cardio|digestive|gastro|physician|medical|health|hospital",
            title,
            re.I,
        )
        and not re.search(r"\b(?:Dr\.|MD|M\.D\.)", title)
    ):
        add("page_title", title, title, "Title")
    source = next(
        (f["value"] for f in facts.values() if f["field"] == "operating_name"), host
    )
    return dict(
        url=url,
        title=title,
        organization=source,
        hash=hashlib.sha256(body).hexdigest(),
        retrieved=now(),
        facts=list(facts.values()),
    )


def augment(page, budget):
    snippets = [x["excerpt"] for x in page["facts"] if x["field"] in PATTERNS][:20]
    if snippets:
        claims = list(grounded(model_extract(snippets, budget, PATTERNS), snippets))
        for field, value, excerpt in claims:
            if not any(
                f["field"] == field and f["value"] == value for f in page["facts"]
            ):
                page["facts"].append(
                    dict(
                        field=field,
                        value=value,
                        excerpt=excerpt,
                        method="Grounded model",
                        signal=signal(field, value),
                    )
                )
