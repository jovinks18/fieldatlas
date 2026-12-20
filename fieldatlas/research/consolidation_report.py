"""Measure saved discovery work, once per CMS group-location, with no network access."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import json

from .briefing import prepare, render
from .quality import workspace


def measure(ws, db):
    briefs = []
    fields = Counter()
    raw = Counter()
    phones = Counter()
    sites = db.execute(
        """SELECT j.site,j.specialty FROM discovery_runs d
        JOIN research_jobs j ON j.id=d.job WHERE j.snapshot=? ORDER BY j.created,j.id""",
        [ws.sha],
    )
    seen = set()
    for site, t in sites:
        if site in seen:
            continue
        seen.add(site)
        b = render(prepare(ws, db, t, site))
        if not b["raw"]:
            continue
        briefs.append(b)
        for item in b["items"]:
            fields[item["field"]] += 1
            raw[item["field"]] += len(item["observations"])
            phones.update(item["purposes"])
    expected = db.execute(
        """SELECT count(*) FROM proposals p JOIN research_sources s ON p.source=s.id
        JOIN discovery_runs d ON d.job=s.job JOIN research_jobs j ON j.id=d.job WHERE j.snapshot=?""",
        [ws.sha],
    ).fetchone()[0]
    if sum(raw.values()) != expected:
        raise RuntimeError("Discovery proposal coverage mismatch")

    def branch(s, prior):
        return (
            s["prior"] == "CONFIRMED_BRANCH" and s["authority"] != "Directory"
            if prior
            else s["outcome"] == "Branch"
        )

    def counts(prior):
        support = [sum(branch(s, prior) for s in b["sources"].values()) for b in briefs]
        return dict(sites=sum(n > 0 for n in support), pages=sum(support))

    pending = sum(
        o["decision"] not in ("REJECT", "ACCEPT")
        for b in briefs
        for i in b["items"]
        for o in i["observations"]
    )
    totals = dict(
        snapshot=ws.sha,
        sites=len(briefs),
        raw=expected,
        findings=sum(fields.values()),
        raw_pending=pending,
        pending=sum(b["pending"] for b in briefs),
        original_by_field=raw,
        findings_by_field=fields,
        purposes=phones,
        raw_conflicts=sum(
            bool(o["conflict"])
            for b in briefs
            for i in b["items"]
            for o in i["observations"]
        ),
        discrepancies=sum(bool(i["conflicts"]) for b in briefs for i in b["items"]),
        previous=counts(True),
        current=counts(False),
    )
    return totals, briefs


def markdown(totals, briefs):
    lines = [
        "# Fieldatlas · Saved discovery evidence",
        "",
        f'{totals["raw"]} proposals · {totals["findings"]} findings · {totals["sites"]} locations',
        "",
        "These local briefs contain hypotheses for review. All proposals remain subject to the original decisions.",
    ]
    for b in briefs:

        def cite(line):
            return (
                line["text"]
                + " "
                + " ".join(f'[{ref}]({b["refs"][ref]["url"]})' for ref in line["refs"])
            )

        lines += [
            "",
            f'## {b["name"]} · {b["address"]} · {b["readiness"]}',
            "",
            f'{b["raw"]} proposals · {len(b["items"])} findings · {b["site"]}',
            "",
            "**Why this account**  " + cite(b["why"]),
            "",
            "**Verified facts**",
            "",
        ]
        lines.extend(["- " + cite(f) for f in b["verified"]] or ["None on file."])
        lines += ["", "**Workflow hypotheses**", ""]
        lines.extend(
            [
                f'- [Akomi · {o["product"]}]({o["url"]}) · {o["scope"]} · {o["review"]} · '
                + cite(o)
                for o in b["opportunities"]
            ]
            or ["Defer product fit until the evidence supports it."]
        )
        lines += [
            "",
            "**Suggested buyer**  " + cite(b["persona"]),
            "",
            "**Discovery questions**",
            "",
        ]
        lines.extend(f"{i}. " + cite(q) for i, q in enumerate(b["questions"], 1))
        lines += [
            "",
            "**Next action**  " + cite(b["action"]),
            "",
            "**Unresolved risks**",
            "",
        ]
        lines.extend(
            ["- " + cite(r) for r in b["risks"]] or ["Review pending findings."]
        )
    return "\n".join(lines) + "\n"


def main():
    ws = workspace()
    with closing(ws.open()) as db:
        db.execute("BEGIN")
        totals, briefs = measure(ws, db)
    out = Path("outputs/consolidation")
    out.mkdir(parents=True, exist_ok=True)
    (out / "briefs.json").write_text(
        json.dumps(dict(totals=totals, accounts=briefs), indent=2)
    )
    (out / "briefs.md").write_text(markdown(totals, briefs))
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
