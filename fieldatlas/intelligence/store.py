"""Content-addressed scoring runs. Store the exact facts, config and active evidence."""
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..pipeline import SQL
from ..source import now
from ..report import rows
from .engine import compute, key
from .evidence import FIELDS, active
from .model import require, validate


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",",":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def engine_hash():
    folder = Path(__file__).parent
    return digest({name:(folder/name).read_text() for name in
                   ("model.py","evidence.py","engine.py","store.py")})


def copy_rows(db, table, records):
    # Explicit destination schema preserves leading zeroes and nulls. Use a
    # temporary CSV for bulk loading without pandas or per-record SQL writes.
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"rows.csv"
        with path.open("w", newline="", encoding="utf8") as f:
            writer = csv.writer(f)
            for record in records:
                writer.writerow(["__FIELDATLAS_NULL__" if v is None else v for v in record])
        if path.stat().st_size:
            db.execute(f"""COPY {table} FROM ? (FORMAT CSV, HEADER FALSE,
                    NULL '__FIELDATLAS_NULL__', AUTO_DETECT FALSE, DELIMITER ',', QUOTE '"', ESCAPE '"')""", [str(path)])


def sync(db, records, source_hash):
    old = {r["evidence_id"]:r for r in rows(db,"FROM verification_evidence")}
    merged = old.copy()
    for r in records:
        identifier = r["evidence_id"]
        require(identifier not in merged or merged[identifier] == r, "Immutable evidence ID changed")
        merged[identifier] = r
    require(len(records) == len({r["evidence_id"] for r in records}), "Duplicate evidence ID")
    result = active(list(merged.values()), source_hash)
    for i in sorted(merged.keys() - old.keys()):
        db.execute("INSERT INTO verification_evidence VALUES (" + ",".join("?" for _ in FIELDS) + ")",
                   [merged[i][k] for k in FIELDS])
    return result


def breakdown(accounts, components):
    for a in accounts:
        for dim, items in components[key(a)].items():
            for label, part in items.items():
                yield dict(run_id=a["run_id"], org_pac_id=a["org_pac_id"], adrs_id=a["adrs_id"],
                           dimension=dim, component=label, **part)


def persist(db, run_id, facts, result):
    accounts, components, briefs = result
    raw = {key(f):encode(f) for f in facts}
    copy_rows(db,"account_scores", (
        (run_id,*key(a),a["eligible"],a["commercial_fit"],a["concentration_fit"],
         a["expansion_fit"],a["confidence"],a["coverage"],a["observed_quality"],raw[key(a)])
        for a in accounts))
    copy_rows(db,"score_components", (r.values() for r in breakdown(accounts,components)))
    copy_rows(db,"readiness_decisions", (
        (run_id,*key(a),a["readiness"],a["next_action"],
         encode({k:v for k,v in a.items() if k.endswith("_status")}),encode(list(filter(None,a["risks"].split("|")))))
        for a in accounts))
    copy_rows(db,"account_briefs", ((run_id,*key(b["facts"]),encode(b)) for b in briefs))


def run(db, target, cfg, observations):
    validate(cfg)
    require(target in cfg["specialties"], "Invalid target")
    db.begin()
    try:
        db.execute((SQL/"intelligence.sql").read_text())
        source = json.loads(db.execute("SELECT metadata FROM snapshot").fetchone()[0])
        evidence = sync(db, observations, source["sha256"])
        facts = rows(db, (SQL/"intelligence_inputs.sql").read_text(), [target])
        require(facts and all(f["target_label"] == cfg["specialties"][target]["label"] and
                f["source_sha256"] == source["sha256"] for f in facts), "Target or snapshot mismatch")
        require(evidence.keys() <= {key(f) for f in facts}, "Evidence site absent from this snapshot")
        active_rows = [r for pair in sorted(evidence) for r in evidence[pair]]
        hashes = [engine_hash(), digest(cfg), digest(facts)]
        run_id = digest([target,source,hashes,active_rows])
        result = compute(facts, evidence, cfg, source, run_id)
        if not db.execute("SELECT 1 FROM scoring_runs WHERE run_id=?", [run_id]).fetchone():
            db.execute("INSERT INTO scoring_runs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       [run_id,now(),target,cfg["version"],hashes[0],source["sha256"],
                        hashes[1],encode(cfg),encode(active_rows),hashes[2],encode(source)])
            persist(db,run_id,facts,result)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def replay(db, run_id):
    saved = rows(db,"SELECT * FROM scoring_runs WHERE run_id=?", [run_id])
    require(saved, "Unknown scoring run")
    r = saved[0]
    require(r["engine_hash"] == engine_hash(), "Engine changed. Use the original scoring code for replay.")
    cfg, source, evidence = (json.loads(r[k]) for k in ("config_json","source_json","evidence_json"))
    facts = [json.loads(x[0]) for x in db.execute(
        "SELECT facts FROM account_scores WHERE run_id=? ORDER BY org_pac_id, adrs_id",[run_id]).fetchall()]
    require(digest([r["target"],source,[engine_hash(),digest(cfg),digest(facts)],evidence]) == run_id,
            "Stored run inputs changed")
    result = compute(facts,active(evidence,source["sha256"]),cfg,source,run_id)
    expected = {(a["org_pac_id"],a["adrs_id"],a["commercial_fit"],a["concentration_fit"],
                 a["expansion_fit"],a["confidence"],a["coverage"],a["observed_quality"],
                 a["readiness"],a["next_action"]) for a in result[0]}
    actual = set(db.execute("""SELECT org_pac_id,adrs_id,commercial_fit,concentration_fit,expansion_fit,
        confidence,coverage,observed_quality,readiness,reason FROM account_scores
        JOIN readiness_decisions USING(run_id,org_pac_id,adrs_id) WHERE run_id=?""",[run_id]).fetchall())
    require(actual == expected, "Replayed scores or decisions differ")
    return result
