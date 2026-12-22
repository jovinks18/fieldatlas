"""Reserve estimated credits under BEGIN IMMEDIATE before each network attempt."""
import json
import time
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from pydantic import Field, model_validator

from ..workspace.verification import Body
from ..source import now
from . import credentials, registry
from .base import ProviderError

NAME = "tavily"
VERSION, PRICE = registry.PRICING[NAME]
Mode = Literal["QUICK", "STANDARD", "DEEP"]
CAPS = {"QUICK": (2, 3), "STANDARD": (4, 6), "DEEP": (8, 12)}


class Settings(Body):
    enabled: bool = True
    stop: bool = False
    default: Mode = "STANDARD"
    daily: int = Field(60, ge=0, le=5000)
    monthly: int = Field(150, ge=0, le=50000)
    per_account: int = Field(8, ge=1, le=60)
    per_batch: int = Field(60, ge=1, le=60)
    concurrency: int = Field(2, ge=1, le=2)
    duration: int = Field(120, ge=10, le=300)
    timeout: int = Field(12, ge=3, le=25)
    results: int = Field(5, ge=1, le=10)
    limits: dict[Mode, tuple[int, int]] = Field(default_factory=lambda: CAPS.copy())

    @model_validator(mode="after")
    def valid(self):
        if self.limits.keys() != CAPS.keys() or any(
            not 1 <= x <= y for k, l in self.limits.items() for x, y in zip(l, CAPS[k])
        ):
            raise ValueError("Mode limits exceed allowed maximum")
        return self


def settings(db):
    return Settings.model_validate_json(
        db.execute(
            "SELECT config FROM integration_settings WHERE provider=?", [NAME]
        ).fetchone()[0]
    )


def status(db, cred=None):
    cred = cred or credentials.read()
    r = dict(
        db.execute(
            "SELECT * FROM integration_settings WHERE provider=?", [NAME]
        ).fetchone()
    )
    s = settings(db)
    current = datetime.now(timezone.utc)
    day = current.replace(hour=0, minute=0, second=0, microsecond=0)
    totals = db.execute(
        """SELECT coalesce(sum(max(estimated,coalesce(actual,0))) FILTER(WHERE epoch>=?),0),
        coalesce(sum(max(estimated,coalesce(actual,0))),0),sum(actual),coalesce(sum(usd),0),count(*) filter(where cached)
        FROM provider_usage WHERE provider=? AND epoch>=? AND operation='search'""",
        [day.timestamp(), NAME, day.replace(day=1).timestamp()],
    ).fetchone()
    valid = bool(cred.value and cred.identity == r["credential_id"])
    state = r["status"] if valid else "CONFIGURED" if cred.value else "NOT_CONFIGURED"
    fresh = valid and time.time() - (r["balance_time"] or 0) < 86400
    balance = r["balance"] if fresh else None
    available = max(0, min(s.daily - totals[0], s.monthly - totals[1], s.per_batch))
    ready = (
        state == "CONNECTED"
        and s.enabled
        and not s.stop
        and balance is not None
        and balance > 0
    )
    return dict(
        name="Tavily",
        status=state,
        ready=ready,
        source=cred.source,
        keychain=cred.secure,
        config=s.model_dump(),
        last_validation=r["validated"] if valid else None,
        last_search=r["last_search"],
        error=r["error"] if valid else None,
        balance=balance,
        balance_time=r["balance_time"] if valid else None,
        available=min(available, balance or 0) if ready else 0,
        local_available=available,
        daily_used=totals[0],
        monthly_used=totals[1],
        reported=totals[2],
        usd=round(totals[3], 4),
        cached=totals[4],
        price=PRICE,
        pricing=VERSION,
    )


def reset(db):
    # Interrupted attempts remain counted at their full estimate.
    db.execute(
        "UPDATE provider_usage SET status='INTERRUPTED' WHERE status='RESERVED' AND epoch<?",
        [time.time() - 90],
    )


def agent_limit(db, run, info, s):
    """Credits the practice agent may still use, for this run and this practice today."""
    row = db.execute(
        "SELECT status,searches FROM agent_runs WHERE id=?", [run["id"]]
    ).fetchone()
    if not row or row["status"] != "RUNNING":
        raise ProviderError("CANCELLED")
    spent = db.execute(
        """SELECT coalesce(sum(u.estimated),0) FROM provider_usage u
        JOIN agent_searches a ON a.usage_id=u.id WHERE a.run=?""",
        [run["id"]],
    ).fetchone()[0]
    today = db.execute(
        """SELECT coalesce(sum(estimated),0) FROM provider_usage
        WHERE site=? AND operation='search' AND date(requested)=date('now')""",
        [run["site"]],
    ).fetchone()[0]
    return min(info["available"], row["searches"] - spent, s.per_account - today)


def reserve(
    db, cred, operation, job=None, estimate=0, retry=0, cached=False, run=None
):
    uid = uuid4().hex
    with db:
        db.execute("BEGIN IMMEDIATE")
        reset(db)
        s = settings(db)
        ts = time.time()
        if not cred.value:
            raise ProviderError("NOT_CONFIGURED")
        if s.stop or not s.enabled:
            raise ProviderError("DISABLED")
        if (
            job
            and db.execute(
                "SELECT status FROM research_jobs WHERE id=?", [job["id"]]
            ).fetchone()[0]
            != "RUNNING"
        ):
            raise ProviderError("CANCELLED")
        if not cached:
            busy = db.execute(
                "SELECT operation FROM provider_usage WHERE status='RESERVED' AND provider=?",
                [NAME],
            ).fetchall()
            if (
                len(busy) >= s.concurrency
                or busy
                and (operation == "usage" or any(b[0] == "usage" for b in busy))
            ):
                raise ProviderError("BUSY")
            limit, window = (10, 600) if operation == "usage" else (60, 60)
            recent = db.execute(
                "SELECT count(*) FROM provider_usage WHERE provider=? AND operation=? AND epoch>? AND cached=0",
                [NAME, operation, ts - window],
            ).fetchone()[0]
            if recent >= limit:
                raise ProviderError("RATE_LIMITED")
            row = db.execute(
                "SELECT retry_after FROM integration_settings WHERE provider=?", [NAME]
            ).fetchone()
            if (row[0] or 0) > ts:
                raise ProviderError("RATE_LIMITED")
        if operation == "search":
            info = status(db, cred)
            if not info["ready"]:
                raise ProviderError(
                    info["status"]
                    if info["status"] != "CONNECTED"
                    else "REVALIDATE_BALANCE"
                )
            if run and estimate > agent_limit(db, run, info, s):
                raise ProviderError("BUDGET_EXHAUSTED")
        if operation == "search" and not run:
            b = db.execute(
                """SELECT b.id,b.ceiling FROM discovery_runs r JOIN discovery_batches b ON b.id=r.batch WHERE r.job=?""",
                [job["id"]],
            ).fetchone()
            if not b:
                raise ProviderError("UNKNOWN_JOB")
            day = (
                datetime.now(timezone.utc)
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .timestamp()
            )
            batch, site, spent = db.execute(
                """SELECT coalesce(sum(u.estimated) FILTER(WHERE r.batch=?),0),
               coalesce(sum(u.estimated) FILTER(WHERE u.site=? and u.epoch>=?),0),
               coalesce(sum(u.estimated) FILTER(WHERE u.job=?),0)
               FROM provider_usage u JOIN discovery_runs r ON r.job=u.job""",
                [b[0], job["site"], day, job["id"]],
            ).fetchone()
            opts = json.loads(job["options"])
            if estimate > min(
                info["available"],
                b[1] - batch,
                s.per_batch - batch,
                s.per_account - site,
                opts["credits"] - spent,
                s.limits[opts["mode"]][0] - spent,
            ):
                raise ProviderError("BUDGET_EXHAUSTED")
        if operation == "search":
            db.execute(
                "UPDATE integration_settings SET balance=balance-? WHERE provider=?",
                [estimate, NAME],
            )
        db.execute(
            "INSERT INTO provider_usage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                uid,
                NAME,
                operation,
                job and job["id"],
                (job or run) and (job or run)["site"].split("-")[0],
                (job or run) and (job or run)["site"],
                now(),
                ts,
                "CACHE_HIT" if cached else "RESERVED",
                0 if cached else None,
                estimate,
                None,
                estimate * PRICE,
                VERSION,
                cached,
                retry,
                None,
                None,
            ],
        )
        if run:
            db.execute("INSERT INTO agent_searches VALUES(?,?)", [uid, run["id"]])
        if job:
            db.execute(
                "INSERT INTO discovery_attempts SELECT ?,id FROM discovery_queries WHERE job=? AND status='SEARCHING'",
                [uid, job["id"]],
            )
    return uid


def request(db, cred, spec=None, job=None, retry=0, run=None):
    api = registry.provider(NAME, cred.value, settings(db).timeout)
    operation = "usage" if spec is None else "search"
    estimate = api.estimate_usage(spec) if spec else 0
    uid = reserve(db, cred, operation, job, estimate, retry, run=run)
    start = time.monotonic()
    failure = response = None
    try:
        response = api.search(spec) if spec else api.validate_connection()
    except ProviderError as e:
        failure = e
    except Exception:
        failure = ProviderError("PROVIDER_UNAVAILABLE")
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """UPDATE provider_usage SET status=?,latency_ms=?,actual=?,external_id=?,http_code=? WHERE id=?""",
            [
                failure.status if failure else "OK",
                round((time.monotonic() - start) * 1000),
                response and response.credits,
                response and response.request_id,
                failure.code if failure else 200,
                uid,
            ],
        )
        if failure and (
            not spec
            or failure.status
            not in (
                "TIMEOUT",
                "PROVIDER_UNAVAILABLE",
                "INVALID_REQUEST",
                "INVALID_RESPONSE",
                "BUSY",
            )
        ):
            state = (
                failure.status
                if failure.status
                in ("INVALID_CREDENTIALS", "RATE_LIMITED", "QUOTA_EXHAUSTED")
                else "PROVIDER_UNAVAILABLE"
            )
            db.execute(
                """UPDATE integration_settings SET credential_id=?,status=?,error=?,retry_after=?,balance=NULL WHERE provider=?""",
                [
                    cred.identity,
                    state,
                    failure.status,
                    time.time() + failure.delay,
                    NAME,
                ],
            )
        elif failure:
            db.execute(
                "UPDATE integration_settings SET error=? WHERE provider=?",
                [failure.status, NAME],
            )
        elif not spec:
            # A usage snapshot may lag per-request credit receipts. Apply the
            # stricter bound without subtracting overlapping usage twice.
            remaining = response.remaining
            if remaining is not None and response.allowance is not None:
                local = status(db, cred)["monthly_used"]
                remaining = min(remaining, max(0, response.allowance - local))
            db.execute(
                """UPDATE integration_settings SET credential_id=?,status=?,validated=?,balance=?,balance_time=?,error=NULL,retry_after=NULL WHERE provider=?""",
                [
                    cred.identity,
                    "QUOTA_EXHAUSTED" if remaining == 0 else "CONNECTED",
                    now(),
                    remaining,
                    time.time(),
                    NAME,
                ],
            )
        else:
            db.execute(
                """UPDATE integration_settings SET last_search=?,error=NULL,balance=max(0,balance-?),status=CASE WHEN balance<=? THEN 'QUOTA_EXHAUSTED' ELSE status END WHERE provider=?""",
                [
                    now(),
                    max(0, (response.credits or 0) - estimate),
                    max(0, (response.credits or 0) - estimate),
                    NAME,
                ],
            )
    if failure:
        raise failure
    return response, uid


def validate(db):
    cred = credentials.read()
    try:
        request(db, cred)
    except ProviderError as ex:
        result = status(db, cred)
        result["error"] = ex.status
        return result
    return status(db, cred)
