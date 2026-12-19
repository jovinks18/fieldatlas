"""Independent source read and ranking check, without rewriting the database."""
import json

from .pipeline import connect
from .source import read_snapshot


def verify(data):
    with connect(data, read_only=True) as db:
        meta = json.loads(db.execute("SELECT metadata FROM snapshot").fetchone()[0])
        manifest, projected = read_snapshot(data, meta["sha256"])
        if meta != manifest:
            raise ValueError("Manifest differs from database metadata")
        # Reparse the national source with DuckDB, independently of Python csv.
        # WITH ORDINALITY numbers logical CSV records before the city filter.
        cols = ", ".join('"' + name.strip().replace('"', '""') + '" AS ' + key
                         for key, name in meta["header_map"].items())
        db.execute(f"""CREATE TEMP TABLE reread AS
            WITH raw AS (SELECT ordinality AS source_row, {cols}
                FROM read_csv(?, header=true, all_varchar=true, delim=',',
                              quote='"', escape='"', strict_mode=true, parallel=false)
                WITH ORDINALITY)
            SELECT * FROM raw WHERE norm(city)='HOUSTON' AND norm(state)='TX'""",
                   [str(projected.parent / "release.csv")])
        differences = db.execute("""
            WITH expected AS (SELECT * EXCLUDE (row_hash) FROM incoming)
            SELECT count(*) FROM (
                (FROM reread EXCEPT ALL FROM expected)
                UNION ALL
                (FROM expected EXCEPT ALL FROM reread)
            )""").fetchone()[0]
        if differences:
            raise ValueError(f"Source projection differs in {differences} records")

        results = {}
        for target, label in db.execute("FROM targets ORDER BY target").fetchall():
            candidates = db.execute("""
                SELECT norm(r.org_pac_id), norm(r.adrs_id), count(DISTINCT norm(r.npi)),
                       count(DISTINCT norm(r.npi)) FILTER (WHERE norm(r.pri_spec)=?)
                FROM reread r JOIN records d USING (source_row)
                JOIN offices o ON o.org_pac_id=d.org_pac_id AND o.adrs_id=d.adrs_id
                WHERE d.disposition='accepted' AND o.review_blockers=''
                GROUP BY 1,2""", [label]).fetchall()
            winners = {}
            for group, address, observed, specialty in sorted(
                    candidates, key=lambda x: (-x[3], -x[2], x[0], x[1])):
                if 3 <= observed <= 20 and specialty:
                    winners.setdefault(group, (address, observed, specialty))
            expected = [(group, *item) for group, item in list(winners.items())[:5]]
            actual = db.execute("""SELECT org_pac_id, adrs_id, observed_clinicians,
                target_clinicians FROM shortlist WHERE target=? ORDER BY rank""",
                                [target]).fetchall()
            if expected != actual:
                raise ValueError(f"Ranking mismatch for {target}")
            results[target] = {"eligible_groups": len(winners), "verified_picks": len(actual)}
        return {"houston_rows_checked": meta["houston_rows"], "rankings": results}
