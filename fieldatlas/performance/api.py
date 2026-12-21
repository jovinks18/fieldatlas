"""Read-only commercial reporting over synced CRM rows. The only write is local settings."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..integrations.crm.api import configuration, state
from ..integrations.crm.contract import FIELDS, timestamp
from ..source import now
from ..workspace.verification import DB, WS, check
from . import metrics as m
from .facts import Facts
from .pipeline import RULES, review
from .settings import Settings, load, save

router = APIRouter(prefix="/api/v1/performance")
REGISTRY = m.METRICS | RULES
RESOURCES = {
    "representatives": "Representatives",
    "organizations": "Organizations",
    "locations": "Practice locations",
    "contacts": "Contacts",
    "opportunities": "Opportunities",
    "stage_history": "Stage history",
    "ownership_history": "Ownership history",
    "activities": "Calls, visits, meetings and demos",
    "tasks": "Follow-up tasks",
    "partners": "Channel partners",
    "introductions": "Introductions",
}


def clock():
    return now()


class Session:
    """One request's view of the saved connection, its synced rows and review settings."""

    def __init__(
        self,
        db: DB,
        ws: WS,
        rep: Annotated[str, Query(max_length=130)] = "",
        territory: Annotated[str, Query(max_length=130)] = "",
        channel: Annotated[str, Query(max_length=130)] = "",
        start: date | None = None,
        end: date | None = None,
    ):
        self.db, self.ws = db, ws
        self.entry = state(db)
        self.cfg = configuration(self.entry) if self.entry["config"] != "{}" else None
        self.source = self.cfg.base_url if self.cfg else ""
        self.settings = load(db, self.source)
        self.last = db.execute(
            "SELECT max(finished) FROM crm_runs WHERE source=? AND status='completed'",
            [self.source],
        ).fetchone()[0]
        self.state = (
            "disconnected" if not self.cfg else "ready" if self.last else "not_synced"
        )
        self.filters = dict(rep=rep, territory=territory, channel=channel)
        self.populated = {
            k
            for k in FIELDS
            if db.execute(
                f"SELECT 1 FROM crm_{k} WHERE source=? AND archived=0 LIMIT 1",
                [self.source],
            ).fetchone()
        }
        self.facts = Facts(ws, db, self.source, self.settings, timestamp(clock()))
        today = self.facts.today
        end = min(end or today, today)
        start = start or date(end.year, 3 * ((end.month - 1) // 3) + 1, 1)
        check(start <= end, "Choose a start date on or before the end date.", 422)
        self.window = m.Window(start, end)
        self.calc = m.Calculator(self.facts, self.window, self.filters)

    def blocked(self, key):
        return m.blocked(self.cfg, self.settings, REGISTRY[key])

    def unsynced(self, key):
        """Mapped resources with no rows cannot prove a zero."""
        empty = []
        for item in REGISTRY[key].needs:
            names = {
                k.split(".")[0] for k in (item if isinstance(item, tuple) else [item])
            }
            if not names & self.populated:
                empty += [
                    RESOURCES[n] for n in sorted(names) if n in self.cfg.resources
                ]
        return list(dict.fromkeys(empty))

    def availability(self, key):
        missing = self.blocked(key)
        if missing:
            return dict(
                value=None,
                status="unavailable",
                message="Needs CRM setup",
                missing_fields=missing,
            )
        if self.state != "ready":
            return dict(
                value=None, status="empty", message="Waiting for the first sync"
            )
        empty = self.unsynced(key)
        if empty:
            return dict(
                value=None,
                status="empty",
                message="No records synced for " + ", ".join(empty),
            )
        return None

    def result(self, key, rows=None):
        blocked = self.availability(key)
        if blocked:
            return blocked
        return self.calc.summarize(key, self.calc.rows(key) if rows is None else rows)

    def describe(self, key):
        d, w = REGISTRY[key], self.window
        span = {
            "period": (w.start, w.end),
            "started": (w.start, w.end),
            "quarter": (w.first, w.last),
            "cohort": (None, w.end),
            "now": (None, self.facts.today),
        }[d.window]
        return dict(
            key=key,
            label=d.label,
            view=d.view,
            unit=d.unit,
            window=dict(kind=d.window, start=span[0], end=span[1]),
            definition=d.definition,
            denominator=d.denominator,
            ignored=[k for k, v in self.filters.items() if v and k not in d.dims],
        )

    def metric(self, key):
        return self.describe(key) | self.result(key)

    def base(self):
        f = self.facts
        opps = f.opportunities.values()
        reps = {o.owner_id for o in opps} | {a.representative_id for a in f.activities}
        reps |= {o.signer for o in f.first.values()} | set(f.reps)

        def options(*groups):
            return sorted({v for g in groups for v in g if v})

        failed = self.db.execute(
            "SELECT status FROM crm_runs WHERE source=? ORDER BY id DESC LIMIT 1",
            [self.source],
        ).fetchone()
        return dict(
            state=self.state,
            connected=bool(self.entry["credential_id"]),
            last_sync=self.last,
            last_failed=bool(failed and failed[0] in ("failed", "interrupted")),
            timezone=self.settings.timezone,
            today=f.today,
            start=self.window.start,
            end=self.window.end,
            options=dict(
                rep=sorted(
                    [dict(id=r, name=f.rep_name(r)) for r in reps if r],
                    key=lambda r: (r["name"].lower(), r["id"]),
                ),
                territory=options(
                    (o.territory for o in opps), (a.territory for a in f.activities)
                ),
                channel=options(
                    (o.channel for o in opps), (a.channel for a in f.activities)
                ),
            ),
            setup=self.setup(),
        )

    def setup(self):
        """Which mapped resources and fields unlock each metric."""
        items = []
        for key, d in REGISTRY.items():
            missing = self.blocked(key)
            items.append(
                dict(
                    key=key,
                    label=d.label,
                    view=d.view,
                    ready=not missing,
                    missing=missing,
                    resources=list(
                        dict.fromkeys(
                            (k[0] if isinstance(k, tuple) else k).split(".")[0]
                            for k in d.needs
                        )
                    ),
                )
            )
        return dict(
            metrics=items,
            resources=[
                dict(
                    key=k,
                    label=label,
                    configured=bool(self.cfg and k in self.cfg.resources),
                    populated=k in self.populated,
                )
                for k, label in RESOURCES.items()
            ],
            unclassified=sum(
                not o.stage_class for o in self.facts.opportunities.values()
            ),
        )


S = Annotated[Session, Depends()]


def compare(s, dim, names, columns):
    """Group the filtered records. Cells equal their drill-down by construction."""
    groups = {}
    usable = [k for k in columns if not s.availability(k)]
    for key in usable:
        for row in s.calc.rows(key):
            groups.setdefault(row[dim], {}).setdefault(key, []).append(row)
    for name in names:
        groups.setdefault(name, {})
    result = []
    for value, rows in groups.items():
        cells = {}
        for key in columns:
            if key not in usable:
                cells[key] = s.availability(key)
            elif key == "decision_maker":
                part = s.calc.narrowed(**{dim: value if value is not None else m.NONE})
                cells[key] = part.summarize(key, part.rows(key))
            else:
                cells[key] = s.calc.summarize(key, rows.get(key, []))
        # Leave out groups that hold nothing in this period.
        if value in names or any(
            c.get("counted") or c.get("over") for k, c in cells.items() if k != "ramp"
        ):
            result.append(
                dict(
                    id=value,
                    name=s.facts.rep_name(value) if dim == "rep" else value,
                    cells=cells,
                )
            )
    return sorted(
        result,
        key=lambda r: (
            r["id"] is None,
            -(r["cells"]["signed"].get("counted") or 0),
            (r["name"] or "").lower(),
        ),
    )


@router.get("")
def performance(s: S):
    f = s.facts
    columns = ["signed", *m.FUNNEL]
    roster = [
        r.id
        for r in f.reps.values()
        if not r.archived
        and s.filters["rep"] in ("", r.id)
        and not s.filters["territory"]
    ]
    return s.base() | dict(
        kpis=[s.metric(k) for k in m.KPIS],
        funnel=[s.metric(k) for k in m.FUNNEL],
        period=[s.metric(k) for k in m.PERIOD],
        columns=[s.describe(k) for k in columns],
        reps=compare(s, "rep", roster, [*columns, "ramp"])
        if s.state == "ready"
        else [],
        territories=compare(s, "territory", [], columns) if s.state == "ready" else [],
    )


@router.get("/pipeline")
def pipeline(s: S):
    states = {k: s.availability(k) for k in RULES}
    ready = {k for k, v in states.items() if not v}
    items, counts, unknown = [], {}, {}
    if s.state == "ready" and not m.gaps(s.cfg, ["opportunities.stage"]):
        items, counts, unknown = review(
            s.facts, lambda row: s.calc.matches(row, row), ready
        )
    return s.base() | dict(
        rules=[
            s.describe(k)
            | (states[k] or dict(value=counts[k], status="ok", message=""))
            | dict(unknown=unknown[k] if unknown else 0)
            for k in RULES
        ],
        items=items,
        thresholds=s.settings,
    )


@router.get("/partners")
def partners(s: S):
    f = s.facts
    cells = {}
    for key in (*m.PARTNER, "active_partners"):
        if not s.availability(key):
            for row in s.calc.rows(key):
                cells.setdefault(row["partner"], {}).setdefault(key, []).append(row)
    # Status ignores filters. Narrowing a report must not make a partner look inactive.
    everyone = m.Calculator(f, s.window, {})
    known = not s.availability("active_partners")
    rows = everyone.rows("active_partners") if known else []
    active = {r["partner"] for r in rows if r["role"] == "counted"}
    unsure = {r["partner"] for r in rows if r["role"] == "missing"} - active
    latest = {}
    for i in f.introductions:
        if i.occurred_at and i.occurred_at <= f.now:
            latest[i.partner_id] = max(latest.get(i.partner_id, ""), i.occurred_at)
    listed = {k for k, p in f.partners.items() if not p.archived}
    listed |= {i.partner_id for i in f.introductions}
    items = []
    for partner in sorted(listed, key=lambda p: (f.partner_name(p).lower(), p)):
        items.append(
            dict(
                id=partner,
                name=f.partner_name(partner),
                status="unknown"
                if not known or partner in unsure
                else "active"
                if partner in active
                else "inactive",
                last_introduction=f.day(latest[partner]) if partner in latest else None,
                link=s.settings.link("partners", partner),
                cells={
                    k: s.result(k, cells.get(partner, {}).get(k, [])) for k in m.PARTNER
                },
            )
        )
    if s.state != "ready":
        items = []
    items.sort(key=lambda r: -(r["cells"]["partner_signed"].get("counted") or 0))
    return s.base() | dict(
        totals=[s.metric(k) for k in ("active_partners", *m.PARTNER)],
        columns=[s.describe(k) for k in m.PARTNER],
        items=items,
    )


@router.get("/records")
def records(
    s: S,
    metric: Annotated[str, Query(max_length=40)],
    partner: Annotated[str, Query(max_length=130)] = "",
):
    """Every record behind a number, including what was left out and why."""
    check(metric in m.METRICS, "Unknown metric.")
    if s.availability(metric):
        return s.describe(metric) | s.result(metric) | dict(items=[])
    rows = s.calc.rows(metric)
    if partner:
        rows = [r for r in rows if r["partner"] == partner]
    order = ("counted", "base", "ramping", "missing", "context")
    items = [
        r | dict(partner=s.facts.partner_name(r["partner"]))
        for r in sorted(
            rows,
            key=lambda r: (order.index(r["role"]), (r["name"] or "").lower(), r["id"]),
        )
    ]
    return s.describe(metric) | s.result(metric, rows) | dict(items=items)


@router.get("/settings")
def settings(db: DB):
    entry = state(db)
    cfg = configuration(entry) if entry["config"] != "{}" else None
    source = cfg.base_url if cfg else ""
    stages = {
        r[0]: r[1]
        for r in db.execute(
            """SELECT stage,max(stage_class) FROM (
            SELECT stage,stage_class FROM crm_opportunities WHERE source=?1 AND archived=0
            UNION ALL SELECT stage,stage_class FROM crm_stage_history WHERE source=?1 AND archived=0)
            WHERE stage IS NOT NULL GROUP BY stage ORDER BY stage""",
            [source],
        )
    }
    return dict(
        settings=load(db, source),
        stages=stages | (cfg.stages if cfg else {}),
        editable=bool(cfg),
    )


@router.put("/settings")
def configure(db: DB, body: Settings):
    save(db, configuration(state(db)).base_url, body)
    return {"saved": True}
