"""Playwright-only bootstrap. Replay a single public page into an isolated cache."""
from pathlib import Path
import os
import sqlite3
import tempfile
import time
import json
import hashlib
from fieldatlas.integrations import credentials, registry as providers
from fieldatlas.integrations.base import Search, Result, ProviderError
from fieldatlas.discovery.classify import queries
from fieldatlas.research.providers import EXCLUDED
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
    # Fixtures only. Exercise the SQLite cache path, never a successful provider call.
    marker = Path(str(dest) + ".connected")
    offline = credentials.Credential(
        "offline-browser-fixture", "Isolated test fixture", False
    )
    credentials.read = (
        lambda provider="tavily": offline
        if marker.exists() and provider == "tavily"
        else credentials.Credential("", "None", False)
    )
    credentials.write = lambda value, provider="tavily": False

    class BlockNetwork:
        def __init__(self, *args):
            pass

        def validate_connection(self):
            raise ProviderError("INVALID_CREDENTIALS", 401)

        def estimate_usage(self, spec):
            return 1

        def search(self, spec):
            raise ProviderError("INVALID_CREDENTIALS", 401)

    providers.PROVIDERS["tavily"] = BlockNetwork
    # The agent test asks for its own simulated web and model with a second marker.
    from agent_fixture import Pages, Script, registered
    from fieldatlas.agent import gemini, registry

    simulated = Path(str(dest) + ".agent")

    class Web(BlockNetwork):
        def search(self, spec):
            return Pages().search(spec) if simulated.exists() else super().search(spec)

    class Slow(Script):
        def turn(self, *args, **kw):
            # Slow enough to watch the steps arrive.
            time.sleep(0.7)
            return super().turn(*args, **kw)

    providers.PROVIDERS["tavily"] = Web
    registry.find = registered
    gemini.connect = lambda model, key, fallbacks: Slow()

    # Simulated positions, kept out of data/geocodes.sqlite.
    from fieldatlas.markets import api as markets

    def place(ws, key, ids):
        with ws.open() as db:
            for sid in ids:
                assert ws.facts["orthopedic", sid]
                n = int(hashlib.sha256(sid.encode()).hexdigest(), 16)
                db.execute(
                    "UPDATE projection SET status='MATCHED',lat=?,lon=? WHERE id=?",
                    [29.4 + n % 220 / 1000, -98.62 + n // 1000 % 220 / 1000, sid],
                )
        return dict(requested=len(ids), mapped=len(ids))

    markets.locate = place
    # Browser tests only. Keep the connector behind a memory keyring and a
    # fixed in-process response even if the UI submits a different origin.
    from fieldatlas.integrations.crm import api as crm

    class MemoryKeychain:
        def __init__(self):
            self.values = {}

        def get_password(self, service, account):
            return self.values.get((service, account))

        def set_password(self, service, account, value):
            self.values[service, account] = value

        def delete_password(self, service, account):
            self.values.pop((service, account))

    from fieldatlas.source import now
    from commercial_fixture import dataset

    commercial = dataset(now())
    keychain = MemoryKeychain()
    crm.keychain = lambda: keychain

    def fixture_response(reader, resource, args):
        reader.used += 1
        if reader.origin.hostname == "commercial.invalid":
            # Clearly named test records, dated relative to today.
            return commercial[resource.path.strip("/").replace("-", "_")]
        assert reader.origin.hostname == "crm.invalid"
        return {"result": {"entries": [{"business": {"id": "test-group"}, "notes": "private"}]}}

    crm.Reader.fetch = fixture_response
    with ws.open() as db:
        db.execute(
            "UPDATE integration_settings SET credential_id=?,status='CONNECTED',balance=75,balance_time=? WHERE provider='tavily'",
            [offline.identity, time.time()],
        )
        source = "https://cls.health/locations/gastroenterology-southeast-houston"
        site = db.execute(
            "SELECT id FROM projection WHERE specialty='gastroenterology' AND address like '10950 RESOURCE%' AND eligible"
        ).fetchone()[0]
        name = "Gastroenterologist in Southeast Houston | CLS Health"
        street = "10950 Resource Parkway Suite A Houston TX 77089"
        page = extract(
            source,
            f"<title>{name}</title><address>{street}</address><p>Book an appointment</p>".encode(),
        )
        db.execute(
            "INSERT INTO research_cache VALUES(?,?,?)",
            [source, time.time() + 3600, json.dumps(page)],
        )
        text = next(queries(ws.facts["gastroenterology", site][0]))[1]
        spec = Search(query=text, exclude=list(EXCLUDED))
        cachekey = hashlib.sha256(spec.model_dump_json().encode()).hexdigest()
        db.execute(
            "INSERT INTO discovery_cache VALUES(?,?,?)",
            [
                cachekey,
                time.time() + 3600,
                json.dumps(
                    [
                        Result(
                            title=name, url=source, rank=1, excerpt=street
                        ).model_dump()
                    ]
                ),
            ],
        )
    uvicorn.run("fieldatlas.workspace.api:app", host="127.0.0.1", port=8011)
