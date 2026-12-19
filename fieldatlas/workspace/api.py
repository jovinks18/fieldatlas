"""Loopback-only local workspace. All writes target SQLite."""
from contextlib import asynccontextmanager, closing
from datetime import date
import csv
import io
import json
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from ..source import now
from .queries import Filters, Page, Target, Site, query, rankings
from .state import Workspace, log

router = APIRouter(prefix="/api/v1")
Params = Annotated[Filters, Query()]
Strategy = Literal["baseline", "fit", "focused", "expansion"]


def workspace(req: Request):
    return req.app.state.workspace


def connection(req: Request):
    with closing(workspace(req).open()) as db, db:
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


class Name(Body):
    name: str = Field(min_length=1, max_length=80)


class Members(Body):
    ids: list[str] = Field(min_length=1, max_length=5000)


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


class Detail(BaseModel):
    id: str
    run_id: str
    account: dict
    components: dict
    geo: dict
    evidence: list[dict]
    source: dict
    history: list[dict]
    brief: dict | None
    branches: list[Site]


@router.get("/health")
def health(ws: WS) -> dict:
    return {"ok": True, "release": ws.source["release"], "snapshot": ws.sha}


@router.get("/summary")
def summary(db: DB, ws: WS, filters: Params) -> dict:
    result = query(db, filters, True)
    return {
        **health(ws),
        "total": result["total"],
        "mapped": result["mapped"],
        "groups": len({r["org"] for r in result["items"]}),
        "runs": {t: v[0] for t, v in ws.runs.items()},
    }


@router.get("/accounts", response_model=Page)
@router.get("/verification", response_model=Page)
def accounts(db: DB, filters: Params):
    return query(db, filters)


@router.get("/map", response_model=Page)
def map_sites(db: DB, filters: Params):
    return query(db, filters, True)


@router.get("/export.csv")
def export(db: DB, filters: Params):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=Site.model_fields, extrasaction="ignore")
    writer.writeheader()
    for r in query(db, filters, True)["items"]:
        writer.writerow(
            {
                k: (
                    "'" + v
                    if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                    else v
                )
                for k, v in r.items()
            }
        )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="fieldatlas.csv"'},
    )


@router.get("/accounts/{sid}", response_model=Detail)
def detail(sid: str, db: DB, ws: WS, specialty: Target = "orthopedic"):
    check((specialty, sid) in ws.facts)
    return ws.detail(db, specialty, sid)


@router.get("/accounts/{sid}/brief")
def get_brief(sid: str, db: DB, ws: WS, specialty: Target = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)["brief"]
    check(result, "No eligible brief")
    return result


@router.get("/accounts/{sid}/scores")
def scores(sid: str, db: DB, ws: WS, specialty: Target = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)
    return {k: result[k] for k in ("run_id", "account", "components")}


@router.get("/accounts/{sid}/evidence")
def evidence(sid: str, db: DB, ws: WS, specialty: Target = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)
    return {k: result[k] for k in ("evidence", "history")}


@router.get("/organizations/{org}", response_model=Page)
def organization(org: str, db: DB, specialty: Target = "orthopedic"):
    result = query(db, Filters(org=org, specialty=specialty, scope="all"), True)
    check(result["total"], "Unknown organization")
    return result


def change(ws, db, sid, t, review, save):
    current = detail(sid, db, ws, t)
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

    old = {s: state(s, history) for s in ws.runs}
    new = {s: state(s, history + additions) for s in ws.runs}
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


@router.post("/accounts/{sid}/evidence/preview")
def preview(
    sid: str, review: Review, db: DB, ws: WS, specialty: Target = "orthopedic"
) -> dict:
    return change(ws, db, sid, specialty, review, False)


@router.post("/accounts/{sid}/evidence")
def record(
    sid: str, review: Review, db: DB, ws: WS, specialty: Target = "orthopedic"
) -> dict:
    return change(ws, db, sid, specialty, review, True)


@router.get("/scenarios")
def scenarios(db: DB, specialty: Target = "orthopedic") -> dict[str, list[Site]]:
    return rankings(db, specialty)


@router.get("/scenarios/compare")
def compare(
    db: DB,
    specialty: Target = "orthopedic",
    left: Strategy = "fit",
    right: Strategy = "baseline",
) -> dict:
    groups = rankings(db, specialty)
    a, b = ({r["org"] for r in groups[k][:10]} for k in (left, right))
    return {
        "rankings": groups,
        "common": sorted(a & b),
        "jaccard": len(a & b) / len(a | b) if a | b else None,
    }


@router.get("/lists")
def lists(db: DB) -> list[dict]:
    return [
        dict(r)
        for r in db.execute(
            """SELECT l.*,count(m.site_id) AS size FROM lists l
        LEFT JOIN members m ON m.list_id=l.id GROUP BY l.id ORDER BY l.name"""
        )
    ]


def existing(db, lid):
    check(
        db.execute("SELECT 1 FROM lists WHERE id=?", [lid]).fetchone(), "Unknown list"
    )


@router.post("/lists", status_code=201)
def create(body: Name, db: DB) -> dict:
    lid = uuid4().hex
    try:
        db.execute("INSERT INTO lists VALUES(?,?,?)", (lid, body.name, now()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "List name in use")
    log(db, "create", lid, body.name)
    return {"id": lid, "name": body.name}


@router.patch("/lists/{lid}")
def rename(lid: str, body: Name, db: DB) -> dict:
    existing(db, lid)
    try:
        db.execute("UPDATE lists SET name=? WHERE id=?", (body.name, lid))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "List name in use")
    log(db, "rename", lid, body.name)
    return {"id": lid, "name": body.name}


@router.delete("/lists/{lid}")
def delete(lid: str, db: DB, confirm: bool = False) -> dict:
    check(confirm, "Confirmation required", 422)
    existing(db, lid)
    log(
        db,
        "delete",
        lid,
        [
            r[0]
            for r in db.execute("SELECT site_id FROM members WHERE list_id=?", [lid])
        ],
    )
    db.execute("DELETE FROM lists WHERE id=?", [lid])
    return {"deleted": True}


@router.post("/lists/{lid}/accounts")
def add(lid: str, body: Members, db: DB, ws: WS) -> dict:
    existing(db, lid)
    check(all(("orthopedic", s) in ws.facts for s in body.ids))
    db.executemany(
        "INSERT OR IGNORE INTO members VALUES(?,?)", [(lid, i) for i in body.ids]
    )
    log(db, "add", lid, body.ids)
    return {"saved": True}


@router.delete("/lists/{lid}/accounts/{sid}")
def remove(lid: str, sid: str, db: DB) -> dict:
    existing(db, lid)
    check(
        db.execute(
            "DELETE FROM members WHERE list_id=? AND site_id=?", (lid, sid)
        ).rowcount
    )
    log(db, "remove", lid, sid)
    return {"removed": True}


def create_app(data=None, path=None):
    @asynccontextmanager
    async def lifespan(app):
        folder = Path(data or os.environ.get("FIELDATLAS_DATA", "data"))
        app.state.workspace = Workspace(
            folder,
            Path(path or os.getenv("FIELDATLAS_STATE", folder / "workspace.sqlite")),
        )
        yield

    app = FastAPI(title="Fieldatlas", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    app.include_router(router)
    return app


app = create_app()
