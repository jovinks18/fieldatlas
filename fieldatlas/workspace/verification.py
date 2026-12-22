"""Shared SQLite transaction and evidence rules for manual and research review."""
from contextlib import closing
from datetime import date
import json
import sqlite3
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from ..source import now
from .state import Workspace, log


def workspace(req: Request):
    return req.app.state.workspace


def connection(req: Request):
    with closing(workspace(req).open()) as db, db:
        if (
            req.method == "GET"
            and req.query_params.get("market")
            and req.url.path.removeprefix("/api/v1/")
            in (
                "accounts",
                "summary",
                "verification",
                "verification/counts",
                "map",
                "export.csv",
                "scenarios",
                "scenarios/compare",
            )
        ):
            from ..markets.territory import prepare

            prepare(workspace(req), db, req.query_params["market"])
        if req.method != "GET":
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("BEGIN")
        yield db


DB = Annotated[sqlite3.Connection, Depends(connection)]
WS = Annotated[Workspace, Depends(workspace)]


def check(valid, message="Unknown location", code=404):
    if not valid:
        raise HTTPException(code, message)


class Body(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Review(Body):
    source_url: HttpUrl
    source_type: Literal[
        "Practice website",
        "Health system",
        "Public directory",
        "Vendor policy",
        "Other public source",
    ]
    checked_at: date
    notes: str = Field(min_length=4, max_length=1600)
    checks: dict[
        Literal[
            "public_address",
            "telephone",
            "identity",
            "outpatient",
            "vendor_access",
            "unit",
        ],
        Literal["verified", "unverified", "conflicting", "negative", "missing"],
    ]
    phone: str = Field("", max_length=25)
    replace: list[str] = Field(default_factory=list)
    revision: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_review(self):
        if not self.checks or self.checked_at > date.today():
            raise ValueError("Select a check and a nonfuture date")
        if (
            self.checks.get("telephone") in {"verified", "conflicting"}
            and not self.phone
        ):
            raise ValueError("Include the observed number")
        return self


def change(ws, db, sid, t, review, save):
    check((t, sid) in ws.facts)
    current = ws.detail(db, t, sid)
    revision = current["history"][0]["seq"] if current["history"] else 0
    check(
        revision == review.revision,
        "Evidence changed. Reopen the location and preview again.",
        409,
    )
    replacements = {
        e["evidence_type"]: e
        for e in current["evidence"]
        if e["evidence_id"] in review.replace
    }
    check(
        len(replacements) == len(review.replace)
        and replacements.keys() <= review.checks.keys()
        and all(
            e["checked_at"] <= review.checked_at.isoformat()
            for e in replacements.values()
        ),
        "Only supersede one prior observation per updated check with an equal or later date",
        422,
    )
    a = current["account"]
    history = ws.history(db, sid)
    additions = []
    for kind, status in review.checks.items():
        value = {
            "telephone": review.phone,
            "public_address": " ".join(filter(None, [a["adr_ln_1"], a["adr_ln_2"]])),
            "identity": a["facility_name"],
        }.get(kind, "yes" if status == "verified" else status)
        check(
            status != "verified" or bool(value),
            "Verified observation needs a value",
            422,
        )
        additions.append(
            dict(
                evidence_id=uuid4().hex,
                organization_id=a["org_pac_id"],
                address_id=a["adrs_id"],
                evidence_type=kind,
                verification_status=status,
                observed_value=value or status,
                source_url=str(review.source_url),
                source_name=review.source_type,
                reviewer="Local operator",
                checked_at=review.checked_at.isoformat(),
                notes=review.notes,
                source_sha256=ws.sha,
                supersedes=replacements.get(kind, {}).get("evidence_id", ""),
            )
        )

    def state(s, obs):
        item = ws.calculate(s, sid, obs)[0]
        return {
            k: item[k] for k in ("readiness", "confidence", "coverage", "next_action")
        }

    old = {s: state(s, history) for s in ws.models}
    new = {s: state(s, history + additions) for s in ws.models}
    if save:
        for s, v in new.items():
            db.execute(
                """UPDATE projection SET readiness=?,confidence=?,coverage=?,action=?
                       WHERE id=? AND specialty=?""",
                (*v.values(), sid, s),
            )
        db.execute(
            """INSERT INTO observations(snapshot,site_id,payload,created_at,previous_scores,new_scores)
                    VALUES (?,?,?,?,?,?)""",
            (
                ws.sha,
                sid,
                json.dumps(additions),
                now(),
                json.dumps(old),
                json.dumps(new),
            ),
        )
        log(db, "verify", sid, additions)
    return {"before": old[t], "after": new[t], "saved": save}
