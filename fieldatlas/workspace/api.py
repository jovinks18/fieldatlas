"""Loopback-only local workspace. All writes target SQLite."""
from contextlib import asynccontextmanager, closing
import csv
import io
import os
from pathlib import Path
import sqlite3
import threading
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Query, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..source import now
from .queries import AnyTarget, Filters, Page, Target, Site, query, rankings
from .state import Workspace, log
from ..markets.catalog import HOME
from .verification import Body, DB, WS, Review, change, check

router = APIRouter(prefix="/api/v1")
Params = Annotated[Filters, Query()]
Strategy = Literal["baseline", "fit", "focused", "expansion"]


class Name(Body):
    name: str = Field(min_length=1, max_length=80)


class Members(Body):
    ids: list[str] = Field(min_length=1, max_length=5000)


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


def sales_page(db, ws, filters, full=False):
    result = query(db, filters, full)
    if not filters.sales:
        return result
    from ..research.briefing import findings, options, sales_angle

    # Limit consolidation to researched branches in the returned slice. No
    # integration calls, credential checks or evidence writes on list reads.
    researched = {
        row[0] for row in db.execute(
            """SELECT DISTINCT j.site FROM research_jobs j
            JOIN discovery_runs d ON d.job=j.id WHERE j.snapshot=?""", [ws.sha]
        )
    }
    angles = {}
    for row in result["items"]:
        sid = row["id"]
        if sid in researched and row["readiness"] not in ("HOLD", "EXCLUDED"):
            groups = findings(ws, db, row["specialty"], sid)
            angle = sales_angle(options(groups["items"], groups["sources"]))
            if angle:
                angles[sid] = angle
    return result | dict(angles=angles)


@router.get("/accounts", response_model=Page)
@router.get("/verification", response_model=Page)
def accounts(db: DB, ws: WS, filters: Params):
    return sales_page(db, ws, filters)


@router.get("/verification/counts")
def counts(
    db: DB, specialty: Target | Literal["all"] = "orthopedic", market: str = HOME
):
    from collections import Counter

    return Counter(
        r["readiness"]
        for r in query(
            db, Filters(market=market, specialty=specialty, scope="all"), True
        )["items"]
    )


@router.get("/map", response_model=Page)
def map_sites(db: DB, ws: WS, filters: Params):
    return sales_page(db, ws, filters, True)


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
def detail(sid: str, db: DB, ws: WS, specialty: AnyTarget = "orthopedic"):
    check((specialty, sid) in ws.facts)
    return ws.detail(db, specialty, sid)


@router.get("/accounts/{sid}/brief")
def get_brief(sid: str, db: DB, ws: WS, specialty: AnyTarget = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)["brief"]
    check(result, "No eligible brief")
    return result


@router.get("/accounts/{sid}/scores")
def scores(sid: str, db: DB, ws: WS, specialty: AnyTarget = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)
    return {k: result[k] for k in ("run_id", "account", "components")}


@router.get("/accounts/{sid}/evidence")
def evidence(sid: str, db: DB, ws: WS, specialty: AnyTarget = "orthopedic") -> dict:
    result = detail(sid, db, ws, specialty)
    return {k: result[k] for k in ("evidence", "history")}


@router.get("/organizations/{org}", response_model=Page)
def organization(org: str, db: DB, specialty: AnyTarget = "orthopedic"):
    result = query(db, Filters(org=org, specialty=specialty, scope="all"), True)
    check(result["total"], "Unknown organization")
    return result


@router.post("/accounts/{sid}/evidence/preview")
def preview(
    sid: str, review: Review, db: DB, ws: WS, specialty: AnyTarget = "orthopedic"
) -> dict:
    return change(ws, db, sid, specialty, review, False)


@router.post("/accounts/{sid}/evidence")
def record(
    sid: str, review: Review, db: DB, ws: WS, specialty: AnyTarget = "orthopedic"
) -> dict:
    return change(ws, db, sid, specialty, review, True)


@router.get("/scenarios")
def scenarios(
    db: DB, specialty: Target = "orthopedic", market: str = HOME
) -> dict[str, list[Site]]:
    return rankings(db, specialty, market)


@router.get("/scenarios/compare")
def compare(
    db: DB,
    specialty: Target = "orthopedic",
    left: Strategy = "fit",
    right: Strategy = "baseline",
    market: str = HOME,
) -> dict:
    groups = rankings(db, specialty, market)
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
    from ..integrations.api import router as integrations
    from ..research.api import router as research
    from ..research.jobs import reset, worker
    from ..agent.api import router as agent
    from ..agent.runner import reset as reset_agent

    @asynccontextmanager
    async def lifespan(app):
        folder = Path(data or os.environ.get("FIELDATLAS_DATA", "data"))
        app.state.workspace = Workspace(
            folder,
            Path(path or os.getenv("FIELDATLAS_STATE", folder / "workspace.sqlite")),
        )
        ws = app.state.workspace
        with closing(ws.open()) as db:
            reset(db, ws.sha)
            reset_agent(db)
        stop = threading.Event()
        task = threading.Thread(target=worker, args=(ws, stop), daemon=True)
        task.start()
        try:
            yield
        finally:
            stop.set()
            task.join(timeout=2)
            if ws.catalog:
                ws.catalog.db.close()

    app = FastAPI(title="Fieldatlas", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def safe_validation(req, exc):
        if req.url.path.startswith(("/api/v1/integrations", "/api/v1/discovery")):
            return JSONResponse(
                {
                    "detail": "Invalid configuration or selection. Check field values and limits."
                },
                status_code=422,
            )
        return await request_validation_exception_handler(req, exc)

    @app.middleware("http")
    async def origin_guard(req, call_next):
        origin = req.headers.get("origin")
        if (
            req.method not in ("GET", "HEAD")
            and origin
            and origin
            not in {
                f"http://{host}:{port}"
                for host in ("127.0.0.1", "localhost")
                for port in (3000, 3011, 8000, 8011)
            }
        ):
            return Response(status_code=403)
        response = await call_next(req)
        if req.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    app.include_router(router)
    app.include_router(research)
    from ..markets.api import router as markets
    from ..planning.api import router as planning
    from ..performance.api import router as performance

    app.include_router(markets)
    app.include_router(planning)
    app.include_router(performance)
    app.include_router(integrations)
    app.include_router(agent)
    return app


app = create_app()
