"""Metric registry. Each metric lists its contributing records once, then derives the
headline, the comparisons and the drill-down from that same list."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median
from types import SimpleNamespace as Row

from ..integrations.crm.contract import gaps

NONE = "__none__"

# Any one field in a tuple is enough.
OPP_LINK = ("opportunities.organization_id", "opportunities.location_id")
SIGN_DATE = ("stage_history.occurred_at", "opportunities.closed_at")
OWNER = ("opportunities.owner_id", "ownership_history.owner_id")
ACT_LINK = (
    "activities.organization_id",
    "activities.location_id",
    "activities.opportunity_id",
    "activities.contact_id",
)
INTRO_LINK = ("introductions.opportunity_id", "introductions.organization_id")
TASK_LINK = ("tasks.opportunity_id", "tasks.organization_id", "tasks.location_id")
SIGNED = ["opportunities.stage", OPP_LINK, SIGN_DATE]
ACTIVITY = ["activities.kind", "activities.occurred_at"]
HISTORY = [
    "stage_history.opportunity_id",
    "stage_history.stage",
    "stage_history.occurred_at",
]


def metric(
    label, view, needs, unit, window, definition, denominator="", stage="", dims=None
):
    return Row(
        label=label,
        view=view,
        needs=needs,
        unit=unit,
        window=window,
        definition=definition,
        denominator=denominator,
        stage=stage,
        dims=dims or ("rep", "territory", "channel"),
    )


METRICS = {
    "ramp": metric(
        "Weeks from start to first signature",
        "performance",
        ["representatives.start_date", *SIGNED, OWNER],
        "weeks",
        "cohort",
        "Median weeks from a representative's start date to the first new practice signature credited to them. Covers everyone who started by the end date, whatever the start of the date range.",
        "Representatives with a first signature. Those without one are listed as ramping and stay out of the median.",
        "won",
        ("rep",),
    ),
    "per_rep": metric(
        "Practices signed per rep",
        "performance",
        ["representatives.external_id", *SIGNED, OWNER],
        "ratio",
        "period",
        "Distinct practices first signed in the date range, divided by representatives. Credit goes to the owner on the signature date.",
        "Active representatives who started by the end date, including those still ramping, plus anyone credited in the range. A territory filter keeps only representatives with an opportunity or activity there.",
        "won",
    ),
    "active_partners": metric(
        "Active partners last quarter",
        "performance",
        [
            "introductions.partner_id",
            "introductions.occurred_at",
            INTRO_LINK,
            "opportunities.external_id",
        ],
        "count",
        "quarter",
        "Distinct partners whose introduction led to an opportunity, with the introduction dated in the last full calendar quarter before the end date. When several partners introduced one opportunity, only the first counts.",
    ),
    "partner_signed": metric(
        "Partner-sourced practices signed",
        "performance",
        ["introductions.partner_id", INTRO_LINK, *SIGNED],
        "count",
        "period",
        "Distinct practices first signed in the date range whose signed opportunity was introduced by a partner on or before the signature date.",
        "All distinct practices signed in the range, shown for context.",
        "won",
    ),
    "signed": metric(
        "Practices signed",
        "performance",
        SIGNED,
        "count",
        "period",
        "Distinct practices whose first standing signature falls in the date range. A practice is a parent organization, so extra branches, repeat opportunities and duplicate CRM organizations linked to one CMS group count once.",
        stage="won",
    ),
    "outreach_demo": metric(
        "Outreach to demo",
        "performance",
        [*ACTIVITY, ACT_LINK],
        "rate",
        "started",
        "Practices with a completed demo on or after their first recorded call, visit or meeting.",
        "Practices whose first outreach falls in the date range and were not already signed. Demos count through today, so recent ranges can still rise.",
    ),
    "decision_maker": metric(
        "Decision-maker contact rate",
        "performance",
        [*ACTIVITY, ACT_LINK, "activities.contact_id", "contacts.decision_maker"],
        "rate",
        "period",
        "Practices with at least one activity involving a contact the CRM marks as a decision-maker.",
        "Practices contacted in the date range where at least one contact has a recorded decision-maker flag.",
    ),
    "demo_signature": metric(
        "Demo to signature",
        "performance",
        [*ACTIVITY, ACT_LINK, *SIGNED],
        "rate",
        "started",
        "Practices first signed on or after their first completed demo.",
        "Practices whose first demo falls in the date range and were not already signed. Signatures count through today, so recent ranges can still rise.",
        "won",
    ),
    "cycle": metric(
        "Median sales cycle",
        "performance",
        [*SIGNED, "opportunities.opened_at"],
        "days",
        "period",
        "Median days from opportunity opened to first signature.",
        "Practices first signed in the date range with a recorded opened date.",
        "won",
    ),
    "outreach": metric(
        "Outreach activities",
        "performance",
        ACTIVITY,
        "count",
        "period",
        "Recorded calls, visits and meetings dated in the range. Each activity counts once.",
    ),
    "demos": metric(
        "Demos completed",
        "performance",
        ACTIVITY,
        "count",
        "period",
        "Recorded demos dated in the range up to now. The CRM feed has no attendance or no-show status.",
    ),
    "opened": metric(
        "Opportunities opened",
        "performance",
        ["opportunities.opened_at"],
        "count",
        "period",
        "Opportunities with an opened date in the range. This counts opportunities, not practices.",
    ),
    "introductions": metric(
        "Introductions",
        "partners",
        ["introductions.partner_id", "introductions.occurred_at"],
        "count",
        "period",
        "Distinct partner and practice pairs first introduced in the date range. Repeat introductions count once.",
    ),
    "partner_qualified": metric(
        "Qualified opportunities",
        "partners",
        ["introductions.partner_id", INTRO_LINK, "opportunities.external_id", *HISTORY],
        "count",
        "period",
        "Partner-credited opportunities that first entered a qualified stage in the date range. Choose the qualified stages in Review settings.",
        stage="qualified",
    ),
    "partner_demos": metric(
        "Opportunities with a demo",
        "partners",
        [
            "introductions.partner_id",
            INTRO_LINK,
            "opportunities.external_id",
            *ACTIVITY,
            ACT_LINK,
        ],
        "count",
        "period",
        "Partner-credited opportunities with a completed demo in the date range, on or after the introduction. A practice-level demo counts only when the practice has one opportunity.",
    ),
    "partner_revenue": metric(
        "Attributed contract value",
        "partners",
        ["introductions.partner_id", INTRO_LINK, *SIGNED, "opportunities.amount"],
        "money",
        "period",
        "Recorded contract value of the partner-sourced practices signed in the range. Uses the signed opportunity only. This is not recognized revenue, and currencies are never combined.",
        stage="won",
    ),
}
KPIS = ("ramp", "per_rep", "active_partners", "partner_signed")
FUNNEL = ("outreach_demo", "decision_maker", "demo_signature", "cycle")
PERIOD = ("outreach", "demos", "opened", "signed")
PARTNER = (
    "introductions",
    "partner_qualified",
    "partner_demos",
    "partner_signed",
    "partner_revenue",
)


def blocked(cfg, settings, m):
    """Setup gaps for one metric, including the stage meanings it depends on."""
    missing = gaps(cfg, m.needs)
    if m.stage == "qualified" and not settings.qualified_stages:
        missing.append("qualified stages")
    elif m.stage in ("won", "open") and cfg and m.stage not in cfg.stages.values():
        if "stage definitions" not in missing:
            missing.append("a stage mapped to " + m.stage)
    return missing


class Window:
    def __init__(self, start, end):
        self.start, self.end = start, end
        quarter = date(end.year, 3 * ((end.month - 1) // 3) + 1, 1)
        self.last = quarter - timedelta(days=1)
        self.first = date(self.last.year, self.last.month - 2, 1)

    def holds(self, day):
        return self.start <= day <= self.end


class Calculator:
    def __init__(self, facts, window, filters):
        self.f, self.w, self.filters = facts, window, filters
        self._rows = {}
        self._contacted = None

    def narrowed(self, **filters):
        """Same period and facts with one more filter, for a comparison cell."""
        other = Calculator(self.f, self.w, self.filters | filters)
        other._contacted = self._contacted
        return other

    # Records ---------------------------------------------------------------
    def record(self, role, resource, item, practice, rep, dates, note="", **extra):
        """Roles: counted, base (denominator only), ramping, missing, context."""
        links = self.f.settings
        opp = extra.pop("opp", None)
        link = links.link(resource, item.id)
        if not link and opp:
            link = links.link("opportunities", opp.id)
        if not link and practice:
            link = links.link("organizations", practice.org_id)
        return dict(
            role=role,
            resource=resource,
            id=item.id,
            name=extra.pop("name", None) or (practice.name if practice else item.id),
            branch=practice.branch if practice else None,
            rep=rep,
            owner=self.f.rep_name(rep),
            territory=extra.pop("territory", practice.territory if practice else None),
            channel=extra.pop("channel", practice.channel if practice else None),
            dates=[
                dict(label=k, date=str(self.f.day(v) if "T" in v else v))
                for k, v in dates
                if v
            ],
            note=note,
            link=link,
            **dict(value=None, partner=None, currency=None) | extra,
        )

    def from_opp(self, role, opp, rep, dates, note="", **extra):
        return self.record(
            role,
            "opportunities",
            opp,
            opp.practice,
            rep,
            dates,
            note,
            **dict(territory=opp.territory, channel=opp.channel, opp=opp) | extra,
        )

    def from_activity(self, role, a, dates, note="", **extra):
        return self.record(
            role,
            "activities",
            a,
            a.practice,
            a.representative_id,
            dates,
            note,
            **dict(
                territory=a.territory,
                channel=a.channel,
                opp=self.f.everything.get(a.opportunity_id),
            )
            | extra,
        )

    def matches(self, row, dims):
        return all(
            not self.filters.get(k)
            or (row[k] if row[k] is not None else NONE) == self.filters[k]
            for k in dims
        )

    def rows(self, key):
        if key not in self._rows:
            dims = METRICS[key].dims
            found = [r for r in getattr(self, "rows_" + key)() if self.matches(r, dims)]
            if key == "per_rep":
                found += self.roster(found)
            self._rows[key] = found
        return self._rows[key]

    # Signatures ------------------------------------------------------------
    def rows_signed(self):
        f = self.f
        for opp in f.opportunities.values():
            if not opp.stage_class:
                yield self.from_opp(
                    "missing", opp, opp.owner_id, [], "Stage is not classified"
                )
            elif opp.stage_class == "won":
                dates = [("Signed", opp.signed_at)]
                first = f.first.get(opp.key)
                if not opp.key:
                    if not opp.signed_at or self.w.holds(f.day(opp.signed_at)):
                        yield self.from_opp(
                            "missing",
                            opp,
                            opp.owner_id,
                            dates,
                            "No organization or location link",
                        )
                elif not opp.signed_at:
                    yield self.from_opp(
                        "context" if first else "missing",
                        opp,
                        opp.owner_id,
                        [],
                        "Extra signature without a date. Practice already signed"
                        if first
                        else "Signature date is not recorded",
                    )
                elif self.w.holds(f.day(opp.signed_at)):
                    if first is opp:
                        yield self.from_opp(
                            "counted", opp, opp.signer, dates, opp.basis
                        )
                    else:
                        yield self.from_opp(
                            "context",
                            opp,
                            f.owner_at(opp, opp.signed_at)[0],
                            dates,
                            "Practice already signed on " + str(f.day(first.signed_at)),
                        )
            elif opp.reversed_at and self.w.holds(f.day(opp.reversed_at)):
                yield self.from_opp(
                    "context",
                    opp,
                    opp.owner_id,
                    [("Earlier signature", opp.reversed_at)],
                    "Reopened or lost after signing",
                )

    def rows_per_rep(self):
        for r in self.rows_signed():
            if r["role"] == "counted":
                opp = self.f.opportunities[r["id"]]
                if not opp.signer:
                    r = r | dict(
                        role="missing",
                        note="Owner on the signature date is not recorded",
                    )
                else:
                    r = r | dict(note=opp.signer_basis)
            yield r

    def roster(self, signed):
        f = self.f
        credited = {r["rep"] for r in signed if r["role"] == "counted"}
        territory = self.filters.get("territory")
        present = None
        if territory:
            present = {
                x.owner_id
                for x in f.opportunities.values()
                if (x.territory or NONE) == territory
            } | {
                x.representative_id
                for x in f.activities
                if (x.territory or NONE) == territory
            }
        chosen = self.filters.get("rep")
        rows = []
        for rep in sorted({*f.reps, *credited}):
            r = f.reps.get(rep)
            started = r and (
                not r.start_date or date.fromisoformat(r.start_date) <= self.w.end
            )
            active = r and not r.archived and started
            if chosen and rep != chosen:
                continue
            if rep in credited or (active and (present is None or rep in present)):
                rows.append(
                    self.record(
                        "base",
                        "representatives",
                        r or Row(id=rep),
                        None,
                        rep,
                        [("Started", r.start_date if r else None)],
                        "Representative in the denominator",
                        name=f.rep_name(rep),
                    )
                )
        return rows

    def rows_ramp(self):
        f = self.f
        firsts = {}
        for opp in sorted(f.first.values(), key=lambda o: (o.signed_at, o.id)):
            if f.day(opp.signed_at) > self.w.end:
                continue
            if not opp.signer or opp.signer not in f.reps:
                yield self.from_opp(
                    "missing",
                    opp,
                    opp.signer,
                    [("Signed", opp.signed_at)],
                    "Credited owner is not in the representatives feed"
                    if opp.signer
                    else "Owner on the signature date is not recorded",
                )
            else:
                firsts.setdefault(opp.signer, opp)
        for opp in f.opportunities.values():
            if (
                opp.stage_class == "won"
                and not (opp.signed_at and opp.key)
                and opp.key not in f.first
            ):
                yield self.from_opp(
                    "missing",
                    opp,
                    opp.owner_id,
                    [("Signed", opp.signed_at)],
                    "Signature date is not recorded"
                    if opp.key
                    else "No organization or location link",
                )
        for rep in f.reps.values():
            opp = firsts.get(rep.id)

            def row(role, note, value=None):
                return self.record(
                    role,
                    "representatives",
                    rep,
                    None,
                    rep.id,
                    [
                        ("Started", rep.start_date),
                        ("First signature", opp and opp.signed_at),
                    ],
                    note,
                    name=f.rep_name(rep.id),
                    value=value,
                    opp=opp,
                )

            if not rep.start_date:
                if opp or not rep.archived:
                    yield row("missing", "Start date is not recorded")
                continue
            start = date.fromisoformat(rep.start_date)
            if start > self.w.end:
                continue
            if opp:
                weeks = (f.day(opp.signed_at) - start).days / 7
                if weeks < 0:
                    yield row(
                        "missing", "First signature is earlier than the start date"
                    )
                else:
                    yield row(
                        "counted", opp.practice.name + " · " + opp.signer_basis, weeks
                    )
            elif rep.archived:
                yield row("context", "Archived before a first signature")
            else:
                yield row("ramping", "Still ramping", (self.w.end - start).days / 7)

    def rows_cycle(self):
        for r in self.rows_signed():
            if r["role"] == "counted":
                opp = self.f.opportunities[r["id"]]
                dates = [("Opened", opp.opened_at), ("Signed", opp.signed_at)]
                days = (
                    opp.opened_at
                    and (self.f.day(opp.signed_at) - self.f.day(opp.opened_at)).days
                )
                if days is None or days < 0:
                    note = (
                        "Opened date is not recorded"
                        if days is None
                        else "Opened after the signature date"
                    )
                    yield self.from_opp("missing", opp, opp.signer, dates, note)
                else:
                    yield self.from_opp(
                        "counted", opp, opp.signer, dates, opp.basis, value=days
                    )
            else:
                yield r

    # Activity --------------------------------------------------------------
    def in_period(self, demo=None):
        for a in self.f.activities:
            if self.w.holds(self.f.day(a.occurred_at)) and (
                demo is None or (a.kind == "demo") == demo
            ):
                yield a

    def rows_outreach(self):
        for a in self.in_period(False):
            yield self.from_activity(
                "counted", a, [(a.kind.capitalize(), a.occurred_at)]
            )

    def rows_demos(self):
        for a in self.in_period(True):
            yield self.from_activity("counted", a, [("Demo", a.occurred_at)])

    def rows_opened(self):
        for opp in self.f.opportunities.values():
            if not opp.opened_at:
                yield self.from_opp(
                    "missing", opp, opp.owner_id, [], "Opened date is not recorded"
                )
            elif self.w.holds(self.f.day(opp.opened_at)):
                yield self.from_opp(
                    "counted", opp, opp.owner_id, [("Opened", opp.opened_at)]
                )

    def unlinked(self, demo):
        for a in self.in_period(demo):
            if not a.key:
                yield self.from_activity(
                    "missing",
                    a,
                    [(a.kind.capitalize(), a.occurred_at)],
                    "No practice link",
                )

    def rows_outreach_demo(self):
        f = self.f
        yield from self.unlinked(False)
        for key, a in f.outreach.items():
            day = f.day(a.occurred_at)
            if not self.w.holds(day):
                continue
            signed, demo = f.first.get(key), f.demos.get(key)
            dates = [
                ("First outreach", a.occurred_at),
                ("First demo", demo and demo.occurred_at),
            ]
            if signed and f.day(signed.signed_at) < day:
                yield self.from_activity(
                    "context", a, dates, "Already signed before this outreach"
                )
            elif demo and f.day(demo.occurred_at) < day:
                yield self.from_activity(
                    "context", a, dates, "Demo came before the first recorded outreach"
                )
            else:
                yield self.from_activity(
                    "counted" if demo else "base",
                    a,
                    dates,
                    "" if demo else "No demo yet",
                )

    def rows_demo_signature(self):
        f = self.f
        yield from self.unlinked(True)
        for key, a in f.demos.items():
            day = f.day(a.occurred_at)
            if not self.w.holds(day):
                continue
            signed = f.first.get(key)
            dates = [
                ("First demo", a.occurred_at),
                ("Signed", signed and signed.signed_at),
            ]
            unknown = [
                o
                for o in f.by_practice[key]
                if not o.stage_class or (o.stage_class == "won" and not o.signed_at)
            ]
            if signed and f.day(signed.signed_at) < day:
                yield self.from_activity(
                    "context", a, dates, "Already signed before this demo"
                )
            elif signed:
                yield self.from_activity("counted", a, dates)
            elif unknown:
                yield self.from_activity(
                    "missing", a, dates, "Signature date or stage is not recorded"
                )
            else:
                yield self.from_activity("base", a, dates, "Not signed")

    def rows_decision_maker(self):
        yield from self.unlinked(None)
        if self._contacted is None:
            self._contacted = defaultdict(list)
            for a in self.in_period():
                if a.key:
                    self._contacted[
                        a.key, a.representative_id, a.territory, a.channel
                    ].append(a)
        # Judge a practice once per filter selection, not once per representative.
        practices = defaultdict(list)
        for (key, rep, territory, channel), items in self._contacted.items():
            seen = dict(rep=rep, territory=territory, channel=channel)
            if self.matches(seen, seen):
                practices[key] += items
        for items in practices.values():
            known = [
                a for a in items if a.contact and a.contact.decision_maker is not None
            ]
            reached = [a for a in known if a.contact.decision_maker]
            a = min(reached or known or items, key=lambda x: (x.occurred_at, x.id))
            role = "counted" if reached else "base" if known else "missing"
            note = (
                "Decision-maker reached"
                if reached
                else "Other contacts only"
                if known
                else "Decision-maker flag is not recorded"
            )
            yield self.from_activity(role, a, [("Contacted", a.occurred_at)], note)

    # Partners --------------------------------------------------------------
    def from_intro(self, role, i, dates, note="", **extra):
        return self.record(
            role,
            "introductions",
            i,
            i.practice,
            i.rep,
            dates,
            note,
            **dict(
                territory=i.territory,
                channel=i.channel,
                partner=i.partner_id,
                opp=i.opp,
            )
            | extra,
        )

    def credited(self, opp):
        """Partner holding this opportunity. A tie is reported, never split or guessed."""
        i = opp.credit
        return None if not i or i.contested else i.partner_id

    def rows_introductions(self):
        f = self.f
        seen = set()
        for i in sorted(f.introductions, key=lambda i: (i.occurred_at or "~", i.id)):
            pair = (i.partner_id, i.key or i.id)
            if not i.occurred_at:
                if pair not in seen:
                    yield self.from_intro(
                        "missing", i, [], "Introduction date is not recorded"
                    )
                continue
            repeat = pair in seen
            seen.add(pair)
            if self.w.holds(f.day(i.occurred_at)):
                yield self.from_intro(
                    "context" if repeat else "counted",
                    i,
                    [("Introduced", i.occurred_at)],
                    "Repeat introduction of the same practice" if repeat else "",
                )

    def rows_active_partners(self):
        for i in self.f.introductions:
            if not i.occurred_at:
                yield self.from_intro(
                    "missing", i, [], "Introduction date is not recorded"
                )
                continue
            if not self.w.first <= self.f.day(i.occurred_at) <= self.w.last:
                continue
            dates = [("Introduced", i.occurred_at)]
            if i.gap:
                yield self.from_intro("missing", i, dates, i.gap)
            elif not i.opp:
                yield self.from_intro("context", i, dates, "No opportunity yet")
            elif i.opp.credit.contested:
                yield self.from_intro(
                    "missing", i, dates, "Two partners share the same introduction time"
                )
            elif i.opp.credit is not i:
                yield self.from_intro(
                    "context", i, dates, "Opportunity was introduced earlier"
                )
            else:
                yield self.from_intro("counted", i, dates)

    def sourced(self):
        """Signed practices in the period, with the introduction that sourced each one."""
        for r in self.rows_signed():
            opp = self.f.opportunities[r["id"]]
            i = opp.credit
            if r["role"] == "counted":
                if not i:
                    r = r | dict(role="base", note="No partner introduction")
                elif i.occurred_at and self.f.day(i.occurred_at) > self.f.day(
                    opp.signed_at
                ):
                    r = r | dict(role="base", note="Introduced after signing")
                else:
                    intro = (
                        [dict(label="Introduced", date=str(self.f.day(i.occurred_at)))]
                        if i.occurred_at
                        else []
                    )
                    r = r | dict(
                        partner=self.credited(opp),
                        dates=intro + r["dates"],
                        note="Partner tie, credited to neither"
                        if i.contested
                        else ""
                        if i.occurred_at
                        else "Explicit link, introduction date is not recorded",
                    )
            yield r | dict(partner=r["partner"] or self.credited(opp))

    def rows_partner_signed(self):
        return self.sourced()

    def rows_partner_revenue(self):
        for r in self.sourced():
            if r["role"] == "counted":
                opp = self.f.opportunities[r["id"]]
                if opp.amount is None:
                    yield r | dict(
                        role="missing", note="Contract value is not recorded"
                    )
                else:
                    yield r | dict(value=opp.amount, currency=opp.currency)
            elif r["role"] != "base":
                yield r

    def partner_opportunities(self):
        for opp in self.f.opportunities.values():
            if opp.credit:
                yield opp, self.credited(opp)

    def rows_partner_qualified(self):
        qualified = set(self.f.settings.qualified_stages)
        for opp, partner in self.partner_opportunities():
            entered = next(
                (e["occurred_at"] for e in opp.events if e["stage"] in qualified), None
            )
            if entered and self.w.holds(self.f.day(entered)):
                yield self.from_opp(
                    "counted",
                    opp,
                    opp.owner_id,
                    [("Qualified", entered)],
                    partner=partner,
                )
            elif not entered and opp.stage in qualified:
                yield self.from_opp(
                    "missing",
                    opp,
                    opp.owner_id,
                    [],
                    "Date of the qualified stage is not recorded",
                    partner=partner,
                )

    def rows_partner_demos(self):
        f = self.f
        for opp, partner in self.partner_opportunities():
            since = opp.credit.occurred_at
            alone = opp.key and len(f.by_practice[opp.key]) == 1
            demo = next(
                (
                    a
                    for a in f.demos_by[opp.key]
                    if self.w.holds(f.day(a.occurred_at))
                    and (not since or f.day(a.occurred_at) >= f.day(since))
                    and (a.opportunity_id == opp.id if a.opportunity_id else alone)
                ),
                None,
            )
            if demo:
                yield self.from_opp(
                    "counted",
                    opp,
                    opp.owner_id,
                    [("Demo", demo.occurred_at)],
                    partner=partner,
                )

    # Results ---------------------------------------------------------------
    def summarize(self, key, rows):
        m = METRICS[key]
        roles = Counter(r["role"] for r in rows)
        counted = [r for r in rows if r["role"] == "counted"]
        missing = roles["missing"]
        value, over, status, message = len(counted), None, "ok", ""
        if key == "active_partners":
            value = len({r["partner"] for r in counted})
        elif key == "per_rep":
            over = roles["base"]
            value = len(counted) / over if over else None
        elif key == "partner_signed":
            over = roles["counted"] + roles["base"]
        elif m.unit == "rate":
            over = roles["counted"] + roles["base"]
            value = 100 * len(counted) / over if over else None
        elif m.unit in ("weeks", "days"):
            value = median(r["value"] for r in counted) if counted else None
        elif m.unit == "money":
            totals = Counter()
            for r in counted:
                totals[r["currency"]] += r["value"]
            value = [
                dict(currency=k, cents=v)
                for k, v in sorted(totals.items(), key=lambda x: x[0] or "~")
            ]
        if value is None:
            status = "empty"
            message = {
                "ramp": "No first signatures yet",
                "per_rep": "No active representatives",
                "outreach_demo": "No first outreach in this range",
                "decision_maker": "No contacted practices with a known role",
                "demo_signature": "No first demos in this range",
                "cycle": "No signatures in this range",
            }[key]
        elif not counted and missing and m.unit != "rate":
            # Something undated or unlinked could belong here, so zero is unproven.
            value, status, message = (
                None,
                "unconfirmed",
                "Records exist but lack the data to count them",
            )
        usable = len(rows) - missing - roles["context"]
        if key == "per_rep":
            usable -= roles["base"]
        return dict(
            value=value,
            counted=len(counted),
            over=over,
            ramping=roles["ramping"],
            status=status,
            message=message,
            missing=missing,
            usable=usable,
            coverage=[
                dict(note=k, count=n)
                for k, n in Counter(
                    r["note"] for r in rows if r["role"] == "missing"
                ).most_common()
            ],
        )
