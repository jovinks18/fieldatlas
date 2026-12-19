"""Build each export from a single read-only database connection."""
import json
import os
from pathlib import Path
import tempfile

from .pipeline import connect
from .source import now


def rows(db, sql, params=()):
    result = db.execute(sql, params)
    names = [c[0] for c in result.description]
    return [dict(zip(names, r)) for r in result.fetchall()]


def audit(db, target):
    meta = json.loads(db.execute("SELECT metadata FROM snapshot").fetchone()[0])
    totals = rows(db, """
        SELECT (SELECT count(*) FROM clinicians) AS clinicians,
               (SELECT count(DISTINCT npi) FROM records) AS input_npis,
               (SELECT count(DISTINCT adrs_id) FROM records) AS input_addresses,
               (SELECT count(DISTINCT org_pac_id) FROM records) AS input_groups,
               (SELECT count(*) FROM organizations) AS groups,
               (SELECT count(*) FROM locations) AS grouped_addresses,
               (SELECT count(*) FROM locations WHERE group_count > 1) AS shared_addresses,
               (SELECT count(*) FROM organizations WHERE houston_sites > 1) AS multisite_groups,
               (SELECT count(*) FROM offices) AS offices,
               (SELECT count(*) FROM office_clinicians) AS office_clinicians,
               (SELECT count(DISTINCT npi) FROM unresolved) AS unresolved_npis,
               (SELECT count(DISTINCT source_row) FROM review) AS review_rows,
               (SELECT count(*) FROM offices WHERE phone IS NULL) AS offices_without_unique_phone,
               (SELECT count(*) FROM offices WHERE review_blockers <> '') AS blocked_offices
    """)[0]
    missing = rows(db, """SELECT count(*) - count(npi) AS npi,
        count(*) - count(ind_enrl_id) AS ind_enrl_id,
        count(*) - count(org_pac_id) AS org_pac_id, count(*) - count(adrs_id) AS adrs_id,
        count(*) - count(phone) AS phone, count(*) - count(adr_ln_1) AS street,
        count(*) - count(facility_name) AS facility_name,
        count(*) - count(pri_spec) AS specialty,
        count(*) FILTER (WHERE ln_2_sprs='Y') AS suppressed_line_2 FROM records""")[0]
    dispositions = dict.fromkeys(
        ("accepted", "duplicate", "invalid_key", "conflict", "ungrouped"), 0)
    dispositions.update(db.execute("SELECT disposition, count(*) FROM records GROUP BY 1").fetchall())
    if sum(dispositions.values()) != meta["houston_rows"]:
        raise ValueError("Disposition counts do not reconcile")
    reviews = dict(db.execute("SELECT reason, count(*) FROM review GROUP BY 1").fetchall())
    decisions = dict(db.execute("""SELECT decision, count(*) FROM decisions
        WHERE target=? GROUP BY 1""", [target]).fetchall())
    if sum(decisions.values()) != totals["offices"]:
        raise ValueError("Unknown target or unreconciled decisions")
    eligible = rows(db, """SELECT target, count(*) AS offices,
        count(DISTINCT org_pac_id) AS groups
        FROM decisions WHERE exclusions='' GROUP BY target ORDER BY target""")
    specialties = rows(db, """SELECT pri_spec, count(*) AS affiliations,
        count(DISTINCT npi) AS distinct_npis,
        count(DISTINCT (org_pac_id, adrs_id)) AS offices
        FROM affiliations GROUP BY 1 ORDER BY 1""")
    return dict(run_utc=now(), target=target, source=meta, entities=totals,
                houston_dispositions=dispositions, missing_or_suppressed=missing,
                review_reasons=reviews, office_decisions=decisions,
                eligible=eligible, specialties=specialties,
                mappings=dict(db.execute("FROM targets").fetchall()))


TRACE = """SELECT i.source_row, i.npi, i.ind_enrl_id, i.org_pac_id, i.adrs_id,
                  i.pri_spec, i.facility_name, i.adr_ln_1, i.adr_ln_2, i.ln_2_sprs, i.zip_code,
                  i.phone, i.row_hash, s.source_sha256
           FROM shortlist s JOIN affiliations a USING (org_pac_id, adrs_id)
           JOIN incoming i ON i.source_row = a.source_row
           WHERE s.target = ? AND s.rank = 1 ORDER BY i.source_row"""


def render(stats, picks, trace):
    src, counts = stats["source"], stats["entities"]
    missing = stats["missing_or_suppressed"]
    cohort = next((x for x in stats["eligible"] if x["target"] == stats["target"]),
                  {"offices": 0, "groups": 0})
    lines = [
        f"# Houston office research · {stats['mappings'][stats['target']]}",
        "", f"Run {stats['run_utc']} · CMS release {src['release']} · "
        f"[{src['dataset_id']}]({src['origin']})", "", f"CSV SHA-256 \x60{src['sha256']}\x60",
        "", f"Scanned {src['source_rows']:,} records. {src['houston_rows']:,} matched Houston, TX.",
        "", " | ".join(f"{key} {value:,}" for key, value in stats["houston_dispositions"].items()),
        "", f"{counts['clinicians']:,} distinct NPIs across accepted and unresolved records. "
        f"{counts['groups']:,} groups at {counts['grouped_addresses']:,} distinct grouped address IDs "
        f"form {counts['offices']:,} group-location candidates. "
        f"{counts['shared_addresses']:,} address IDs have multiple groups.",
        "", f"Houston rows missing group ID {missing['org_pac_id']:,}, street {missing['street']:,}, "
        f"phone {missing['phone']:,}. Line 2 suppressed on {missing['suppressed_line_2']:,} rows.",
        "", "## Candidates to investigate", "",
        f"{cohort['offices']} eligible locations across {cohort['groups']} groups. "
        "See [all decisions](decisions.csv) and [the audit](audit.json) for exclusions.", "",
        "Eligible sites have 3–20 observed NPIs, a target primary specialty, a resolved name "
        "and an unambiguous street address within the group and site. Each group appears once. "
        "Rank by target count, then total observed NPIs, then ascending group and address IDs.",
        ""]
    for item in picks:
        street = " ".join(filter(None, (item["adr_ln_1"], item["adr_ln_2"])))
        zipcode = item["zip_code"] or ""
        if len(zipcode) == 9:
            zipcode = zipcode[:5] + "-" + zipcode[5:]
        phone = item["phone"] or "unresolved"
        if len(phone) == 10 and phone.isdigit():
            phone = f"({phone[:3]}) {phone[3:6]}-{phone[6:]}"
        lines.extend([
            f"### {item['rank']}. {item['facility_name']}", "",
            f"{street}, Houston, TX {zipcode} · CMS phone {phone} · Visit unverified", "",
            f"{item['evidence']} Group {item['org_pac_id']} · Address {item['adrs_id']} · "
            f"Flags {item['quality_flags'] or 'none'}", "", item["verification_question"], ""])
    if not picks:
        lines.append("No eligible sites in this segment.")
    if trace:
        lines.extend(["## First selection traced to the national file", "",
            "Data records start at 1 after the header. See [trace.csv](trace.csv) for original "
            "identifiers, source address, specialty and record hashes.", "",
            "| Record | NPI | Enrollment | Primary specialty |", "|---:|---|---|---|"])
        lines.extend(f"| {r['source_row']} | {r['npi']} | {r['ind_enrl_id']} | "
                     f"{r['pri_spec'] or 'unknown'} |" for r in trace)
    lines.extend(["", "## Before driving", "",
        "Check the practice’s public location, staff and visitor pages. Record the URL and date "
        "for each check. Leave gaps unverified.", "",
        "- [ ] Confirm an active outpatient office at the exact street address.",
        "- [ ] Verify the suite or floor and entrance, especially for suppressed units.",
        "- [ ] Check visitor and vendor policies, appointment requirements and hours.",
        "- [ ] Confirm where the referral or authorization manager works and who can approve a pilot.",
        "", "CMS uses a 12-month Medicare claims lookback. This subset can include hospitals "
        "and billing affiliations. It cannot establish total staff, ownership, workload, insurance "
        "mix, purchasing authority or buying intent. A missing group does not imply solo practice. "
        "The size band is experimental. No site has been cleared for a visit.", ""])
    return "\n".join(lines)


def export(data, output, target):
    output.mkdir(parents=True, exist_ok=True)
    with connect(data, read_only=True) as db, tempfile.TemporaryDirectory(dir=output) as tmp:
        stats = audit(db, target)
        selected = "SELECT * FROM shortlist WHERE target=? ORDER BY rank"
        picks = rows(db, selected, [target])
        trace = rows(db, TRACE, [target])
        if picks and len({r["npi"].strip() for r in trace}) != picks[0]["observed_clinicians"]:
            raise ValueError("First candidate trace does not reconcile")
        for name, sql, args in [
            ("offices", "FROM offices ORDER BY org_pac_id, adrs_id", []),
            ("review", "FROM review ORDER BY source_row, reason", []),
            ("shortlist", selected, [target]),
            ("decisions", """SELECT org_pac_id, adrs_id, observed_clinicians, target,
               target_clinicians, group_rank, decision FROM decisions WHERE target=?
               ORDER BY org_pac_id, adrs_id""", [target]),
            ("trace", TRACE, [target]),
        ]:
            db.sql(sql, params=args).write_csv(str(Path(tmp) / f"{name}.csv"), header=True)
        (Path(tmp) / "audit.json").write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n")
        (Path(tmp) / "report.md").write_text(render(stats, picks, trace), encoding="utf-8")
        for path in Path(tmp).iterdir():
            os.replace(path, output / path.name)
    return stats, picks
