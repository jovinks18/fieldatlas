"""Explicit one-account inference. Read paths use only local evidence and cached plans."""
from contextlib import closing
import json
import os
import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import StrictBool

from . import credentials, registry
from .openai import RATES
from .base import ProviderError
from ..research import briefing
from ..workspace.verification import Body, DB, WS, check

router = APIRouter()
NAME = "openai"


class Settings(Body):
    model: str


class Authorization(Settings):
    authorize: StrictBool
    digest: str


def enabled():
    return os.getenv("FIELDATLAS_ALLOW_PAID_OPENAI") == "1"


def selected(db):
    config = db.execute(
        "SELECT config FROM integration_settings WHERE provider=?", [NAME]
    ).fetchone()[0]
    return json.loads(config).get("model", next(iter(RATES)))


@router.get("/integrations/openai")
def status(db: DB) -> dict:
    key = credentials.read(NAME)
    usage = dict(
        db.execute(
            """SELECT count(*) attempts,coalesce(sum(inputs),0) inputs,coalesce(sum(cached),0) cached,
        coalesce(sum(outputs),0) outputs,coalesce(sum(usd),0) usd,count(*)-count(usd) unknown FROM brief_runs"""
        ).fetchone()
    )
    return dict(
        model=selected(db),
        rates=RATES,
        configured=bool(key.value),
        source=key.source,
        keychain=key.secure,
        allowed=enabled(),
        usage=usage,
    )


@router.put("/integrations/openai")
def configure(db: DB, config: Settings) -> dict:
    check(config.model in RATES, "Choose a supported model snapshot", 422)
    db.execute(
        "UPDATE integration_settings SET config=? WHERE provider=?",
        [config.model_dump_json(), NAME],
    )
    return status(db)


def load(ws, db, specialty, sid):
    check((specialty, sid) in ws.facts)
    data = briefing.prepare(ws, db, specialty, sid)
    model = selected(db)
    row = db.execute(
        """SELECT plan FROM brief_runs WHERE digest=? AND provider=? AND model=? AND status='COMPLETED'""",
        [data["digest"], NAME, model],
    ).fetchone()
    return data, model, briefing.validate_plan(data, row[0]) if row else None


@router.get("/accounts/{sid}/intelligence")
def get_brief(db: DB, ws: WS, sid: str, specialty: str) -> dict:
    data, model, plan = load(ws, db, specialty, sid)
    return briefing.render(data, plan) | dict(
        model=model,
        can_request=bool(
            enabled() and not plan and data["plays"] and credentials.read(NAME).value
        ),
    )


@router.post("/accounts/{sid}/intelligence")
def request_brief(ws: WS, sid: str, specialty: str, body: Authorization) -> dict:
    check(
        enabled() and body.authorize,
        "Paid inference requires explicit authorization",
        403,
    )
    key = credentials.read(NAME)
    check(key.value, "Configure OpenAI first", 409)
    run = uuid4().hex
    with closing(ws.open()) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            data, model, plan = load(ws, db, specialty, sid)
            check(
                body.model == model
                and model in RATES
                and body.digest == data["digest"],
                "Refresh the brief before authorizing",
                409,
            )
            check(data["plays"], "Insufficient eligible evidence", 409)
            if plan:
                return dict(cached=True)
            now = int(time.time())
            db.execute(
                "UPDATE brief_runs SET status='UNKNOWN' WHERE status='RUNNING' AND started<?",
                [now - 600],
            )
            inserted = db.execute(
                """INSERT OR IGNORE INTO brief_runs(id,digest,provider,model,started,status)
                VALUES(?,?,?,?,?,'RUNNING')""",
                [run, body.digest, NAME, model, now],
            )
            check(inserted.rowcount, "Reasoning already in progress", 409)
        # No SQLite write lock, retries or job queue during the paid operation.
        result = plan = None
        state = "PROVIDER_ERROR"
        try:
            result = registry.reasoner(NAME, key.value).reason(
                model,
                briefing.INSTRUCTIONS
                + " Available questions "
                + json.dumps(briefing.questions(data)),
                data["public"],
                briefing.schema(data),
            )
            plan = briefing.validate_plan(data, result.output)
            state = "COMPLETED"
        except ProviderError:
            pass
        except (ValueError, TypeError):
            state = "INVALID_OUTPUT"
        finally:
            totals = (
                [result.inputs, result.cached, result.outputs, result.usd]
                if result
                else [None] * 4
            )
            with db:
                db.execute(
                    """UPDATE brief_runs SET status=?,inputs=?,cached=?,outputs=?,usd=?,plan=?
                  WHERE id=? AND status='RUNNING'""",
                    [state, *totals, json.dumps(plan) if plan else None, run],
                )
        if not plan:
            raise HTTPException(
                502,
                "Reasoning failed. Local brief retained. Review usage before retrying.",
            )
        return dict(cached=False)
