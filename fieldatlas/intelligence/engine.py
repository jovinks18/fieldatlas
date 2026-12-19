"""Pure site scoring, ordering and brief generation. No I/O."""
from .evidence import assess
from .model import FIT, WORKFLOWS, band, commercial, contributions, decide, score, weights

SCENARIOS = ("balanced", "concentration", "expansion")
STATUS_FILES = {"CALL_FIRST":"call_first", "HOLD":"verification_conflicts",
                "RESEARCH_REQUIRED":"research_required", "VISIT_READY":"visit_ready"}


def key(r):
    return r["org_pac_id"], r["adrs_id"]


def evaluate(row, evidence, cfg):
    reasons, features = commercial(row, cfg)
    quality = assess(row, evidence, cfg)
    readiness, reason = decide(reasons, quality["states"], quality["risks"], cfg["readiness"])
    parts = {"confidence":quality["details"]}
    scores = {}
    for scenario in SCENARIOS:
        w = weights(cfg, row["target"], scenario)
        points = contributions(features, w)
        scores[scenario] = score(points)
        parts[scenario] = {
            k: dict(status="observed", factor=features[k][0], weight=w[k],
                    points=points[k], explanation=features[k][1]) for k in FIT}
    account = {k: row[k] for k in (
        "target","org_pac_id","adrs_id","facility_name","adr_ln_1","adr_ln_2","ln_2_sprs",
        "city","state","zip_code","phone","reported_phones","observed_clinicians","target_clinicians",
        "houston_sites","group_count","num_org_mem","specialty_mix","source_sha256","release_date")}
    account.update(target_share=round(row["target_clinicians"]/row["observed_clinicians"],6),
                   eligible=not reasons, exclusions=" | ".join(reasons), baseline_rank=row["group_rank"],
                   baseline_decision=row["decision"], commercial_fit=scores["balanced"],
                   fit_band=band(scores["balanced"],cfg), concentration_fit=scores["concentration"],
                   expansion_fit=scores["expansion"], confidence=quality["confidence"],
                   coverage=quality["coverage"], observed_quality=quality["observed_quality"],
                   readiness=readiness, next_action=reason, risks="|".join(quality["risks"]),
                   evidence_ids="|".join(r["evidence_id"] for r in evidence),
                   source_urls=" | ".join(sorted({r["source_url"] for r in evidence})))
    account.update({k+"_status":v for k,v in quality["states"].items()})
    return account, parts


def order(r, scenario="balanced"):
    field = "commercial_fit" if scenario == "balanced" else scenario+"_fit"
    return -r[field], -r["target_clinicians"], -r["observed_clinicians"], *key(r)


def best(rows, scenario="balanced"):
    groups = {}
    for row in sorted(rows, key=lambda r: order(r, scenario)):
        groups.setdefault(row["org_pac_id"], row)
    return list(groups.values())


def brief(a, parts, evidence, cfg, source):
    s = cfg["specialties"][a["target"]]
    facts = {k:a[k] for k in ("org_pac_id","adrs_id","facility_name","adr_ln_1","adr_ln_2",
             "city","state","zip_code","phone","specialty_mix","observed_clinicians",
             "target_clinicians","houston_sites","group_count","num_org_mem")}
    gaps = [k.removesuffix("_status") for k,v in a.items()
            if k.endswith("_status") and v in ("missing","unverified","conflicting") and
            (k != "unit_status" or a["group_count"]>1 or a["ln_2_sprs"] or "roster_collision" in a["risks"])]
    gaps.append("decision-maker location and authority")
    return dict(facts=facts, target=a["target"], commercial_fit=a["commercial_fit"],
                data_confidence=a["confidence"], evidence_coverage=a["coverage"],
                observed_quality=a["observed_quality"], field_readiness=a["readiness"],
                score_breakdown={k:parts[k] for k in ("balanced","confidence")},
                reasons_to_prioritize=[
                    f"{a['target_clinicians']} of {a['observed_clinicians']} observed NPIs list {s['label']} as primary.",
                    parts["balanced"]["size"]["explanation"],
                    f"{a['houston_sites']} Houston site IDs linked by the same CMS group ID."],
                commercial_hypotheses={"suggested_buyer_persona":s["persona"],
                    "workflows_to_explore":dict(zip(WORKFLOWS,s["workflows"])),
                    "discovery_questions":s["questions"]},
                risks=list(filter(None,a["risks"].split("|"))), missing_information=gaps,
                recommended_next_action=a["next_action"],
                cms_source={k:source[k] for k in ("origin","release","sha256","dataset_id")},
                evidence=evidence)


def compute(facts, evidence, cfg, source, run_id):
    accounts, components, briefs = [], {}, []
    for row in facts:
        observations = evidence.get(key(row), [])
        a, parts = evaluate(row, observations, cfg)
        a["run_id"] = run_id
        components[key(a)] = parts
        accounts.append(a)
        if a["eligible"]:
            briefs.append(dict(run_id=run_id, **brief(a,parts,observations,cfg,source)))
    accounts.sort(key=lambda r: (not r["eligible"], order(r)))
    eligible = [a for a in accounts if a["eligible"]]
    organizations = best(eligible)
    ranks = {key(a):i for i,a in enumerate(organizations,1)}
    for i,a in enumerate(accounts,1):
        a["location_rank"] = i if a["eligible"] else None
        a["organization_rank"] = ranks.get(key(a))
    return accounts, components, briefs
