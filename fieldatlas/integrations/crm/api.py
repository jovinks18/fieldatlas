"""Manual operations only. CRM credentials never enter the JSON settings model."""
from contextlib import contextmanager, closing
from hashlib import sha256
import json
import re
from threading import Lock
from fastapi import APIRouter, HTTPException, Request, Response

from ...workspace.verification import DB, WS, check
from ...source import now
from .. import credentials
from .client import Reader, inspect, records
from .contract import Config, FIELDS, REQUIRED, METRICS, Problem, STAGES, KINDS
from .store import sync

router = APIRouter(prefix="/integrations/crm")
SERVICE = "com.fieldatlas.crm"
lock = Lock()


@contextmanager
def operation():
    check(lock.acquire(blocking=False), "Another CRM operation is running.", 409)
    try:
        yield
    finally:
        lock.release()


def state(db):
    return db.execute(
        "SELECT * FROM integration_settings WHERE provider='crm'"
    ).fetchone()


def configuration(entry):
    check(
        entry["config"] != "{}",
        "Save a trusted HTTPS origin and a resource first.",
        409,
    )
    return Config.model_validate_json(entry["config"])


def binding(cfg):
    return sha256(
        json.dumps([cfg.base_url, cfg.auth, cfg.header.lower()]).encode()
    ).hexdigest()


def keychain():
    try:
        return credentials.backend()
    except Exception:
        return None


def key(entry, cfg):
    if entry["credential_id"] != binding(cfg):
        return None
    try:
        return keychain().get_password(SERVICE, binding(cfg))
    except Exception:
        return None


def metrics(db, cfg, last):
    mapped = (
        {name + "." + k for name, r in cfg.resources.items() for k in r.fields}
        if cfg
        else set()
    )
    result, availability = {}, {}
    for metric, fields in METRICS.items():
        missing = [k for k in fields if k not in mapped]
        providers = {k.split(".")[0] for k in fields}
        for resource in sorted(providers):
            if cfg and resource in cfg.resources:
                missing.extend(
                    resource + "." + k
                    for k in cfg.missing(resource)
                    if resource + "." + k not in missing
                )
        if "opportunities.stage" in fields and (not cfg or not cfg.stages):
            missing.append("stage definitions")
        result[metric] = missing
        if missing:
            continue
        availability[metric] = "Mapped · awaiting sync"
        if not last:
            continue
        availability[metric] = "Mapped · data present"
        for resource in providers:
            # SQL identifiers originate exclusively from the fixed METRICS registry.
            columns = [k.split(".")[1] for k in fields if k.startswith(resource + ".")]
            if "stage" in columns and resource == "opportunities":
                columns.append("stage_class")
            required = " AND ".join(k + " IS NOT NULL" for k in columns)
            if not db.execute(
                f"SELECT 1 FROM crm_{resource} WHERE source=? AND archived=0 AND {required} LIMIT 1",
                [cfg.base_url],
            ).fetchone():
                availability[metric] = "Mapped · missing values"
                break
    return result, availability


@router.get("")
def settings(db: DB, ws: WS):
    entry = state(db)
    cfg = configuration(entry) if entry["config"] != "{}" else None
    source = cfg.base_url if cfg else ""
    configured = bool(cfg and key(entry, cfg))
    runs = [
        dict(row)
        for row in db.execute(
            """SELECT started,finished,status,requests,imported,unchanged,archived,error
        FROM crm_runs WHERE source=? ORDER BY id DESC LIMIT 20""",
            [source],
        )
    ]
    last = db.execute(
        "SELECT max(finished) FROM crm_runs WHERE source=? AND status='completed'",
        [source],
    ).fetchone()[0]
    matches = dict(
        db.execute(
            """SELECT status,count(*) FROM crm_matches WHERE source=? AND snapshot=? GROUP BY status""",
            [source, ws.sha],
        )
    )
    unknown = db.execute(
        "SELECT count(*) FROM crm_opportunities WHERE source=? AND archived=0 AND stage_class IS NULL",
        [source],
    ).fetchone()[0]
    gaps, availability = metrics(db, cfg, last)
    return dict(
        config=cfg,
        fields=FIELDS,
        required=REQUIRED,
        stage_options=STAGES,
        activity_options=KINDS,
        missing={n: cfg.missing(n) for n in cfg.resources} if cfg else {},
        metrics=gaps,
        availability=availability,
        keychain=keychain() is not None,
        configured=configured,
        bound=bool(entry["credential_id"]),
        health=(entry["status"] or "Not tested") if configured else "Disconnected",
        validated=entry["validated"],
        error=entry["error"],
        last_sync=last,
        runs=runs,
        matches=matches,
        unclassified=unknown,
    )


@router.get("/review")
def review(db: DB, ws: WS, offset: int = 0):
    cfg = configuration(state(db))
    rows = db.execute(
        """SELECT resource,external_id,reason,candidates FROM crm_matches
        WHERE source=? AND snapshot=? AND status='review' ORDER BY resource,external_id LIMIT 25 OFFSET ?""",
        [cfg.base_url, ws.sha, max(0, offset)],
    )
    return [dict(r) | dict(candidates=json.loads(r["candidates"])) for r in rows]


@router.put("")
def configure(ws: WS, cfg: Config):
    with operation(), closing(ws.open()) as db, db:
        entry = state(db)
        check(
            not entry["credential_id"] or entry["credential_id"] == binding(cfg),
            "Disconnect before changing the base URL, authentication or header.",
            409,
        )
        secret = key(entry, cfg)
        check(
            not entry["credential_id"] or secret,
            "Unlock Keychain or disconnect first.",
            409,
        )
        check(
            not secret or secret not in cfg.model_dump_json(),
            "Keep credentials out of settings.",
            422,
        )
        if entry["config"] != cfg.model_dump_json():
            db.execute("DELETE FROM crm_watermarks WHERE source=?", [cfg.base_url])
            db.execute(
                """UPDATE integration_settings SET config=?,validated=NULL,
                       status=NULL,error=NULL WHERE provider='crm'""",
                [cfg.model_dump_json()],
            )
    return {"saved": True}


@router.api_route("/credential", methods=["PUT", "DELETE"], include_in_schema=False)
async def credential(req: Request, ws: WS):
    check(
        req.headers.get("x-fieldatlas") == "local"
        and req.headers.get("content-type") == "application/octet-stream",
        "Local credential request required.",
        403,
    )
    raw = await req.body()
    save = req.method == "PUT"
    check(
        not save or re.fullmatch(rb"[!-~]{8,4096}", raw),
        "Expected a single token without spaces.",
        422,
    )
    with operation(), closing(ws.open()) as db, db:
        entry = state(db)
        cfg = configuration(entry)
        account = binding(cfg)
        store = keychain()
        check(store is not None, "macOS Keychain unavailable.", 409)
        if save:
            check(
                raw.decode() not in entry["config"],
                "Keep credentials out of settings.",
                422,
            )
        try:
            if save:
                store.set_password(SERVICE, account, raw.decode())
            elif store.get_password(SERVICE, account):
                store.delete_password(SERVICE, account)
        except Exception:
            raise HTTPException(
                409, "Keychain operation failed. Check local access."
            ) from None
        db.execute(
            """UPDATE integration_settings SET credential_id=?,validated=NULL,status=NULL,error=NULL
            WHERE provider='crm'""",
            [account if save else None],
        )
    return Response(status_code=204)


@router.post("/{action}")
def execute(action: str, ws: WS, resource: str = ""):
    check(action in ("preview", "sync", "test"), "Unknown command.")
    with operation(), closing(ws.open()) as db:
        entry = state(db)
        cfg = configuration(entry)
        name = resource or next(iter(cfg.resources))
        check(name in cfg.resources, "Select a configured resource.", 422)
        secret = key(entry, cfg)
        check(secret, "Store a credential in macOS Keychain first.", 409)
        if action == "sync":
            check(entry["validated"], "Test the saved configuration first.", 409)
            check(
                not any(cfg.missing(k) for k in cfg.resources),
                "Complete required mappings first.",
                422,
            )
        reader = Reader(cfg, secret)
        try:
            if action == "sync":
                result = sync(ws, db, cfg, reader)
            else:
                r = cfg.resources[name]
                params = {}
                if r.pagination in ("page", "offset"):
                    params[r.parameter] = r.start
                if r.size_parameter:
                    params[r.size_parameter] = r.size
                response = reader.fetch(r, params)
                if action == "preview":
                    result = inspect(response, r, secret)
                else:
                    records(response, r)
                    result = {}
        except Exception as exc:
            message = (
                str(exc)
                if isinstance(exc, Problem)
                else "CRM request failed. Check the saved configuration."
            )
            with db:
                db.execute(
                    """UPDATE integration_settings SET status='Check connection',error=?,
                    validated=CASE WHEN ?='test' THEN NULL ELSE validated END WHERE provider='crm'""",
                    [message, action],
                )
            raise HTTPException(422, message) from None
        with db:
            if action == "test":
                db.execute(
                    "UPDATE integration_settings SET status='Test passed',validated=?,error=NULL WHERE provider='crm'",
                    [now()],
                )
            elif action == "sync":
                db.execute(
                    "UPDATE integration_settings SET status='Sync successful',error=NULL WHERE provider='crm'"
                )
        return result | dict(requests=reader.used)
