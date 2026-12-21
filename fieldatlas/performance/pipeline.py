"""Current-state pipeline exceptions. Each check runs only when its fields are mapped."""
from collections import Counter
from datetime import timedelta

from .metrics import ACT_LINK, ACTIVITY, HISTORY, TASK_LINK, metric

STAGE = "opportunities.stage"


def rule(label, needs, definition):
    return metric(
        label, "pipeline", [STAGE, *needs], "count", "now", definition, stage="open"
    )


# Listed in the order shown and used to pick each opportunity's lead reason.
RULES = {
    "missing_owner": rule(
        "Missing owner",
        ["opportunities.owner_id"],
        "Open opportunity with no owner, or owned by a representative archived in the CRM.",
    ),
    "overdue": rule(
        "Overdue follow-up",
        ["tasks.due_at", "tasks.completed_at", TASK_LINK],
        "An incomplete task is past its due date plus the grace period.",
    ),
    "upcoming_demo": rule(
        "Upcoming demo",
        [*ACTIVITY, ACT_LINK],
        "A demo is scheduled within the upcoming demo window. Listed for preparation, not as a problem.",
    ),
    "missing_next": rule(
        "Missing next action",
        ["tasks.completed_at", TASK_LINK],
        "No incomplete task and no future call, visit, meeting or demo.",
    ),
    "inactive": rule(
        "Inactive opportunity",
        [*ACTIVITY, ACT_LINK],
        "No completed activity within the inactivity limit. With no activity at all, the opened date is used.",
    ),
    "stalled": rule(
        "Too long in stage",
        HISTORY,
        "Days since the opportunity last entered its current stage exceed the stage limit. Returning to a stage restarts the count.",
    ),
}


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def entered(opp):
    """When the current uninterrupted run in this stage began, or None if unproven."""
    since = None
    for e in opp.events:
        since = (since or e["occurred_at"]) if e["stage"] == opp.stage else None
    return since


def inspect(f, opp, history, future, tasks, ready, unknown):
    """Return the exceptions and dates for one open opportunity."""
    s, today = f.settings, f.today
    done, ahead, pending = history(opp), future(opp), tasks(opp)
    due = sorted(t.due_at for t in pending if t.due_at)
    last = max(done, key=lambda a: a.occurred_at, default=None)
    demo = min(
        (a for a in ahead if a.kind == "demo"),
        key=lambda a: a.occurred_at,
        default=None,
    )
    since = entered(opp)
    flags = []

    def flag(kind, reason, action):
        flags.append(dict(type=kind, reason=reason, action=action))

    if "missing_owner" in ready:
        rep = f.reps.get(opp.owner_id)
        if not opp.owner_id:
            flag("missing_owner", "No owner in the CRM", "Assign an owner in the CRM.")
        elif rep and rep.archived:
            flag(
                "missing_owner",
                "Owner is archived in the CRM",
                "Reassign to an active representative.",
            )
    if "overdue" in ready:
        late = [
            d for d in due if f.day(d) + timedelta(days=s.overdue_grace_days) < today
        ]
        if late:
            days = (today - f.day(late[0])).days
            flag(
                "overdue",
                "Follow-up was due " + plural(days, "day") + " ago",
                "Complete or reschedule the follow-up.",
            )
        if any(not t.due_at for t in pending):
            unknown["overdue"] += 1
    if "upcoming_demo" in ready and demo:
        days = (f.day(demo.occurred_at) - today).days
        if days <= s.demo_window_days:
            when = (
                "today"
                if not days
                else "tomorrow"
                if days == 1
                else "in " + plural(days, "day")
            )
            flag("upcoming_demo", "Demo " + when, "Confirm attendees and the agenda.")
    if "missing_next" in ready and not pending and not ahead:
        scope = " or future activity" if "upcoming_demo" in ready else ""
        flag("missing_next", "No open task" + scope, "Schedule a dated next step.")
    if "inactive" in ready:
        reference = last.occurred_at if last else opp.opened_at
        if not reference:
            unknown["inactive"] += 1
        else:
            days = (today - f.day(reference)).days
            if days > s.inactive_days:
                reason = (
                    "No activity for " + plural(days, "day")
                    if last
                    else "No activity since it opened " + plural(days, "day") + " ago"
                )
                flag(
                    "inactive",
                    reason,
                    "Contact the practice, or close the opportunity.",
                )
    if "stalled" in ready:
        if not since:
            unknown["stalled"] += 1
        else:
            days = (today - f.day(since)).days
            limit = s.stage_limits.get(opp.stage, s.stage_days)
            if days > limit:
                flag(
                    "stalled",
                    plural(days, "day") + " in " + opp.stage + ", limit " + str(limit),
                    "Agree what moves this deal forward, or update its stage.",
                )
    order = list(RULES)
    flags.sort(key=lambda x: order.index(x["type"]))

    def day(stamp):
        return str(f.day(stamp)) if stamp else None

    return dict(
        id=opp.id,
        name=opp.practice.name if opp.practice else opp.id,
        branch=opp.practice.branch if opp.practice else None,
        territory=opp.territory,
        channel=opp.channel,
        rep=opp.owner_id,
        owner=f.rep_name(opp.owner_id),
        stage=opp.stage,
        stage_since=day(since),
        opened=day(opp.opened_at),
        last_activity=day(last and last.occurred_at),
        last_kind=last.kind if last else None,
        next_due=day(due[0] if due else None),
        next_demo=day(demo and demo.occurred_at),
        flags=flags,
        link=s.link("opportunities", opp.id) or s.link("organizations", opp.org_id),
    )


def review(f, matches, ready):
    """Open opportunities under the filters, with exceptions first."""
    history, future = f.related(f.activities), f.related(f.upcoming)
    tasks = f.related(f.open_tasks())
    unknown = Counter()
    items = [
        inspect(f, opp, history, future, tasks, ready, unknown)
        for opp in f.opportunities.values()
        if opp.stage_class == "open"
        and matches(
            dict(rep=opp.owner_id, territory=opp.territory, channel=opp.channel)
        )
    ]
    order = list(RULES)
    items.sort(
        key=lambda r: (
            not r["flags"],
            order.index(r["flags"][0]["type"]) if r["flags"] else 0,
            -len(r["flags"]),
            r["last_activity"] or "",
            r["name"],
            r["id"],
        )
    )
    counts = Counter(x["type"] for r in items for x in r["flags"])
    return items, counts, unknown
