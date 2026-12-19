"""Playwright-only bootstrap. Replay a single public page into an isolated cache."""
from pathlib import Path
import os
import sqlite3
import tempfile
import time
import json
import uvicorn

from fieldatlas.research.extract import extract
from fieldatlas.workspace.state import Workspace

if __name__ == "__main__":
    dest = Path(os.environ["FIELDATLAS_STATE"]).resolve()
    if (
        dest.parent != Path(tempfile.gettempdir()).resolve()
        or dest.exists()
        or not dest.name.startswith("fieldatlas-test-")
    ):
        raise RuntimeError("Use a new temporary test database")
    ws = Workspace(Path("data"), dest)
    url = "https://www.oadoc.com/houston-heights-orthopaedic-surgery-houston-tx/"
    # Prefer the real deterministic extraction from the pilot. No local decisions copied.
    cached = None
    if Path("data/workspace.sqlite").exists():
        with sqlite3.connect("file:data/workspace.sqlite?mode=ro", uri=True) as db:
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='research_cache'"
            ).fetchone():
                cached = db.execute(
                    "SELECT payload FROM research_cache WHERE url=?", [url]
                ).fetchone()
    fallback = b"<title>Orthopaedic Associates, LLP</title><address>2600 N Loop West, Suite 100 Houston, TX 77092</address><p>Request an Appointment</p>"
    with ws.open() as db:
        db.execute(
            "INSERT INTO research_cache VALUES(?,?,?)",
            [
                url,
                time.time() + 3600,
                cached[0] if cached else json.dumps(extract(url, fallback)),
            ],
        )
    uvicorn.run("fieldatlas.workspace.api:app", host="127.0.0.1", port=8011)
