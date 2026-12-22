"""Start, watch, stop and approve practice agent runs. Secrets never leave the server."""
import json
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import Field

from ..integrations import credentials, ledger
from ..source import now
from ..workspace.queries import Site
from ..workspace.state import log
from ..workspace.verification import DB, WS, Body, check
from . import gemini, runner, settings

router = APIRouter(prefix="/api/v1/agent")


class Ask(Body):
    market: str = Field(max_length=160)
    request: str = Field(min_length=4, max_length=300)


class Approval(Body):
    ids: list[str] = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=80)


def blocker(ws, db):
    """The one thing to fix before a run can start, or None."""
    if not ws.catalog:
        return "Run make markets first."
    if not gemini.supported(settings.model()):
        return "This model is not supported. Check FIELDATLAS_AGENT_MODEL in .env."
    if not settings.value("GEMINI_API_KEY"):
        return "Add GEMINI_API_KEY to the .env file in the project folder."
    cfg = ledger.settings(db)
    if not credentials.read().value or not cfg.enabled or cfg.stop:
        return "Connect Tavily in Settings to search the web."
    if ledger.status(db)["local_available"] < 1:
        return "Today’s search budget is used up. Change it in Settings."
    return None


def limit(db):
    return min(settings.config()["searches"], ledger.status(db)["local_available"])


def sites(db, entries):
    """Current rows for the list and map, in the order given."""
    result = []
    for e in entries:
        row = db.execute(
            "SELECT * FROM projection JOIN locality USING(id) WHERE id=? AND specialty=?",
            [e["id"], e["specialty"]],
        ).fetchone()
        if row:
            result.append(e | dict(site=Site.model_validate(dict(row)).model_dump()))
    return result


def show(db, run):
    r = dict(run)
    found = json.loads(r.pop("result") or "null")
    if found:
        found["picks"] = sites(db, found["picks"])
    used = db.execute(
        "SELECT count(*) FROM agent_searches WHERE run=?", [r["id"]]
    ).fetchone()[0]
    steps = db.execute(
        "SELECT seq,kind,text FROM agent_steps WHERE run=? ORDER BY seq", [r["id"]]
    )
    return r | dict(result=found, used=used, steps=[dict(s) for s in steps])


def find(db, ws, rid):
    row = db.execute(
        "SELECT * FROM agent_runs WHERE id=? AND snapshot=?", [rid, ws.sha]
    ).fetchone()
    check(row, "Unknown run")
    return row


@router.get("")
def status(db: DB, ws: WS, market: str) -> dict:
    """What the panel needs to open, including the last run in this market."""
    last = db.execute(
        """SELECT * FROM agent_runs WHERE market=? AND snapshot=?
        ORDER BY created DESC LIMIT 1""",
        [market, ws.sha],
    ).fetchone()
    place = ws.catalog and ws.catalog.query(
        "SELECT label FROM markets WHERE key=?", [market]
    )
    return dict(
        blocker=blocker(ws, db),
        place=place[0]["label"] if place else "this market",
        model=settings.model(),
        searches=limit(db),
        last=show(db, last) if last else None,
    )


@router.post("/runs", status_code=201)
def ask(body: Ask, ws: WS) -> dict:
    # Commit before the thread starts, so it can read its own row.
    db = ws.open()
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            reason = blocker(ws, db)
            check(not reason, reason, 409)
            check(
                ws.catalog.query("SELECT 1 FROM markets WHERE key=?", [body.market]),
                "Unknown market",
            )
            rid = uuid4().hex
            try:
                db.execute(
                    """INSERT INTO agent_runs(id,snapshot,market,request,model,searches,status,created)
                    VALUES(?,?,?,?,?,?,'RUNNING',?)""",
                    [rid, ws.sha, body.market, body.request, settings.model(), limit(db), now()],
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, "The agent is already working. Stop it first.")
            log(db, "agent-start", rid, dict(market=body.market))
        runner.start(
            ws, rid, gemini.connect(
                settings.model(),
                settings.value("GEMINI_API_KEY"),
                settings.config()["fallbacks"],
            )
        )
        return show(db, find(db, ws, rid))
    finally:
        db.close()


@router.get("/runs/{rid}")
def watch(rid: str, db: DB, ws: WS) -> dict:
    return show(db, find(db, ws, rid))


@router.post("/runs/{rid}/cancel")
def cancel(rid: str, db: DB, ws: WS) -> dict:
    find(db, ws, rid)
    db.execute(
        "UPDATE agent_runs SET status='CANCELLED',finished=?,error='Stopped.' WHERE id=? AND status='RUNNING'",
        [now(), rid],
    )
    return show(db, find(db, ws, rid))


def save(db, name, ids):
    lid = uuid4().hex
    try:
        db.execute("INSERT INTO lists VALUES(?,?,?)", (lid, name, now()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "List name in use")
    db.executemany("INSERT INTO members VALUES(?,?)", [(lid, i) for i in ids])
    return lid


@router.post("/runs/{rid}/approve")
def approve(rid: str, body: Approval, db: DB, ws: WS) -> dict:
    """Only the rep turns picks into a list. Readiness and evidence stay as they were."""
    run = find(db, ws, rid)
    check(run["status"] == "READY", "These picks were already saved", 409)
    ids = list(dict.fromkeys(body.ids))
    offered = {p["id"] for p in json.loads(run["result"])["picks"]}
    check(set(ids) <= offered, "Choose from the agent’s picks", 422)
    lid = save(db, body.name, ids)
    db.execute(
        "UPDATE agent_runs SET status='APPROVED',list_id=? WHERE id=?", [lid, rid]
    )
    log(db, "agent-approve", rid, dict(list=lid, ids=ids))
    return dict(id=lid, name=body.name, size=len(ids))


@router.post("/runs/{rid}/large")
def founder_list(rid: str, body: Approval, db: DB, ws: WS) -> dict:
    """Keep the large groups on a list of their own."""
    run = find(db, ws, rid)
    ids = list(dict.fromkeys(body.ids))
    offered = {x["id"] for x in (json.loads(run["result"] or "{}")).get("large", [])}
    check(set(ids) <= offered, "Choose from this run’s large groups", 422)
    lid = save(db, body.name, ids)
    log(db, "agent-large", rid, dict(list=lid, ids=ids))
    return dict(id=lid, name=body.name, size=len(ids))
