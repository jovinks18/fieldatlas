"""A simulated model and simulated web pages for agent tests. Nothing here is real.

Page text is invented when a test runs, sits on reserved .invalid hosts and says it is
simulated, so no claim about a real practice is stored in this repository.
"""
import json
import zlib

from fieldatlas.agent.gemini import Call, Turn
from fieldatlas.integrations.base import Response, Result

OWNERS = {
    "independent": "is physician owned and independent",
    "hospital": "is part of Example Health System",
    "investor": "is a portfolio company of Example Capital",
    "unknown": "offers appointments on weekdays",
}


def owner(name):
    n = zlib.crc32(name.encode()) % 10
    return "hospital" if n == 0 else "investor" if n == 1 else "unknown" if n < 4 else "independent"


class Pages:
    """Stands in for Tavily."""

    queries = []

    def __init__(self, *args):
        pass

    def estimate_usage(self, spec):
        return 1

    def search(self, spec):
        Pages.queries.append(spec.query)
        name = spec.query.rsplit(" SAN ANTONIO TX ", 1)[0]
        need = "hiring front desk" in spec.query
        text = f"Simulated page. {name} {OWNERS[owner(name)]}."
        if need:
            text = f"Simulated page. {name} posted a front desk opening."
            if zlib.crc32(name.encode()) % 3 == 0:
                text += " Reviewers waited on hold for a long time."
        slug = "".join(c for c in name.lower() if c.isalnum())
        return Response(
            items=[
                Result(
                    title=f"{name} (simulated)",
                    url=f"https://{slug[:50]}.invalid/{'jobs' if need else 'about'}",
                    excerpt=text,
                    rank=1,
                )
            ],
            credits=1,
        )


def registered(sites):
    """Stands in for the national provider registry."""
    return {
        k: dict(
            url="https://registry.invalid/" + k,
            title=name + " (simulated registry)",
            text=f"{name}. Authorized official: SAMPLE PERSON MD. Title: Owner.",
            quote="Authorized official: SAMPLE PERSON MD. Title: Owner",
            owner=True,
        )
        for k, (name, state) in sites.items()
        if listed(name)
    }


def listed(name):
    return zlib.crc32(name.encode()) % 7 == 0


def outputs(history, name):
    return [
        json.loads(h["result"][0]["text"])
        for h in history
        if h["type"] == "function_result" and h["name"] == name
    ]


class Script:
    """Stands in for Gemini. Reads only what the real model would be sent."""

    def __init__(self, count=15, before=None, strict=False):
        self.strict = strict
        self.count, self.before, self.sent, self.calls = count, before, [], 0

    def reply(self, *calls):
        self.calls += 1
        made = [Call(f"c{self.calls}-{i}", n, a) for i, (n, a) in enumerate(calls)]
        steps = [
            dict(type="function_call", id=c.id, name=c.name, arguments=c.args) for c in made
        ]
        return Turn(steps, made, 100, 10)

    def turn(self, instructions, history, tools, cancelled=lambda: False, notify=None):
        self.sent.append(json.dumps([instructions, history]))
        if self.before:
            self.before(self)
        listed = outputs(history, "list_practices")
        if not listed:
            return self.reply(("list_practices", dict(count=self.count, independent_only=self.strict)))
        names = {p["id"]: p["name"] for p in listed[0]["practices"]}
        batches = outputs(history, "research")
        recorded = outputs(history, "record_findings")
        if len(batches) > len(recorded):
            return self.reply(("record_findings", dict(findings=self.judge(batches[-1], names))))
        done = {k for b in batches for k in b["sources"]}
        good = len(recorded[-1]["independent"] + recorded[-1]["not_confirmed"]) if recorded else 0
        left = [k for k in names if k not in done]
        if good < self.count and left:
            return self.reply(("research", dict(practices=left[:8], topic="ownership")))
        if not any("jobs" in json.dumps(b) or "front desk" in json.dumps(b) for b in batches):
            free = recorded[-1]["independent"]
            return self.reply(("research", dict(practices=free[:8], topic="need")))
        return self.reply(("propose", dict(practices=sorted(done))))

    def judge(self, batch, names):
        found = []
        for k, hits in batch["sources"].items():
            if not isinstance(hits, list):
                continue
            hits = [h for h in hits if "id" in h]
            f = dict(practice=k, owner="unknown", needs=[])
            for h in hits:
                for kind, phrase in OWNERS.items():
                    if phrase in h["text"] and kind != "unknown":
                        f.update(owner=kind, owner_source=h["id"], owner_quote=phrase)
                if "front desk opening" in h["text"]:
                    f["needs"].append(dict(kind="hiring", source=h["id"], quote="posted a front desk opening"))
                if "waited on hold" in h["text"]:
                    f["needs"].append(dict(kind="phones", source=h["id"], quote="waited on hold for a long time"))
            found.append(f)
        return found
