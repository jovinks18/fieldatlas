"""Research transactions share the established verification preview and commit path."""
from datetime import datetime
import json
import os
import sqlite3
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import Field

from ..workspace.verification import Body, DB, WS, Review, change, check
from ..workspace.state import log
from ..workspace.queries import AnyTarget
from ..source import now
from . import jobs
from .providers import validate, Failure
from .extract import phone
from ..discovery import service

router = APIRouter(prefix="/api/v1/research")


class Start(Body):
    ids: list[str] = Field(min_length=1, max_length=150)
    specialty: AnyTarget | Literal["all"] = "all"
    urls: list[str] = Field(default_factory=list, max_length=5)
    category: Literal[
        "Practice", "Location", "Health system", "Government", "Directory"
    ] = "Location"
    provider: Literal["manual", "brave"] = "manual"
    limit: int = Field(default=8, ge=1, le=20)
    usd: float = Field(default=0, ge=0, le=5)
    model: bool = False
    permitted: bool = False


class Decision(Body):
    action: Literal["ACCEPT", "REJECT", "FLAG", "CORRECT"]
    notes: str = Field(min_length=4, max_length=1100)
    correction: str = Field(default="", max_length=240)
    revision: int = Field(ge=0)
    version: int = Field(ge=0)


def find(db, ws, jid):
    r = db.execute(
        "SELECT * FROM research_jobs WHERE id=? AND snapshot=?", [jid, ws.sha]
    ).fetchone()
    check(r, "Unknown research job")
    return r


def queue(db, ws, site, t, opts):
    try:
        return jobs.enqueue(db, ws, site, t, opts)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Location already queued or running")
    except ValueError:
        raise HTTPException(404, "Unknown account")


@router.get("")
def index(db: DB, ws: WS) -> dict:
    return dict(
        jobs=jobs.summary(db, ws.sha),
        search=bool(
            os.getenv("BRAVE_SEARCH_API_KEY")
            and os.getenv("RESEARCH_ALLOWED_DOMAINS")
            and os.getenv("RESEARCH_SEARCH_USD")
        ),
        model=all(
            os.getenv("RESEARCH_MODEL" + s) for s in ("", "_URL", "_KEY", "_MAX_USD")
        ),
    )


@router.post("", status_code=201)
def start(body: Start, db: DB, ws: WS) -> list[str]:
    check(body.permitted, "Confirm permission to retrieve the source", 422)
    check(
        body.provider == "brave" or body.urls,
        "Provide a source URL or enable search",
        422,
    )
    check(body.usd * len(body.ids) <= 5, "Batch cost ceiling is $5", 422)
    urls = {}
    for url in body.urls:
        try:
            validate(url)
        except Failure:
            raise HTTPException(422, "Public HTTP(S) business URL required")
        urls[url] = body.category
    created = []
    for sid in dict.fromkeys(body.ids):
        row = db.execute(
            "SELECT specialty FROM projection WHERE id=? ORDER BY eligible DESC,fit DESC,specialty LIMIT 1",
            [sid],
        ).fetchone()
        check(row, "Unknown account")
        t = row[0] if body.specialty == "all" else body.specialty
        created.append(
            queue(
                db,
                ws,
                sid,
                t,
                dict(
                    urls=urls,
                    limit=body.limit,
                    usd=body.usd,
                    provider=body.provider,
                    model=body.model,
                ),
            )
        )
    return created


@router.get("/{jid}")
def inspect(jid: str, db: DB, ws: WS) -> dict:
    job = find(db, ws, jid)
    d = ws.detail(db, job["specialty"], job["site"])
    return dict(
        job=dict(job),
        account=d["account"],
        existing=d["evidence"],
        revision=d["history"][0]["seq"] if d["history"] else 0,
        sources=jobs.source_details(db, jid),
        discovery=service.trace(db, jid),
        queries=service.queries_for(db, jid),
    )


@router.post("/{jid}/cancel")
def cancel(jid: str, db: DB, ws: WS) -> dict:
    find(db, ws, jid)
    check(jobs.cancel(db, jid), "Job has already finished", 409)
    return {"cancelled": True}


@router.post("/{jid}/retry")
def retry(jid: str, db: DB, ws: WS) -> dict:
    j = find(db, ws, jid)
    check(
        json.loads(j["options"])["provider"] != "tavily",
        "Preview the discovery budget before starting a new search.",
        409,
    )
    return {"id": queue(db, ws, j["site"], j["specialty"], json.loads(j["options"]))}


@router.post("/{jid}/review/{pid}")
def decide(
    jid: str, pid: str, body: Decision, db: DB, ws: WS, save: bool = False
) -> dict:
    j = find(db, ws, jid)
    p = db.execute(
        """SELECT p.*,s.metadata,s.category FROM proposals p JOIN research_sources s ON p.source=s.id
                    WHERE p.id=? AND s.job=?""",
        [pid, jid],
    ).fetchone()
    check(p, "Unknown proposal")
    if body.action == "ACCEPT":
        check(
            not db.execute(
                """SELECT 1 FROM discovery_reviews v JOIN discovery_results r ON v.result=r.id
          WHERE r.source=? AND v.decision='REJECT'""",
                [p["source"]],
            ).fetchone(),
            "Source rejected. Review a different source.",
            409,
        )
    previous = db.execute(
        "SELECT seq,decision FROM research_reviews WHERE proposal=? ORDER BY seq DESC LIMIT 1",
        [pid],
    ).fetchone()
    check(
        (previous["seq"] if previous else 0) == body.version
        and (not previous or previous["decision"] not in ("ACCEPT", "REJECT")),
        "Already reviewed or changed. Refresh and review again.",
        409,
    )
    check(
        (body.action == "CORRECT") == bool(body.correction),
        "Supply a proposed correction only when recording a correction",
        422,
    )
    detail = ws.detail(db, j["specialty"], j["site"])
    revision = detail["history"][0]["seq"] if detail["history"] else 0
    check(revision == body.revision, "Verification changed. Preview again.", 409)
    state = {
        k: detail["account"][k]
        for k in ("confidence", "coverage", "readiness", "next_action")
    }
    result = dict(
        before=state,
        after=state,
        saved=save,
        reason="Review ledger only. No score-bearing branch check.",
    )
    if (
        body.action == "ACCEPT"
        and p["check_type"] in ("public_address", "telephone")
        and not jobs.directory_evidence(db, p["source"])
    ):
        source = json.loads(p["metadata"])
        review = Review(
            source_url=source["url"],
            source_type={
                "Practice": "Practice website",
                "Location": "Practice website",
                "Health system": "Health system",
            }.get(p["category"], "Public directory"),
            checked_at=datetime.fromisoformat(source["retrieved"]).astimezone().date(),
            notes=f'{body.notes} | {pid} | {p["excerpt"]}',
            checks={p["check_type"]: p["verdict"]},
            phone=phone(p["value"]) if p["check_type"] == "telephone" else "",
            revision=body.revision,
        )
        result = change(ws, db, j["site"], j["specialty"], review, save)
        result["reason"] = (
            p["check_type"]
            + " · "
            + p["verdict"]
            + " · "
            + result["after"]["next_action"]
        )
    if save:
        db.execute(
            """INSERT INTO research_reviews(proposal,decision,correction,notes,reviewed,impact,revision)
                 VALUES(?,?,?,?,?,?,?)""",
            [
                pid,
                body.action,
                body.correction,
                body.notes,
                now(),
                json.dumps(result),
                revision,
            ],
        )
        log(db, "review", pid, body.model_dump())
        db.execute(
            """UPDATE discovery_runs SET stage='COMPLETED',updated=? WHERE job=? AND stage='AWAITING_REVIEW'
          AND NOT EXISTS(SELECT 1 FROM proposals p JOIN research_sources s ON p.source=s.id WHERE s.job=?
          AND NOT EXISTS(SELECT 1 FROM research_reviews v WHERE v.proposal=p.id AND v.decision IN ('ACCEPT','REJECT')))""",
            [now(), jid, jid],
        )
    return result
