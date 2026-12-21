"""Resolve synced CRM rows into practices, signatures, owners and partner credit.

Everything here is read from SQLite and derived by fixed rules. A value the CRM
did not record stays None, so callers can report it instead of guessing."""
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from types import SimpleNamespace as Row
from zoneinfo import ZoneInfo


class Facts:
    def __init__(self, ws, db, source, settings, moment):
        self.db, self.source, self.settings = db, source, settings
        self.now = moment
        self.zone = ZoneInfo(settings.timezone)
        self.day = lru_cache(maxsize=None)(self._day)
        self.today = self.day(moment)
        self.reps = self._table("representatives", archived=True)
        self.orgs = self._table("organizations", archived=True)
        self.locations = self._table("locations", archived=True)
        self.contacts = self._table("contacts", archived=True)
        self.partners = self._table("partners", archived=True)
        self.targets = {
            (r["resource"], r["external_id"]): r["target"]
            for r in db.execute(
                """SELECT resource,external_id,target FROM crm_matches
                WHERE source=? AND snapshot=? AND status='linked'""",
                [source, ws.sha],
            )
        }
        self.cities = self._cities(ws)
        self.branches = defaultdict(set)
        for loc in self.locations.values():
            if loc.organization_id and not loc.archived:
                self.branches[loc.organization_id].add(self.place(loc))
        self.practice = lru_cache(maxsize=None)(self._practice)
        self._load_owners()
        self._load_opportunities()
        self._load_activities()
        self._credit_partners()

    def _table(self, kind, archived=False, order="external_id"):
        # Table and order names are fixed in this module, never request input.
        sql = f"SELECT * FROM crm_{kind} WHERE source=?"
        if not archived:
            sql += " AND archived=0"
        return {
            r["external_id"]: Row(id=r["external_id"], **dict(r))
            for r in self.db.execute(sql + " ORDER BY " + order, [self.source])
        }

    def _day(self, stamp):
        return datetime.fromisoformat(stamp).astimezone(self.zone).date()

    def _cities(self, ws):
        """CMS city for linked branches, used only when the CRM address omits one."""
        ids = sorted(
            {t for (kind, _), t in self.targets.items() if kind == "locations" and t}
        )
        if not ids:
            return {}
        if ws.catalog:
            rows = ws.catalog.query(
                "SELECT id,city,state FROM sites WHERE id IN (SELECT unnest(?))", [ids]
            )
        else:
            rows = self.db.execute("SELECT id,city,state FROM locality")
        return {r["id"]: (r["city"], r["state"]) for r in rows}

    def place(self, loc):
        city, state = loc.city, loc.state
        if not (city and state):
            city, state = self.cities.get(
                self.targets.get(("locations", loc.id)), (None, None)
            )
        if not (city and state):
            return None
        return " ".join(city.split()).title() + ", " + state.upper()

    def _practice(self, org_id, location_id):
        """A practice is a parent organization. Duplicate CRM organizations linked to
        one CMS group are the same practice. A branch stands alone only without a parent.
        """
        loc = self.locations.get(location_id)
        org_id = org_id or (loc.organization_id if loc else None)
        org = self.orgs.get(org_id)
        if not org_id and not location_id:
            return None
        group = self.targets.get(("organizations", org_id)) if org_id else None
        site = self.targets.get(("locations", location_id)) if location_id else None
        if group:
            key = "cms:" + group
        elif org_id:
            key = "org:" + org_id
        elif site:
            key = "cms:" + site.split("-")[0]
        else:
            key = "loc:" + location_id
        if location_id:
            territory = self.place(loc) if loc else None
        else:
            # Use the organization only when every active branch is in one place.
            places = self.branches.get(org_id, set())
            territory = next(iter(places)) if len(places) == 1 else None
        return Row(
            key=key,
            name=(org and org.name) or (loc and loc.name) or org_id or location_id,
            branch=loc.name if loc and org and loc.name != org.name else None,
            org_id=org_id,
            location_id=location_id,
            territory=territory,
            channel=org.acquisition_source if org else None,
        )

    def _load_owners(self):
        self.owners = defaultdict(list)
        for r in self.db.execute(
            """SELECT opportunity_id,location_id,organization_id,owner_id,occurred_at
            FROM crm_ownership_history WHERE source=? AND archived=0 AND occurred_at<=?
            ORDER BY occurred_at,external_id""",
            [self.source, self.now],
        ):
            for kind in ("opportunity_id", "location_id", "organization_id"):
                if r[kind]:
                    self.owners[kind, r[kind]].append((r["occurred_at"], r["owner_id"]))

    def owner_at(self, opp, at):
        """Owner on a past date. The most specific level with any record decides."""
        loc = self.locations.get(opp.location_id)
        org = self.orgs.get(opp.org_id)
        for key, current in (
            (("opportunity_id", opp.id), opp.owner_id),
            (("location_id", opp.location_id), loc and loc.owner_id),
            (("organization_id", opp.org_id), org and org.owner_id),
        ):
            events = self.owners.get(key) if key[1] else None
            if events:
                past = [owner for stamp, owner in events if stamp <= at]
                # A later handover proves today's owner may not be the right one.
                return (past[-1], "Ownership history") if past else (None, None)
            if current:
                return current, "Current owner, no history recorded"
        return None, None

    def rep_name(self, rep):
        r = self.reps.get(rep)
        return (r and r.name) or rep

    def _load_opportunities(self):
        events = defaultdict(list)
        for r in self.db.execute(
            """SELECT opportunity_id,stage,stage_class,occurred_at FROM crm_stage_history
            WHERE source=? AND archived=0 AND occurred_at<=?
            ORDER BY occurred_at,external_id""",
            [self.source, self.now],
        ):
            events[r["opportunity_id"]].append(r)
        self.everything = self._table("opportunities", archived=True)
        self.opportunities = {}
        self.by_practice = defaultdict(list)
        for opp in self.everything.values():
            opp.practice = self.practice(opp.organization_id, opp.location_id)
            opp.org_id = opp.practice.org_id if opp.practice else None
            opp.key = opp.practice.key if opp.practice else None
            opp.territory = opp.practice.territory if opp.practice else None
            opp.channel = opp.acquisition_source or (
                opp.practice.channel if opp.practice else None
            )
            opp.events = events.get(opp.id, [])
            opp.signed_at = opp.basis = opp.reversed_at = opp.credit = None
            if opp.archived or opp.stage_class == "excluded":
                continue
            self.opportunities[opp.id] = opp
            if opp.key:
                self.by_practice[opp.key].append(opp)
            self._sign(opp)
        # One practice signs once. Its earliest standing signature holds the credit.
        self.first = {}
        for opp in self.opportunities.values():
            if opp.signed_at and opp.key:
                held = self.first.get(opp.key)
                if not held or (opp.signed_at, opp.id) < (held.signed_at, held.id):
                    self.first[opp.key] = opp
        for opp in self.first.values():
            opp.signer, opp.signer_basis = self.owner_at(opp, opp.signed_at)

    def _sign(self, opp):
        start = left = None
        for e in opp.events:
            if e["stage_class"] == "won":
                start = start or e["occurred_at"]
                opp.reversed_at = e["occurred_at"]
            elif e["stage_class"]:
                # Reopening or losing a deal ends the signature it had.
                start, left = None, e["occurred_at"]
        if opp.stage_class != "won":
            return
        opp.reversed_at = None
        closed = opp.closed_at
        if start:
            opp.signed_at, opp.basis = start, "Stage history"
        elif closed and closed <= self.now and (not left or closed >= left):
            opp.signed_at, opp.basis = closed, "Close date"

    def _load_activities(self):
        self.activities, self.upcoming = [], []
        for a in self._table("activities", order="occurred_at,external_id").values():
            opp = self.everything.get(a.opportunity_id)
            org_id = a.organization_id or (opp and opp.organization_id)
            loc_id = a.location_id or (opp and opp.location_id)
            contact = self.contacts.get(a.contact_id)
            if not org_id and not loc_id and contact:
                org_id, loc_id = contact.organization_id, contact.location_id
            a.practice = self.practice(org_id, loc_id)
            a.key = a.practice.key if a.practice else None
            a.territory = (a.practice.territory if a.practice else None) or (
                opp.territory if opp else None
            )
            a.channel = (opp.channel if opp else None) or (
                a.practice.channel if a.practice else None
            )
            a.contact = contact
            (self.activities if a.occurred_at <= self.now else self.upcoming).append(a)
        self.outreach, self.demos = {}, {}
        self.demos_by = defaultdict(list)
        for a in self.activities:
            if a.key:
                (self.demos if a.kind == "demo" else self.outreach).setdefault(a.key, a)
                if a.kind == "demo":
                    self.demos_by[a.key].append(a)

    def related(self, records):
        """Find the records belonging to an opportunity. An explicit link wins.
        A practice-level record applies to each matching open opportunity."""
        index = defaultdict(list)
        for x in records:
            if not hasattr(x, "practice"):
                x.practice = self.practice(x.organization_id, x.location_id)
            if x.opportunity_id:
                index["opportunity", x.opportunity_id].append(x)
            elif x.practice:
                index["practice", x.practice.key].append(x)

        def lookup(opp):
            shared = index["practice", opp.key] if opp.key else []
            return index["opportunity", opp.id] + [
                x
                for x in shared
                if not (x.location_id and opp.location_id)
                or x.location_id == opp.location_id
            ]

        return lookup

    def open_tasks(self):
        return [t for t in self._table("tasks").values() if not t.completed_at]

    def _credit_partners(self):
        """Give each opportunity to at most one partner, the first to introduce it."""
        self.introductions = list(self._table("introductions").values())
        claims = defaultdict(list)
        for i in self.introductions:
            i.opp, i.gap = self._introduced(i)
            org = i.organization_id or (i.opp and i.opp.organization_id)
            i.practice = i.opp.practice if i.opp else self.practice(org, None)
            i.key = i.practice.key if i.practice else None
            i.territory = (
                i.opp.territory
                if i.opp
                else (i.practice.territory if i.practice else None)
            )
            i.channel = (
                i.opp.channel if i.opp else (i.practice.channel if i.practice else None)
            )
            i.rep = i.representative_id or (i.opp and i.opp.owner_id)
            if i.opp:
                claims[i.opp.id].append(i)
        for oid, rows in claims.items():
            dated = [i for i in rows if i.occurred_at]
            first = min((i.occurred_at for i in dated), default=None)
            leading = [i for i in rows if i.occurred_at == first]
            winner = leading[0]
            winner.contested = len({i.partner_id for i in leading}) > 1
            self.opportunities[oid].credit = winner

    def _introduced(self, i):
        i.contested = False
        if i.opportunity_id:
            opp = self.opportunities.get(i.opportunity_id)
            return opp, None if opp else "Linked opportunity is missing or excluded"
        practice = self.practice(i.organization_id, None)
        if not practice:
            return None, "No organization or opportunity link"
        options = [
            o
            for o in self.by_practice[practice.key]
            if not (i.occurred_at and o.opened_at)
            or self.day(o.opened_at) >= self.day(i.occurred_at)
        ]
        if len(options) > 1:
            return None, "Several opportunities could match"
        return (options[0], None) if options else (None, None)

    def partner_name(self, partner):
        r = self.partners.get(partner)
        return (r and r.name) or partner
