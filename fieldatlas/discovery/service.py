from hashlib import sha256
import json
import sqlite3
from uuid import uuid4
from pydantic import Field, model_validator

from ..integrations import ledger
from ..integrations.base import ProviderError
from ..workspace.verification import Body
from ..workspace.queries import AnyTarget
from ..research import jobs
from ..source import now
from .classify import OBJECTIVES, directory, professional_listing


class Plan(Body):
    ids: list[str] = Field(min_length=1, max_length=150)
    specialty: AnyTarget | None = None
    mode: ledger.Mode = "STANDARD"
    objectives: list[str] = Field(
        default_factory=lambda: list(OBJECTIVES), min_length=1, max_length=6
    )
    credits: int = Field(default=4, ge=1, le=8)
    refresh: bool = False
    permitted: bool = False
    token: str = Field(
        default_factory=lambda: uuid4().hex, pattern="^[a-fA-F0-9-]{16,40}$"
    )

    @model_validator(mode="after")
    def check(self):
        if not set(self.objectives) <= set(OBJECTIVES):
            raise ValueError("Unknown objective")
        return self


def accounts(db, plan, targets=None):
    rows = []
    for site in dict.fromkeys(plan.ids):
        t = (targets or {}).get(site, plan.specialty)
        row = db.execute(
            """SELECT * FROM projection WHERE id=? AND (? IS NULL OR specialty=?)
              ORDER BY eligible DESC,fit DESC,specialty LIMIT 1""",
            [site, t, t],
        ).fetchone()
        if not row:
            raise ProviderError("UNKNOWN_ACCOUNT")
        rows.append(dict(row))
    return rows


def preview(db, plan, targets=None):
    sites = accounts(db, plan, targets)
    info = ledger.status(db)
    cfg = ledger.settings(db)
    n = len(sites)
    cap, pages = cfg.limits[plan.mode]
    credits = min(plan.credits, cap, cfg.per_account)
    total = n * credits
    reason = None
    if not info["ready"]:
        reason = "Enable and validate Tavily with available plan credits."
    elif total > info["available"]:
        reason = (
            "Maximum exceeds the available budget. Lower credits or select fewer sites."
        )
    elif any(
        db.execute(
            "SELECT 1 FROM research_jobs WHERE site=? AND status IN ('QUEUED','RUNNING')",
            [s["id"]],
        ).fetchone()
        for s in sites
    ):
        reason = "One or more locations already have active research."
    elif any(
        db.execute(
            """SELECT coalesce(sum(estimated),0) FROM provider_usage WHERE site=? AND date(requested)=date('now')""",
            [s["id"]],
        ).fetchone()[0]
        + credits
        > cfg.per_account
        for s in sites
    ):
        reason = "A location would exceed its daily credit cap."
    return dict(
        count=n,
        organizations=len({s["org"] for s in sites}),
        coverage=round(sum(s["coverage"] for s in sites) / n, 1),
        credits=total,
        pages=pages * n,
        available=info["available"],
        usd=round(total * ledger.PRICE, 4),
        reason=reason,
    )


def enqueue(db, ws, plan, targets=None, blind=False):
    fingerprint = sha256(plan.model_dump_json().encode()).hexdigest()
    prior = db.execute(
        "SELECT * FROM discovery_batches WHERE id=?", [plan.token]
    ).fetchone()
    if prior:
        if prior["fingerprint"] != fingerprint or prior["snapshot"] != ws.sha:
            raise ProviderError("IDEMPOTENCY_CONFLICT")
        return [
            r[0]
            for r in db.execute(
                "SELECT job FROM discovery_runs WHERE batch=?", [plan.token]
            )
        ]
    summary = preview(db, plan, targets)
    if not plan.permitted:
        raise ProviderError("TERMS_REQUIRED")
    if summary["reason"]:
        raise ProviderError(summary["reason"])
    if blind and (summary["organizations"] > 15 or summary["credits"] > 60):
        raise ProviderError("PILOT_LIMIT")
    db.execute(
        "INSERT INTO discovery_batches VALUES (?,?,?,?,?,?)",
        [plan.token, ws.sha, now(), summary["credits"], blind, fingerprint],
    )
    ids = []
    for site in accounts(db, plan, targets):
        opts = dict(
            provider="tavily",
            mode=plan.mode,
            objectives=plan.objectives,
            refresh=plan.refresh,
            blind=blind,
            credits=summary["credits"] // summary["count"],
            pages=summary["pages"] // summary["count"],
        )
        try:
            jid = jobs.enqueue(db, ws, site["id"], site["specialty"], opts)
        except sqlite3.IntegrityError:
            raise ProviderError("ALREADY_RUNNING")
        db.execute(
            "INSERT INTO discovery_runs VALUES(?,?,'QUEUED',?,NULL,?)",
            [jid, plan.token, json.dumps(plan.objectives), now()],
        )
        ids.append(jid)
    return ids


def trace(db, jid):
    rows = []
    for r in db.execute(
        """SELECT r.*,q.intent,q.query,q.created,q.status query_status,
            json_extract(s.metadata,'$.url') destination,json_extract(s.metadata,'$.retrieved') retrieved,s.error,
            (SELECT decision FROM discovery_reviews WHERE result=r.id ORDER BY seq DESC LIMIT 1) review
            FROM discovery_results r JOIN discovery_queries q ON r.query_id=q.id
            LEFT JOIN research_sources s ON s.id=r.source WHERE q.job=? ORDER BY q.rowid,r.provider_rank""",
        [jid],
    ):
        item = dict(r)
        item["assessment"] = json.loads(item["assessment"])
        if directory(r["domain"], r["title"] or "") and r["classification"] in (
            "HEALTH_SYSTEM",
            "UNKNOWN",
            "OFFICIAL_BRANCH",
            "OFFICIAL_ORGANIZATION",
        ):
            item["assessment"]["reasons"].append(
                "Reclassified as a directory during review. Context only."
            )
            professional = professional_listing(r["domain"] or "", r["title"] or "")
            item["classification"] = (
                "PROFESSIONAL_DIRECTORY" if professional else "THIRD_PARTY_DIRECTORY"
            )
            item["assessment"].update(
                kind=item["classification"], authority=40 if professional else 22
            )
            if item["assessment"]["outcome"] == "CONFIRMED_BRANCH":
                item["assessment"]["outcome"] = "PROBABLE_BRANCH"
        item["excerpts"] = (
            [
                dict(p)
                for p in db.execute(
                    """SELECT id,field,excerpt,conflict,
              coalesce((SELECT decision FROM research_reviews WHERE proposal=p.id ORDER BY seq DESC LIMIT 1),'PENDING') decision
              FROM proposals p WHERE source=? ORDER BY check_type IS NULL,conflict IS NULL,rowid""",
                    [r["source"]],
                )
            ]
            if r["source"]
            else []
        )
        rows.append(item)
    return rows


def queries_for(db, jid):
    return [
        dict(r)
        for r in db.execute(
            """SELECT q.*,count(u.id) FILTER(WHERE u.cached=0) attempts,sum(u.actual) reported,
        coalesce(sum(u.estimated),0) estimate FROM discovery_queries q LEFT JOIN discovery_attempts t ON t.query_id=q.id
        LEFT JOIN provider_usage u ON u.id=t.usage_id WHERE q.job=? GROUP BY q.id ORDER BY q.rowid""",
            [jid],
        )
    ]
