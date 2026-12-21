"""The external API is operator-defined. Only these scalar business fields can cross into SQLite."""
from datetime import datetime, timezone, date
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import urlsplit
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FIELDS = {
    "representatives": "name start_date",
    "organizations": "name cms_org_id phone owner_id acquisition_source",
    "locations": "name organization_id cms_site_id cms_org_id address suite city state zip phone owner_id",
    "contacts": "name organization_id location_id role decision_maker",
    "opportunities": "organization_id location_id owner_id stage opened_at closed_at reason_code acquisition_source amount currency",
    "stage_history": "opportunity_id stage occurred_at",
    "ownership_history": "organization_id location_id opportunity_id owner_id occurred_at",
    "activities": "kind representative_id organization_id location_id opportunity_id contact_id occurred_at",
    "tasks": "representative_id organization_id location_id opportunity_id due_at completed_at",
    "partners": "name",
    "introductions": "partner_id organization_id opportunity_id representative_id occurred_at",
}
FIELDS = {
    k: ["external_id", *v.split(), "updated_at", "archived"] for k, v in FIELDS.items()
}
REQUIRED = {
    "stage_history": ["opportunity_id", "stage", "occurred_at"],
    "ownership_history": ["owner_id", "occurred_at"],
    "activities": ["kind", "occurred_at"],
    "introductions": ["partner_id"],
}
METRICS = {
    "Rep start dates": ["representatives.start_date"],
    "Branch coverage": ["locations.organization_id", "organizations.external_id"],
    "Buyer roles": ["contacts.role", "contacts.decision_maker"],
    "Pipeline by stage": ["opportunities.stage"],
    "Stage transitions": [
        "stage_history.stage",
        "stage_history.occurred_at",
        "stage_history.opportunity_id",
    ],
    "Ownership changes": [
        "ownership_history.owner_id",
        "ownership_history.occurred_at",
    ],
    "Rep activity mix": [
        "activities.representative_id",
        "activities.kind",
        "activities.occurred_at",
    ],
    "Follow-up completion": ["tasks.due_at", "tasks.completed_at"],
    "Partner introductions": ["introductions.partner_id", "introductions.occurred_at"],
    "Win/loss reasons": ["opportunities.stage", "opportunities.reason_code"],
    "Acquisition sources": ["opportunities.acquisition_source"],
}
STAGES = ("open", "won", "lost", "excluded")
KINDS = ("call", "visit", "meeting", "demo")
# Block sensitive subtrees, not just leaf keys. Paths are selectors, never expressions.
BLOCKED = re.compile(
    r"patient|clinical|diagnos|medication|prescription|treatment|symptom|recording|transcript|audio|video|"
    r"notes?|comment|description|text|message|summary|narrative|content|body|attachment|birth|medical|"
    r"insurance|healthrecord|socialsecurity|password|secret|token|apikey|credential|authorization|cookie|"
    r"(?:^|_)(?:dob|mrn|ssn|phi|ehr|emr|icd|cpt)(?:_|$)",
    re.I,
)
KEY = r"[A-Za-z_][A-Za-z0-9_-]{0,62}"


class Problem(Exception):
    """Only messages written here may be shown or saved."""


def require(ok, message):
    if not ok:
        raise Problem(message)


def sensitive(k):
    # Also recognize camelCase and separator variants such as contactDOB.
    words = re.sub(r"([a-z])([A-Z])", r"\1_\2", k)
    words = re.sub(r"[^a-zA-Z0-9]", "_", words)
    return BLOCKED.search(words) or BLOCKED.search(words.replace("_", ""))


def safe_path(path):
    return (
        isinstance(path, str)
        and 0 < len(path) <= 180
        and len(path.split(".")) <= 10
        and all(re.fullmatch(KEY, k) and not sensitive(k) for k in path.split("."))
    )


def get(record, path):
    for k in path.split(".") if path else ():
        if not isinstance(record, dict):
            return None
        record = record.get(k)
    return record


def resource_path(path):
    return bool(
        re.fullmatch(r"/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?", path)
        and not set(path.split("/")) & {".", ".."}
    )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Resource(Strict):
    path: str = Field(max_length=200)
    items: str = ""
    fields: dict[str, str] = Field(default_factory=dict)
    pagination: Literal["single", "page", "offset", "cursor"] = "single"
    parameter: str = ""
    size_parameter: str = ""
    size: int = Field(default=100, ge=1, le=500)
    start: int = Field(default=1, ge=0, le=1000000)
    next_cursor: str = ""
    since: str = ""

    @model_validator(mode="after")
    def validate_paths(self):
        if not resource_path(self.path) or sensitive(self.path):
            raise ValueError("Invalid resource path")
        if (
            not all(safe_path(p) for p in self.fields.values())
            or self.items
            and not safe_path(self.items)
        ):
            raise ValueError("Invalid selector")
        params = [p for p in [self.parameter, self.size_parameter, self.since] if p]
        if len(set(params)) != len(params) or any(
            not re.fullmatch(KEY, p) for p in params
        ):
            raise ValueError("Invalid parameter")
        if self.pagination != "single" and not self.parameter:
            raise ValueError("Missing paging parameter")
        if self.pagination == "cursor" and not re.fullmatch(
            KEY + r"(?:\." + KEY + r"){0,8}", self.next_cursor
        ):
            raise ValueError("Missing cursor selector")
        return self


def code(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[\w][\w .:/+-]{0,63}", value))


class Config(Strict):
    base_url: str = Field(max_length=300)
    auth: Literal["bearer", "api_key"] = "bearer"
    header: str = "X-API-Key"
    resources: dict[str, Resource] = Field(min_length=1, max_length=len(FIELDS))
    stages: dict[str, Literal["open", "won", "lost", "excluded"]] = Field(
        default_factory=dict, max_length=80
    )
    activity_types: dict[str, Literal["call", "visit", "meeting", "demo"]] = Field(
        default_factory=dict, max_length=80
    )
    budget: int = Field(default=30, ge=1, le=120)
    retries: int = Field(default=1, ge=0, le=2)
    timeout: int = Field(default=8, ge=2, le=20)

    @model_validator(mode="after")
    def validate_config(self):
        raw = self.base_url
        if not re.fullmatch(
            r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[\w./~-]*)?", raw, re.ASCII
        ):
            raise ValueError("HTTPS required")
        u = urlsplit(raw)
        if (
            not u.hostname
            or not u.hostname.isascii()
            or "." not in u.hostname
            or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s)
                for s in u.hostname.split(".")
            )
            or u.hostname.endswith((".localhost", ".local"))
            or not u.hostname.split(".")[-1].isalpha()
            or u.port == 0
        ):
            raise ValueError("Invalid origin")
        if u.path not in ("", "/") and (not resource_path(u.path) or sensitive(u.path)):
            raise ValueError("Invalid base path")
        self.base_url = (
            "https://"
            + u.hostname
            + (f":{u.port}" if u.port not in (443, None) else "")
            + u.path.rstrip("/")
        )
        if not re.fullmatch(r"X-[A-Za-z0-9-]{1,48}", self.header, re.I) or re.match(
            r"X-(Forwarded|Host|Original|Rewrite|Http|Method|Real-|Proxy|Override)",
            self.header,
            re.I,
        ):
            raise ValueError("Invalid header")
        if any(not code(k) for k in [*self.stages, *self.activity_types]):
            raise ValueError("Invalid category")
        for name, r in self.resources.items():
            if name not in FIELDS or set(r.fields) - set(FIELDS[name]):
                raise ValueError("Unsupported field")
        return self

    def missing(self, name):
        r = self.resources[name]
        needed = ["external_id", *REQUIRED.get(name, [])]
        if r.since:
            needed.append("updated_at")
        gaps = [k for k in needed if not r.fields.get(k)]
        if name == "ownership_history" and not set(r.fields) & {
            "organization_id",
            "location_id",
            "opportunity_id",
        }:
            gaps.append("ownership target")
        return gaps


def gaps(cfg, fields):
    """List unmapped prerequisites. A tuple of fields is met by any one of them."""
    mapped = (
        {name + "." + k for name, r in cfg.resources.items() for k in r.fields}
        if cfg
        else set()
    )
    missing, providers = [], set()
    for item in fields:
        options = item if isinstance(item, tuple) else (item,)
        found = [k for k in options if k in mapped]
        ready = [k for k in found if not cfg.missing(k.split(".")[0])]
        if not found:
            missing.append(" or ".join(options))
        if ready or found or len(options) == 1:
            # One complete alternative is enough, so ignore any incomplete others.
            providers.add((ready or found or options)[0].split(".")[0])
    for resource in sorted(providers):
        if cfg and resource in cfg.resources:
            missing.extend(
                resource + "." + k
                for k in cfg.missing(resource)
                if resource + "." + k not in missing
            )
    if "opportunities.stage" in fields and (not cfg or not cfg.stages):
        missing.append("stage definitions")
    return missing


def timestamp(v):
    try:
        t = datetime.fromisoformat(v)
        if t.tzinfo is None:
            raise ValueError
        return t.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        raise Problem("Expected a timestamp with a UTC offset.") from None


def cents(v):
    """Contract values become integer cents, so totals never accumulate float error."""
    require(type(v) in (int, float, str), "Expected a numeric contract value.")
    try:
        value = Decimal(str(v).strip()) * 100
        require(
            value.is_finite() and 0 <= value <= 10**13 and value == int(value),
            "Expected a positive contract value with at most two decimals.",
        )
    except InvalidOperation:
        raise Problem("Expected a numeric contract value.") from None
    return int(value)


def scalar(field, v, secret):
    if v is None or v == "":
        return None
    if field in ("archived", "decision_maker"):
        require(isinstance(v, (int, bool)) and v in (0, 1), "Expected a boolean flag.")
        return int(v)
    if field == "amount":
        return cents(v)
    require(type(v) in (int, str), "Expected a scalar commercial field.")
    text = str(v).strip()
    require(
        bool(text)
        and secret not in text
        and not re.search(
            r"[\x00-\x1f<>@]|https?://|bearer\s|(?:MRN|SSN|DOB|patient|diagnosis)\b",
            text,
            re.I,
        ),
        "Unsafe commercial value. Review mapping.",
    )
    if field.endswith("_at"):
        return timestamp(text)
    if field == "start_date":
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            raise Problem("Expected an ISO date.") from None
    if field.endswith("_id"):
        valid = re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.:/-]{0,127}", text)
    elif field == "phone":
        valid = re.fullmatch(r"[0-9 +().-]{10,24}", text) and re.fullmatch(
            r"1?[0-9]{10}", re.sub(r"\D", "", text)
        )
    elif field == "zip":
        valid = re.fullmatch(r"\d{5}(?:-?\d{4})?", text)
    elif field == "currency":
        valid = re.fullmatch(r"[A-Z]{3}", text)
    elif field == "state":
        valid = re.fullmatch(r"[A-Za-z]{2}", text)
    elif field in ("name", "address", "suite", "city", "role"):
        valid = re.fullmatch(r"[\w #',.()&/’+-]{1,112}", text)
    else:
        valid = code(text)
    require(valid, "Invalid commercial value. Check field types and lengths.")
    return text


def project(cfg, name, record, secret):
    r = cfg.resources[name]
    row = {k: scalar(k, get(record, p), secret) for k, p in r.fields.items()}
    require(row.get("external_id"), "Missing stable external ID.")
    if r.since:
        require(row.get("updated_at"), "Missing incremental timestamp.")
    if row.get("archived"):
        return row
    require(
        all(row.get(k) for k in REQUIRED.get(name, [])),
        "Missing required commercial field.",
    )
    if name == "ownership_history":
        require(
            sum(
                bool(row.get(k))
                for k in ("organization_id", "location_id", "opportunity_id")
            )
            == 1,
            "Expected one ownership target.",
        )
    if name == "activities":
        kind = row["kind"]
        row["kind"] = cfg.activity_types.get(kind, kind.lower())
        require(row["kind"] in KINDS, "Unmapped activity type.")
    return row
