"""Only the credential endpoint receives raw secret input. No echoed validation data."""
from contextlib import closing
from typing import Literal
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException, Request, Response

from . import credentials, ledger
from .intelligence import router as intelligence_router
from .crm.api import router as crm_router
from .base import ProviderError
from ..discovery import service
from ..workspace.verification import DB, WS, check
from ..workspace.state import log
from ..source import now

router = APIRouter(prefix="/api/v1")
router.include_router(intelligence_router)
router.include_router(crm_router)


@router.get("/integrations/tavily")
def get_settings(db: DB) -> dict:
    return ledger.status(db)


@router.put("/integrations/tavily")
def configure(db: DB, config: ledger.Settings) -> dict:
    db.execute(
        "UPDATE integration_settings SET config=? WHERE provider=?",
        [config.model_dump_json(), ledger.NAME],
    )
    log(db, "integration-settings", ledger.NAME, config.model_dump())
    if config.stop or not config.enabled:
        db.execute(
            """UPDATE discovery_runs SET stage='CANCELLED',updated=? WHERE job IN
           (SELECT id FROM research_jobs WHERE status IN ('QUEUED','RUNNING'))""",
            [now()],
        )
        db.execute(
            """UPDATE research_jobs SET status='CANCELLED',finished=?,error='Integration stopped'
             WHERE id IN (SELECT job FROM discovery_runs) AND status IN ('QUEUED','RUNNING')""",
            [now()],
        )
    return ledger.status(db)


@router.post("/integrations/tavily/test")
def test_connection(ws: WS) -> dict:
    with closing(ws.open()) as db:
        return ledger.validate(db)


@router.api_route(
    "/integrations/{provider}/credential",
    methods=["PUT", "DELETE"],
    include_in_schema=False,
)
async def credential(req: Request, ws: WS, provider: Literal["openai", "tavily"]):
    check(
        req.headers.get("x-fieldatlas") == "local"
        and req.headers.get("content-type") == "application/octet-stream",
        "Local credential request required",
        403,
    )
    raw = await req.body()
    check(
        len(raw) <= (512 if provider == "openai" else 220) and raw.isascii(),
        "Invalid credential format",
        422,
    )
    value = raw.decode().strip() if req.method == "PUT" else None
    check(
        credentials.write(value, provider),
        f"Could not update macOS Keychain. Check access or configure {credentials.ENV[provider]} in the API shell.",
        409,
    )
    with closing(ws.open()) as db, db:
        db.execute(
            "UPDATE integration_settings SET status=NULL,credential_id=NULL,validated=NULL,balance=NULL WHERE provider=?",
            [provider],
        )
        log(db, "configure" if value else "remove", provider, {})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/integrations/tavily/usage")
def usage(db: DB) -> list[dict]:
    return [
        dict(r)
        for r in db.execute(
            "SELECT * FROM provider_usage ORDER BY epoch DESC LIMIT 100"
        )
    ]


@router.post("/discovery/preview")
def estimate(db: DB, plan: service.Plan) -> dict:
    try:
        return service.preview(db, plan)
    except ProviderError as e:
        raise HTTPException(422, e.status)


@router.post("/discovery", status_code=201)
def queue(db: DB, ws: WS, plan: service.Plan) -> list[str]:
    try:
        return service.enqueue(db, ws, plan)
    except ProviderError as e:
        raise HTTPException(409, e.status)


@router.get("/accounts/{sid}/discovery")
def history(db: DB, ws: WS, sid: str) -> list[dict]:
    return [
        dict(
            job=j["id"],
            date=j["created"],
            stage=j["stage"],
            results=service.trace(db, j["id"]),
        )
        for j in db.execute(
            """SELECT j.*,r.stage FROM research_jobs j JOIN discovery_runs r ON j.id=r.job
        WHERE site=? AND snapshot=? ORDER BY created DESC""",
            [sid, ws.sha],
        )
    ]


@router.post("/discovery/results/{rid}/{action}")
def disposition(db: DB, ws: WS, rid: str, action: Literal["REJECT", "FLAG"]) -> dict:
    r = db.execute(
        """SELECT r.id FROM discovery_results r JOIN discovery_queries q ON r.query_id=q.id
                   JOIN research_jobs j ON q.job=j.id WHERE r.id=? AND j.snapshot=?""",
        [rid, ws.sha],
    ).fetchone()
    check(r, "Unknown source")
    check(
        not db.execute(
            "SELECT 1 FROM discovery_reviews WHERE result=? AND decision='REJECT'",
            [rid],
        ).fetchone(),
        "Already rejected",
        409,
    )
    db.execute(
        "INSERT INTO discovery_reviews(result,decision,created) VALUES(?,?,?)",
        [rid, action, now()],
    )
    log(db, "source-review", rid, action)
    return dict(decision=action)
