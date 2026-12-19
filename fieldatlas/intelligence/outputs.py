"""Local publication. Empty queues always retain their column names."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .analysis import compare, summary
from .engine import SCENARIOS, STATUS_FILES, best, key
from .store import breakdown, digest


def write_csv(path, records, fields):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def markdown_table(headers, records):
    def escape(x):
        return str(x if x is not None else "—").replace("|",r"\|").replace("\n"," ")
    return ["| "+" | ".join(headers)+" |", "|"+"---|"*len(headers)] + [
        "| "+" | ".join(map(escape,r))+" |" for r in records] + [""]


def address(a):
    return " ".join(filter(None,[a["adr_ln_1"],a["adr_ln_2"]]))


def example(b):
    f = b["facts"]
    hypotheses = b["commercial_hypotheses"]
    lines = [f"### {f['facility_name']} · {address(f)}", "",
        f"Houston TX {f['zip_code']} · CMS phone {f['phone'] or 'unresolved'} · "
        f"Group {f['org_pac_id']} · Site {f['adrs_id']}", "",
        f"**{b['field_readiness']}** · Fit {b['commercial_fit']} · Confidence {b['data_confidence']} "
        f"· Coverage {b['evidence_coverage']}% · Observed quality {b['observed_quality']}", "",
        f"CMS mix — {f['specialty_mix']}. Group-wide CMS size {f['num_org_mem'] or 'unknown'}.", "",
        *["- "+x for x in b["reasons_to_prioritize"]], ""]
    lines += markdown_table(["Measure","Check","Weight","Points","Basis"],(
        (k,p["status"],round(p["weight"],2),round(p["points"],3),p["explanation"])
        for dim in b["score_breakdown"].values() for k,p in dim.items()))
    risk_names = {"roster_collision":"same clinician roster at different streets in this group and ZIP",
                  "shared_address":f"{f['group_count']} CMS groups at this address ID"}
    risks = [risk_names.get(k,k.replace("_"," ")) for k in b["risks"]]
    lines += ["**Risks** — "+(", ".join(risks) or "No recorded flags. Visit permission still requires evidence."),
              "", "**Open checks** — "+", ".join(b["missing_information"]).replace("_"," "), "",
              "**Next action** — "+b["recommended_next_action"], "",
              "**Commercial hypotheses** · Suggested role to ask for — "+hypotheses["suggested_buyer_persona"],
              "", *[f"- {k} — {v}" for k,v in hypotheses["workflows_to_explore"].items()],
              "", "**Discovery questions**","", *[f"{i}. {q}" for i,q in enumerate(hypotheses["discovery_questions"],1)],
              "", f"[CMS source]({b['cms_source']['origin']}) · {b['cms_source']['release']}",""]
    for r in b["evidence"]:
        lines += [f"- [{r['source_name']}]({r['source_url']}) · {r['checked_at']} · {r['evidence_type']} "
                  f"({r['verification_status']}) — {r['observed_value']}. {r['notes']}"]
    return lines+[""]


def report(accounts, briefs, profile, stats, cfg, rankings, comparisons, overlap, run):
    target = accounts[0]["target"]
    method_link = "../../METHODOLOGY.md" if target=="orthopedic" else "../../../METHODOLOGY.md"
    x = profile["all"][0]
    cohort = stats["eligible"]
    lines = [f"# Houston account intelligence · {cfg['specialties'][target]['label']}","",
        f"CMS release {accounts[0]['release_date']} · Model {cfg['version']} · Created {run['created_utc']}",
        "", f"Run \x60{accounts[0]['run_id']}\x60", "", f"Configuration \x60{digest(cfg)}\x60",
        "", f"Source \x60{accounts[0]['source_sha256']}\x60", "",
        f"{len(accounts):,} locations scored. {cohort['count']} eligible locations across "
        f"{len(rankings['balanced'])} groups. {cohort['publicly_reviewed']} eligible sites have public desk evidence.",
        "", "Use the action column before outreach. Commercial rank alone never grants permission.","",
        "## Source distributions", "",
        f"{x['group_larger']:,} group counts exceed site counts. "
        f"{x['shared']} sites share an address ID, {x['no_phone']} have no phone and "
        f"{x['multiple_phones']} have multiple numbers. {x['no_street']} lack streets, "
        f"{x['blank_line2']:,} have blank second lines, {x['suppressed']} have suppression flags and "
        f"{x['no_zip']} lack ZIPs.", "",
        *markdown_table(["Site-weighted metric","Min","P25","Median","P75","P90","Max"],
             ((label,*[f"{v:,.2f}".rstrip("0").rstrip(".") if v is not None else None for v in x[k]])
               for k,label in [("observed","Observed clinicians"),("group_size","Group size"),
                               ("local_sites","Houston sites per group"),("groups_per_address","Groups per address")])),
        "Site and target medians below refer to the original eligible cohort. "
        "The other columns show how all sites with the target specialty narrow to that cohort.", ""]
    lines += markdown_table(["Specialty","Present","Below 3","Above 20","Eligible","Groups","Site median",
                             "Target median","Median share","Shared","No unique phone"],
        ((a["target"],p["sites"],p["below_min"],p["above_max"],a["sites"],a["organizations"],
          a["observed"][2],a["target_npis"][2],f"{a['concentration'][2]:.1%}",a["shared"],
          a["no_phone"]+a["multiple_phones"]) for p,a in zip(profile["target_present"],profile["m1_eligible"])))
    lines += ["Most frequent specialty combinations in the original eligible cohort",""]
    lines += markdown_table(["Primary labels at site","Sites"],
            [(m["mix"],m["sites"]) for m in profile["combinations"] if m["cohort"]==target][:5])
    lines += ["[Detailed distributions and exclusions](distributions.json) · "
              f"[Scoring methodology]({method_link})","",
              "## Fit, evidence and readiness","",
              "Fit uses target presence, preferred size, distinct target share and capped local site count. "
              "Confidence uses internal address and group checks plus corroboration and phone consistency. "
              "Coverage measures assessed weight. Observed quality excludes missing and unchecked evidence. "
              "A perfect result on these four checks does not verify vendor access.",""]
    for field in ["fit_band","confidence","coverage","observed_quality","readiness"]:
        a,b,c = [stats[k][field] for k in ("all","eligible","organization_winners")]
        labels = set(a)
        if field == "readiness":
            labels.update([*STATUS_FILES,"EXCLUDED"])
        sequence = sorted(labels) if field in ("fit_band","readiness") else sorted(
            labels,key=lambda x:float(x) if x!="None" else float("inf"))
        lines += markdown_table([field.replace("_"," ").title(),"All sites","Eligible","Group winners"],
                    ((label,a.get(label,0),b.get(label,0),c.get(label,0)) for label in sequence))
    for title,items in [("Commercial ranking",rankings["balanced"]),
                         ("Call first", best([a for a in accounts if a["readiness"]=="CALL_FIRST"])),
                         ("Holds", [a for a in accounts if a["readiness"]=="HOLD"])]:
        lines += [f"## {title} · up to ten", ""]
        if not items:
            lines += ["No qualifying locations.",""]
        else:
            lines += markdown_table(["#","Organization","Location","Target / site","Local sites","Fit",
                                     "Confidence","Coverage %","Action","Reason"],
                ((i,a["facility_name"],address(a),f"{a['target_clinicians']} / {a['observed_clinicians']}",
                  a["houston_sites"],a["commercial_fit"],a["confidence"],a["coverage"],
                  a["readiness"],a["next_action"]) for i,a in enumerate(items[:10],1)))
    lines += ["## Scenario sensitivity and original ranking","",
              "Each column selects its own best branch per group. Baseline extends the original "
              "ranking to ten using its stored group ranks. The original shortlist cut was five.",""]
    lines += markdown_table(["Rank",*rankings], ((i+1,*[v[i]["facility_name"] if i<len(v) else None
                    for v in rankings.values()]) for i in range(min(10,max(map(len,rankings.values()))))))
    lines += markdown_table(["First","Second","Depth","Common","Union","Jaccard"],(r.values() for r in overlap))
    lines += ["**Always in the scenario top ten** — "+(", ".join(r["facility_name"] for r in comparisons
                  if r["always_top10"]) or "None"), "", "Largest scenario rank ranges",""]
    lines += markdown_table(["Organization",*SCENARIOS,"Range"],
                  ((r["facility_name"],*[r[s+"_rank"] for s in SCENARIOS],r["rank_range"])
                   for r in sorted([x for x in comparisons if x["rank_range"]],
                                   key=lambda r:-r["rank_range"])[:5]))
    lines += ["See [rank movements](scenario_comparison.csv) and [baseline changes](baseline_comparison.csv).",
              "", "## Interpretation and next checks", "",
              "CMS affiliation counts can include hospital and billing records. Local sites can share a building "
              "or reflect address variants. Published numbers have not been dialed. Validate contact, unit, "
              "outpatient use and vendor policy separately. Research high-fit accounts without evidence and "
              "resolve holds before outreach. Compare later qualified outcomes across score bands before "
              "changing weights. No conversion or workload claims follow from these rankings.", "",
              "## Example account briefs", ""]
    by_key = {key(b["facts"]):b for b in briefs}
    for a in rankings["balanced"][:3]:
        lines += example(by_key[key(a)])
    return "\n".join(lines)


def publish(folder, result, cfg, profile, run):
    accounts,components,briefs = result
    eligible = [a for a in accounts if a["eligible"]]
    rankings, comparisons, overlap = compare(eligible,accounts)
    stats = summary(accounts,cfg)
    folder.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        def sites(name, records):
            write_csv(root/(name+".csv"),records,list(accounts[0]))
        sites("account_scores",accounts)
        winners = {a["org_pac_id"] for a in rankings["balanced"]}
        other_groups = best([a for a in accounts if a["org_pac_id"] not in winners])
        sites("organization_scores",rankings["balanced"] + other_groups)
        sites("top_commercial",rankings["balanced"][:10])
        for state,name in STATUS_FILES.items():
            sites(name,[a for a in eligible if a["readiness"]==state])
        sites("expansion_opportunities",[a for a in rankings["expansion"]
              if a["houston_sites"]>1 and a["readiness"]!="HOLD"])
        parts = breakdown(accounts,components)
        write_csv(root/"score_breakdown.csv",parts,list(next(breakdown(accounts,components))))
        fields = list(comparisons[0]) if comparisons else ["org_pac_id","facility_name",
                "balanced_rank","baseline_rank","baseline_minus_balanced_rank"]
        write_csv(root/"scenario_comparison.csv",comparisons,fields)
        write_csv(root/"baseline_comparison.csv",comparisons,[k for k in fields if
                  k.startswith(("baseline","balanced")) or k in ("org_pac_id","facility_name")])
        write_csv(root/"overlap.csv",overlap,list(overlap[0]))
        for name,doc in [("account_briefs",briefs), ("distributions",profile),
                         ("summary",stats), ("configuration",cfg), ("run",run)]:
            (root/(name+".json")).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n")
        text = report(accounts,briefs,profile,stats,cfg,rankings,comparisons,overlap,run)
        (root/"scoring_report.md").write_text(text,encoding="utf8")
        for path in root.iterdir():
            path.replace(folder/path.name)
    return stats
