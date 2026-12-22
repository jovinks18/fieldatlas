"""Local, cited claims. A reasoner can prioritize only eligible hypotheses and questions."""
from hashlib import sha256
import json
from .consolidate import (
    consolidate,
    evidence_rows,
    reviewed_aliases,
    WORKFLOWS,
    normalized_url,
)

# Product, page, suggested role, hypothesis, discovery question.
PLAYS = {
    "appointment": (
        "Patient calls",
        "calls",
        "Scheduling manager",
        "Explore whether appointment requests need manual callbacks.",
        "How are appointment requests assigned and followed up?",
    ),
    "referral": (
        "Referrals",
        "referrals",
        "Referral coordinator",
        "Check whether referrals stall while records are collected.",
        "Who tracks incomplete referrals through scheduling?",
    ),
    "insurance": (
        "Insurance and prior authorization",
        "insurance",
        "Revenue cycle manager",
        "Explore whether coverage checks delay bookings.",
        "When does the team verify coverage and handle exceptions?",
    ),
    "recall": (
        "Bringing patients back",
        "back",
        "Practice manager",
        "Explore whether follow-up reminders require manual work.",
        "How do you track patients due for follow-up?",
    ),
    "telephone": (
        "Patient calls",
        "calls",
        "Front desk manager",
        "Check whether incoming calls reach the right team.",
        "Where do unanswered calls go during peak hours?",
    ),
}
PLAYS["authorization"] = (
    "Insurance and prior authorization",
    "insurance",
    "Authorization lead",
    "Explore whether authorization follow-up causes rework.",
    "Who follows up on pending authorizations?",
)
PLAYS["benefits"] = PLAYS["insurance"]
QUESTIONS = {
    "owner": "Which decisions are made locally and which are centralized?",
    "measure": "How do you measure response time for patient requests?",
    "handoff": "Which handoff takes the most staff time?",
    "identity": "How is this office identified in the scheduling system?",
}
VERSION = "evidence-plan-1"
INSTRUCTIONS = """Prioritize discovery for a US healthcare operations sales team.
The input is consolidated public business evidence. Pending observations are clues only.
Prefer branch-specific support over organization context. Never infer a verified workflow.
Choose a primary workflow key and two different follow-up keys from the given options.
The primary determines the initial discovery question and suggested buyer. Avoid repetition.
Prefer complementary questions that could disprove fit or clarify ownership."""


def options(items, sources):
    result = {}
    for key in PLAYS:
        for item in items:
            if item["field"] != key or item["conflicts"]:
                continue
            if key in WORKFLOWS and item["value"] not in (
                WORKFLOWS[key],
                "Telephone appointments",
                "Online appointments",
                "Referral forms",
            ):
                continue
            if key == "telephone" and "Fax" in item["purposes"]:
                continue
            eligible = [
                o
                for o in item["observations"]
                if o["scope"] in ("Branch", "Organization")
            ]
            if not eligible:
                continue
            result[key] = dict(
                ref=item["id"],
                scope=eligible[0]["scope"],
                support=len(
                    {normalized_url(sources[o["source"]]["url"]) for o in eligible}
                ),
                approved=any(o["decision"] == "ACCEPT" for o in eligible),
            )
            break
    return result


def findings(ws, db, t, sid):
    a = ws.facts[t, sid][0]
    return consolidate(
        a,
        evidence_rows(db, ws.sha, sid),
        ws.shared_phone(db, a),
        reviewed_aliases(db, ws.sha, a["org_pac_id"]),
    )


def prepare(ws, db, t, sid):
    a = ws.facts[t, sid][0]
    detail = ws.detail(db, t, sid)
    account = detail["account"]
    groups = findings(ws, db, t, sid)
    refs = {
        "CMS": dict(
            label=f'CMS {ws.source["release"]} · {sid}', url=ws.source["origin"]
        )
    }
    for item in groups["items"]:
        supporting = sorted(
            item["observations"],
            key=lambda o: o["scope"] not in ("Branch", "Organization"),
        )
        refs[item["id"]] = dict(
            label=item["field"].replace("_", " ") + " · " + item["value"],
            url=groups["sources"][supporting[0]["source"]]["url"],
        )
    verified = []
    risks = []
    evidence = detail["evidence"]
    disputed = {
        e["evidence_type"]
        for e in evidence
        if e["verification_status"] in ("negative", "conflicting")
    }
    for i, e in enumerate(evidence):
        ref = f"V{i+1}"
        refs[ref] = dict(
            label=e["source_name"] + " · " + e["checked_at"],
            url=e["source_url"],
            id=e["evidence_id"],
        )
        k = e["evidence_type"]
        status = e["verification_status"]
        if status == "verified" and k in disputed:
            continue
        label = k.replace("_", " ").capitalize()
        claim = dict(text=f'{label} · {e["observed_value"] or status}', refs=[ref])
        if status == "verified":
            verified.append(claim)
        else:
            claim[
                "text"
            ] = f'{label} {status} · {e["observed_value"] or "review needed"}'
            if k == "telephone" and status == "conflicting" and a["phone"]:
                claim[
                    "text"
                ] += f' against CMS {a["phone"]}. Confirm routing before use.'
                claim["refs"].append("CMS")
            risks.append(claim)
    conflicts = [i["id"] for i in groups["items"] if i["conflicts"]]
    if conflicts:
        risks.append(
            dict(
                text=f"Findings with discrepancies · {len(conflicts)}. Check the source and branch before use.",
                refs=conflicts,
            )
        )
    plays = options(groups["items"], groups["sources"])
    if not plays:
        risks.append(
            dict(
                text="Confirm which team handles intake before assessing workflow fit.",
                refs=["CMS"],
            )
        )
    readiness = account["readiness"]
    if readiness in ("HOLD", "EXCLUDED"):
        plays = {}
        risks.insert(
            0,
            dict(
                text=f"{readiness} · Resolve eligibility and identity before outreach.",
                refs=["CMS", *[f"V{i+1}" for i in range(len(evidence))]],
            ),
        )
    context = dict(
        specialty=t, observed=a["observed_clinicians"], target=a["target_clinicians"]
    )
    # This allowlist is the entire provider payload. Never serialize the account, quotes or notes.
    public = dict(
        **context,
        workflows={
            k: {f: v for f, v in opt.items() if f in ("scope", "support")}
            for k, opt in plays.items()
        },
    )
    local = [VERSION, ws.sha, sid, public, groups, verified, risks, refs, readiness]
    digest = sha256(
        json.dumps(local, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    specialty = {"orthopedic": "orthopedics", "pain": "pain management"}.get(t, t)
    rationale = f'CMS lists {context["target"]} of {context["observed"]} clinicians here in {specialty}.'
    if plays:
        rationale += " Explore whether the team shares an intake process."
    elif readiness in ("HOLD", "EXCLUDED"):
        rationale += " Prioritize identity review."
    return dict(
        **groups,
        name=a["facility_name"],
        address=" ".join(filter(None, [a["adr_ln_1"], a["adr_ln_2"]])),
        site=sid,
        readiness=readiness,
        refs=refs,
        verified=verified,
        risks=risks,
        plays=plays,
        public=public,
        digest=digest,
        action=dict(
            text=account["next_action"],
            refs=["CMS", *[f"V{i+1}" for i in range(len(evidence))]],
        ),
        why=dict(
            text=rationale,
            refs=["CMS"],
        ),
    )


def questions(data):
    return {k: PLAYS[k][4] for k in data["plays"]} | QUESTIONS


def schema(data):
    keys = list(questions(data))
    return dict(
        type="object",
        properties={
            "primary": dict(type="string", enum=list(data["plays"])),
            "second": dict(type="string", enum=keys),
            "third": dict(type="string", enum=keys),
        },
        required=["primary", "second", "third"],
        additionalProperties=False,
    )


def validate_plan(data, output):
    plan = json.loads(output)
    if (
        not isinstance(plan, dict)
        or set(plan) != {"primary", "second", "third"}
        or not all(isinstance(v, str) for v in plan.values())
    ):
        raise ValueError
    if (
        plan["primary"] not in data["plays"]
        or len(set(plan.values())) != 3
        or not set(plan.values()) <= questions(data).keys()
    ):
        raise ValueError
    return plan


def ordered_plays(plays):
    return sorted(
        plays,
        key=lambda k: (
            plays[k]["scope"] != "Branch",
            not plays[k]["approved"],
            -plays[k]["support"],
        ),
    )


def sales_angle(plays):
    # A telephone listing alone does not establish a patient workflow.
    return next((k for k in ordered_plays(plays) if k in WORKFLOWS), None)


def render(data, plan=None):
    plays = data["plays"]
    order = ordered_plays(plays)
    angle = sales_angle(plays)
    if plan:
        order = [plan["primary"], *[k for k in order if k != plan["primary"]]]
        selected = [plan[k] for k in ("primary", "second", "third")]
    else:
        selected = (
            [*order[:2], "owner", "handoff", "measure"][:3]
            if plays
            else ["identity", "owner", "handoff"]
        )
    opportunities = []
    products = set()
    for k in order:
        product, path, role, hypothesis, _ = PLAYS[k]
        if path in products:
            continue
        products.add(path)
        opportunities.append(
            dict(
                text=hypothesis,
                product=product,
                url="https://www.akomi.com/product/" + path,
                refs=[plays[k]["ref"]],
                scope=plays[k]["scope"],
                review="Reviewed" if plays[k]["approved"] else "Pending review",
            )
        )

    def cite(k):
        return [plays[k]["ref"]] if k in plays else ["CMS"]

    return {k: v for k, v in data.items() if k not in ("public", "plays")} | dict(
        opportunities=opportunities,
        sales_angle=dict(field=angle, **plays[angle]) if angle else None,
        persona=dict(
            text=PLAYS[order[0]][2]
            if order
            else "Practice administrator for identity checks",
            refs=cite(order[0] if order else "identity"),
        ),
        questions=[dict(text=questions(data)[k], refs=cite(k)) for k in selected],
        mode="OpenAI · cached" if plan else "Local rules",
    )
