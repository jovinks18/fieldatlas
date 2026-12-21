"""Local commercial imports. Fetch a bounded batch before starting the write transaction."""
from .client import MAX_ROWS
from .contract import FIELDS, require, Problem, project
from .matching import reconcile
from ...source import now


def collect(db, cfg, reader):
    records = {}
    marks = {}
    seen = 0
    for name, r in cfg.resources.items():
        require(not cfg.missing(name), "Complete required mappings before syncing.")
        saved = db.execute(
            "SELECT updated_at FROM crm_watermarks WHERE source=? AND resource=?",
            [cfg.base_url, name],
        ).fetchone()
        mark = saved[0] if r.since and saved else None
        for page in reader.pages(r, mark):
            seen += len(page)
            require(
                seen <= MAX_ROWS, "Record limit exceeded. Narrow the source export."
            )
            for obj in page:
                try:
                    row = project(cfg, name, obj, reader.secret)
                except Problem as e:
                    raise Problem(
                        name.replace("_", " ").capitalize() + " · " + str(e)
                    ) from None
                key = (name, row["external_id"])
                previous = records.get(key)
                if previous and previous != row:
                    a, b = previous.get("updated_at"), row.get("updated_at")
                    require(
                        a and b and a != b,
                        "Conflicting copies of an external ID. Check the source.",
                    )
                    if b < a:
                        continue
                records[key] = row
                if r.since:
                    marks[name] = max(marks.get(name, mark or ""), row["updated_at"])
    return records, marks


def apply(ws, db, cfg, run, records, marks):
    counts = dict(imported=0, unchanged=0, archived=0)
    source = cfg.base_url
    for (kind, eid), data in records.items():
        table = "crm_" + kind  # kind and columns come only from the contract registry
        old = db.execute(
            f"SELECT * FROM {table} WHERE source=? AND external_id=?", [source, eid]
        ).fetchone()
        if (
            old
            and old["updated_at"]
            and data.get("updated_at")
            and data["updated_at"] < old["updated_at"]
        ):
            counts["unchanged"] += 1
            continue
        row = {k: data.get(k) for k in FIELDS[kind]}
        if row["archived"] is None:
            row["archived"] = old["archived"] if old else 0
        if row["archived"] and old:
            # A deletion marker can contain nothing but the ID and timestamp.
            for k in row:
                if row[k] is None:
                    row[k] = old[k]
        if "stage" in row:
            row["stage_class"] = cfg.stages.get(row["stage"])
        if old and all(old[k] == v for k, v in row.items()):
            counts["unchanged"] += 1
            continue
        values = dict(source=source, **row, run_id=run)
        sql = f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join('?' for _ in values)})"
        sql += " ON CONFLICT(source,external_id) DO UPDATE SET " + ",".join(
            f"{k}=excluded.{k}" for k in values if k not in ("source", "external_id")
        )
        db.execute(sql, list(values.values()))
        counts["archived" if row["archived"] else "imported"] += 1

    for name, mark in marks.items():
        db.execute(
            "INSERT OR REPLACE INTO crm_watermarks VALUES (?,?,?)", [source, name, mark]
        )
    if {"organizations", "locations"} & cfg.resources.keys():
        reconcile(ws, db, source)
    return counts


def sync(ws, db, cfg, reader):
    # The service serializes manual operations. A surviving 'running' row is
    # an interrupted process, never proof that an import committed.
    with db:
        db.execute(
            "UPDATE crm_runs SET status='interrupted',finished=? WHERE status='running'",
            [now()],
        )
        run = db.execute(
            "INSERT INTO crm_runs(source,started,status) VALUES (?,?,'running')",
            [cfg.base_url, now()],
        ).lastrowid
    try:
        batch, marks = collect(db, cfg, reader)
        with db:
            db.execute("BEGIN IMMEDIATE")
            counts = apply(ws, db, cfg, run, batch, marks)
            db.execute(
                """UPDATE crm_runs SET status='completed', finished=?,requests=?,
             imported=?,unchanged=?,archived=? WHERE id=?""",
                [
                    now(),
                    reader.used,
                    counts["imported"],
                    counts["unchanged"],
                    counts["archived"],
                    run,
                ],
            )
    except Exception as exc:
        error = (
            str(exc)
            if isinstance(exc, Problem)
            else "Sync failed. Local changes rolled back."
        )
        with db:
            db.execute(
                "UPDATE crm_runs SET status='failed',finished=?,requests=?,error=? WHERE id=?",
                [now(), reader.used, error, run],
            )
        raise Problem(error) from None
    return counts
