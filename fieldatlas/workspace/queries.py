import re
from collections import Counter
from ..markets.catalog import HOME
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator

Target = Literal["orthopedic", "gastroenterology", "cardiology"]
# Pain and dermatology come from config/agent.toml. Market totals exclude them.
AnyTarget = Target | Literal["pain", "dermatology"]
Status = Literal["VISIT_READY", "CALL_FIRST", "RESEARCH_REQUIRED", "EXCLUDED", "HOLD"]


class Site(BaseModel):
    id: str
    specialty: AnyTarget
    org: str
    city: str | None = None
    state: str | None = None
    zip: str | None = None
    name: str | None
    address: str
    phone: str | None
    observed: int
    target_count: int
    concentration: float
    branches: int
    fit: float
    confidence: float
    coverage: float
    readiness: Status
    action: str
    eligible: bool
    status: str
    lat: float | None
    lon: float | None
    baseline: int | None
    focused: float
    expansion: float


class Page(BaseModel):
    items: list[Site]
    total: int
    mapped: int
    readiness_counts: dict[Status, int] = Field(default_factory=dict)
    angles: dict[str, str] = Field(default_factory=dict)


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specialty: AnyTarget | Literal["all"] = "orthopedic"
    market: str = Field(HOME, max_length=160)
    scope: Literal["eligible", "all"] = "eligible"
    view: Literal["locations", "organizations"] = "locations"
    sales: Literal["recommended", "all"] | None = None
    q: str = Field("", max_length=125)
    readiness: Status | None = None
    org: str | None = None
    site: str | None = None
    list_id: str | None = None
    min_fit: float = Field(0, ge=0, le=100)
    max_fit: float = Field(100, ge=0, le=100)
    min_confidence: float = Field(0, ge=0, le=100)
    max_confidence: float = Field(100, ge=0, le=100)
    min_coverage: float = Field(0, ge=0, le=100)
    max_coverage: float = Field(100, ge=0, le=100)
    min_observed: int = Field(1, ge=1, le=1000000)
    max_observed: int = Field(1000000, ge=1, le=1000000)
    mapped: bool | None = None
    bbox: str | None = None
    sort: Literal[
        "fit",
        "confidence",
        "coverage",
        "name",
        "address",
        "observed",
        "target_count",
        "concentration",
        "specialty",
        "readiness",
        "action",
        "branches",
    ] = "fit"
    direction: Literal["asc", "desc"] = "desc"
    limit: int = Field(50, ge=1, le=5000)
    offset: int = Field(0, ge=0, le=10000000)

    @model_validator(mode="after")
    def ranges(self):
        for k in ("fit", "confidence", "coverage", "observed"):
            if getattr(self, "min_" + k) > getattr(self, "max_" + k):
                raise ValueError("Reversed " + k + " range")
        if self.bbox:
            w, s, e, n = map(float, self.bbox.split(","))
            if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
                raise ValueError("Expected west,south,east,north")
        return self


def query(db, f, full=False):
    where, params = [], []

    def add(sql, *values):
        where.append(sql)
        params.extend(values)

    if not f.list_id:
        add("id IN (SELECT id FROM territory_sites WHERE market=?)", f.market)
    if f.specialty != "all":
        add("specialty=?", f.specialty)
    elif not f.list_id:
        add("specialty IN ('orthopedic','gastroenterology','cardiology')")
    if f.scope == "eligible" and not f.list_id and f.readiness != "EXCLUDED":
        add("eligible=1")
    for field, column in [("org", "org"), ("site", "id")]:
        if value := getattr(f, field):
            add(column + "=?", value)
    for k in ("fit", "confidence", "coverage", "observed"):
        add(k + " BETWEEN ? AND ?", getattr(f, "min_" + k), getattr(f, "max_" + k))
    if f.list_id:
        add("id IN (SELECT site_id FROM members WHERE list_id=?)", f.list_id)
    if f.mapped is not None:
        add("(status='MATCHED')=?", int(f.mapped))
    if f.bbox:
        w, s, e, n = map(float, f.bbox.split(","))
        add("lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?", w, e, s, n)
    if f.q.strip():
        tokens = re.findall(r"[^\W_]+", f.q)
        if tokens:
            add(
                "id IN (SELECT id FROM search WHERE search MATCH ?)",
                " AND ".join('"' + t + '"*' for t in tokens),
            )
        else:
            add("0")
    # Choose each site's representative specialty before filtering its queue.
    # Otherwise an eligible orthopedic office can also appear as excluded for GI.
    readiness = ""
    if f.readiness:
        readiness = " AND readiness=?"
        params.append(f.readiness)
    unit = "org" if f.view == "organizations" else "id"
    # In the rep queue, choose the most actionable eligible branch per group
    # and apply the same order before pagination or export.
    priority = ""
    order = f"{f.sort} {f.direction}"
    if f.sales == "recommended":
        priority = """CASE readiness WHEN 'VISIT_READY' THEN 1 WHEN 'CALL_FIRST' THEN 2
            WHEN 'RESEARCH_REQUIRED' THEN 3 WHEN 'HOLD' THEN 4 ELSE 5 END,"""
        order = priority + "fit DESC"
    sql = f"""WITH sites AS (SELECT *, row_number() OVER (PARTITION BY id
        ORDER BY eligible DESC,fit DESC,target_count DESC,observed DESC,specialty) AS representative
        FROM projection JOIN locality USING(id) WHERE {' AND '.join(where)}),
        ranked AS (SELECT *, row_number() OVER (PARTITION BY {unit}
        ORDER BY eligible DESC,{priority}fit DESC,target_count DESC,observed DESC,id,specialty) AS pos
        FROM sites WHERE representative=1 {readiness})
        SELECT * FROM ranked WHERE pos=1 ORDER BY {order},target_count DESC,observed DESC,id"""
    items = [dict(r) for r in db.execute(sql, params)]
    return dict(
        total=len(items),
        readiness_counts=Counter(r["readiness"] for r in items),
        mapped=sum(r["status"] == "MATCHED" for r in items),
        items=items if full else items[f.offset : f.offset + f.limit],
    )


def rankings(db, t, market=HOME):
    records = query(db, Filters(specialty=t, market=market), True)["items"]
    if market != HOME:
        seen = set()
        for r in sorted(
            records, key=lambda r: (-r["target_count"], -r["observed"], r["id"])
        ):
            r["baseline"] = None
            if r["org"] not in seen:
                seen.add(r["org"])
                r["baseline"] = len(seen)
    result = {}
    for method in ("baseline", "fit", "focused", "expansion"):
        winners = {}
        if method == "baseline":
            entries = sorted(
                [r for r in records if r["baseline"]], key=lambda r: r["baseline"]
            )
        else:
            entries = sorted(
                records,
                key=lambda r: (-r[method], -r["target_count"], -r["observed"], r["id"]),
            )
        for r in entries:
            winners.setdefault(r["org"], r)
        result[method] = list(winners.values())
    return result
