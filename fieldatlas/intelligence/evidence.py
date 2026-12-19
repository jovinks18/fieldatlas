"""Immutable public observations and explicit checks against source fields."""
from collections import defaultdict
from datetime import date
import re
from urllib.parse import urlsplit

from .model import require, score

FIELDS = ("evidence_id", "organization_id", "address_id", "evidence_type", "source_url",
          "source_name", "observed_value", "verification_status", "checked_at", "reviewer",
          "notes", "source_sha256", "supersedes")
TYPES = ("public_address", "telephone", "outpatient", "vendor_access", "unit")
STATES = {"verified", "unverified", "missing", "conflicting", "not_applicable", "negative"}


def active(records, snapshot):
    by_id = {}
    retired = set()
    for r in records:
        require(set(r) == set(FIELDS) and all(isinstance(v, str) and
                (v.strip() or k in ("supersedes","notes")) for k,v in r.items()), "Invalid evidence fields")
        require(r["evidence_type"] in TYPES and r["verification_status"] in STATES,
                "Unknown evidence type or status")
        require(re.fullmatch("[a-f0-9]{64}", r["source_sha256"]) and
                urlsplit(r["source_url"]).scheme in ("http","https") and urlsplit(r["source_url"]).hostname,
                "Evidence needs a snapshot and source URL")
        date.fromisoformat(r["checked_at"])
        if r["verification_status"] == "verified" and r["evidence_type"] in ("outpatient","vendor_access","unit"):
            require(r["observed_value"] == "yes" and r["notes"].strip(),
                    "Explicit yes and supporting notes required for access or unit evidence")
        require(r["evidence_id"] not in by_id, "Duplicate evidence ID")
        by_id[r["evidence_id"]] = r
    for r in records:
        if old := r["supersedes"]:
            prior = by_id.get(old)
            require(prior and old not in retired and prior["checked_at"] <= r["checked_at"] and
                    all(prior[k] == r[k] for k in ("organization_id","address_id","source_sha256","evidence_type")),
                    "Invalid evidence replacement")
            retired.add(old)
            seen = {r["evidence_id"]}
            while old:
                require(old in by_id and old not in seen, "Invalid evidence chain")
                seen.add(old)
                old = by_id[old]["supersedes"]
    result = defaultdict(list)
    for key, r in sorted(by_id.items()):
        if key not in retired and r["source_sha256"] == snapshot:
            result[r["organization_id"], r["address_id"]].append(r)
    return result


def resolve(kind, observations, row):
    evidence = [r for r in observations if r["evidence_type"] == kind]
    statuses = {r["verification_status"] for r in evidence}
    if "conflicting" in statuses or {"negative","verified"} <= statuses:
        return "conflicting"
    if kind == "telephone":
        if "multiple_phones" in row["quality_flags"]:
            return "conflicting"
        if "verified" in statuses:
            numbers = {re.sub(r"\D", "", r["observed_value"]) for r in evidence
                       if r["verification_status"] == "verified"}
            if numbers != {row["phone"]} or not re.fullmatch("[0-9]{10}", row["phone"] or ""):
                return "conflicting"
        if not row["phone"] and not statuses:
            return "missing"
    for state in ("negative", "verified", "missing", "unverified", "not_applicable"):
        if state in statuses:
            return state
    return "unverified"


def assess(row, observations, cfg):
    risks = set(filter(None, row["quality_flags"].split("|")))
    if row.get("roster_collision"):
        risks.add("roster_collision")
    states = {k: resolve(k, observations, row) for k in TYPES}
    states["address"] = ("conflicting" if "ambiguous_location" in risks else
                         "missing" if not all(row[k] for k in ("adr_ln_1","city","state","zip_code"))
                         else "verified")
    states["identity"] = ("conflicting" if "inconsistent_name" in risks else
                          "verified" if row["facility_name"] and row["org_pac_id"] else "missing")
    notes = {
        "address": "CMS street, city, state and ZIP completeness. Unit suppression reduces credit.",
        "identity": "CMS group ID and consistent display name only. Ownership unknown.",
        "telephone": "Single ten-digit CMS number compared with public telephone evidence.",
        "public_address": "Public street listing compared with this CMS group and site."
    }
    for key, state in states.items():
        if state in ("negative", "conflicting"):
            risks.add(f"{key}_{state}")
    weights = cfg["confidence"]
    total = sum(w for k,w in weights.items() if states[k] != "not_applicable")
    details = {}
    covered = quality = 0
    for k, w in weights.items():
        state = states[k]
        weight = 100*w/total if state != "not_applicable" else 0
        if state == "verified":
            factor = cfg["policy"]["suppressed"] if k == "address" and "suite_suppressed" in risks else 1
        else:
            factor = cfg["policy"].get(state, 0)
        if state in ("verified","conflicting","negative"):
            covered += weight
            quality += weight*factor
        details[k] = dict(status=state, factor=factor, weight=weight,
                          points=round(weight*factor,6), explanation=notes[k])
    return dict(confidence=score({k:v["points"] for k,v in details.items()}),
                coverage=round(covered,2), observed_quality=round(100*quality/covered,2) if covered else None,
                states=states, risks=sorted(risks), details=details)
