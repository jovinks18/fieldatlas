"""Deterministic distribution summaries and specialty-specific rank sensitivity."""
from collections import Counter
from itertools import combinations

from .engine import SCENARIOS, best
from ..report import rows


def distributions(db):
    # Quantiles always use sites as observations unless explicitly labeled groups.
    profile = {}
    for scope, where in [("all", "TRUE"), ("target_present","target_clinicians>0"),
                         ("m1_eligible","exclusions=''")]:
        profile[scope] = rows(db, f"""
            SELECT target, count(*) AS sites, count(DISTINCT org_pac_id) AS organizations,
              quantile_cont(observed_clinicians,[0,.25,.5,.75,.9,1]) AS observed,
              quantile_cont(target_clinicians,[0,.25,.5,.75,.9,1]) AS target_npis,
              quantile_cont(target_clinicians/observed_clinicians,[0,.25,.5,.75,.9,1]) AS concentration,
              quantile_cont(houston_sites,[0,.25,.5,.75,.9,1]) AS local_sites,
              quantile_cont(group_count,[0,.25,.5,.75,.9,1]) AS groups_per_address,
              quantile_cont(try_cast(num_org_mem AS BIGINT),[0,.25,.5,.75,.9,1]) AS group_size,
              countif(try_cast(num_org_mem AS BIGINT)>observed_clinicians) AS group_larger,
              countif(try_cast(num_org_mem AS BIGINT)=observed_clinicians) AS group_equal,
              countif(try_cast(num_org_mem AS BIGINT)<observed_clinicians) AS group_smaller,
              countif(try_cast(num_org_mem AS BIGINT) IS NULL) AS group_unknown,
              countif(group_count>1) AS shared, countif(reported_phones IS NULL) AS no_phone,
              countif(contains(quality_flags,'multiple_phones')) AS multiple_phones,
              countif(adr_ln_1 IS NULL) AS no_street, countif(adr_ln_2 IS NULL) AS blank_line2,
              countif(contains(quality_flags,'suite_suppressed')) AS suppressed,
              countif(zip_code IS NULL) AS no_zip,
              countif(contains(exclusions,'below_3')) AS below_min,
              countif(contains(exclusions,'above_20')) AS above_max,
              countif(review_blockers <> '') AS blocked
            FROM decisions WHERE {where} GROUP BY 1 ORDER BY 1""")
    profile["organization_site_histogram"] = rows(db, """
        SELECT houston_sites,count(*) AS organizations FROM organizations GROUP BY 1 ORDER BY 1""")
    profile["combinations"] = rows(db, """
        WITH mixes AS (SELECT org_pac_id,adrs_id,
          string_agg(coalesce(pri_spec,'UNKNOWN'),' + ' ORDER BY pri_spec) AS mix
          FROM specialty_counts GROUP BY ALL)
        SELECT coalesce(target,'all') AS cohort,mix,count(*) AS sites FROM (
          SELECT NULL AS target,mix FROM mixes UNION ALL
          SELECT target,mix FROM decisions JOIN mixes USING(org_pac_id,adrs_id) WHERE exclusions=''
        ) GROUP BY ALL ORDER BY cohort,sites DESC,mix""")
    profile["m1_decisions"] = rows(db, """
        SELECT target,decision,count(*) AS sites FROM decisions GROUP BY ALL ORDER BY 1,2""")
    return profile


def compare(eligible, accounts):
    rankings = {name:best(eligible,name) for name in SCENARIOS}
    rankings["baseline"] = sorted([a for a in accounts if a["baseline_rank"]],
                                  key=lambda a:a["baseline_rank"])
    indices = {name:{a["org_pac_id"]:(i,a) for i,a in enumerate(winners,1)}
               for name,winners in rankings.items()}
    comparisons = []
    for org in dict.fromkeys(o for index in indices.values() for o in index):
        record = dict(org_pac_id=org,facility_name=next(index[org][1]["facility_name"]
                      for index in indices.values() if org in index))
        for name,index in indices.items():
            rank, a = index.get(org,(None,{}))
            record[name+"_rank"] = rank
            record[name+"_address"] = a.get("adrs_id")
            if name != "baseline":
                record[name+"_score"] = a.get("commercial_fit" if name=="balanced" else name+"_fit")
            if name != "balanced":
                b = record["balanced_rank"]
                record[name+"_minus_balanced_rank"] = rank-b if rank and b else None
        ranks = [record[x+"_rank"] for x in SCENARIOS if record[x+"_rank"]]
        record["rank_range"] = max(ranks)-min(ranks) if ranks else None
        record["always_top10"] = bool(ranks) and max(ranks)<=10
        record["baseline_shortlist"] = bool(record["baseline_rank"] and record["baseline_rank"]<=5)
        record["balanced_shortlist"] = bool(record["balanced_rank"] and record["balanced_rank"]<=5)
        comparisons.append(record)
    overlap = []
    for left,right in combinations(rankings,2):
        for n in ([5,10] if right=="baseline" else [10]):
            a,b = [set(list(indices[k])[:n]) for k in (left,right)]
            overlap.append(dict(left=left,right=right,depth=n,common=len(a&b),union=len(a|b),
                                jaccard=round(len(a&b)/len(a|b),4) if a|b else None))
    return rankings,comparisons,overlap


def summary(accounts, cfg):
    from .model import band
    result = {}
    for name, cohort in [("all",accounts),("eligible",[a for a in accounts if a["eligible"]]),
                         ("organization_winners",[a for a in accounts if a["organization_rank"]])]:
        result[name] = {"count":len(cohort)}
        for k in ("readiness","fit_band","confidence","coverage","observed_quality"):
            result[name][k] = dict(Counter(str(x[k]) for x in cohort))
        result[name]["confidence_band"] = dict(Counter(band(a["confidence"],cfg) for a in cohort))
        result[name]["publicly_reviewed"] = sum(bool(x["evidence_ids"]) for x in cohort)
    return result
