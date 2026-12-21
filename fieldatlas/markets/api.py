"""Market exploration reads only national metrics. Census lookup needs explicit site selection."""
from typing import Literal
from fastapi import APIRouter, Query
from pydantic import Field, StrictBool
from ..workspace.verification import Body, WS, check
from ..workspace.queries import Target
from .catalog import KINDS
from .expansion import Expansion, allocate, reconcile
from .territory import locate

router = APIRouter(prefix="/api/v1/markets")


def catalog(ws):
    check(ws.catalog, "Run make markets to build the national index", 503)
    return ws.catalog


@router.get("/search")
def search(ws: WS, q: str = Query("", max_length=160), kind: str | None = None):
    check(not kind or kind in KINDS, "Unknown geography", 422)
    return catalog(ws).search(q, kind)


@router.get("/boundaries")
def boundaries(ws: WS):
    return catalog(ws).shapes


@router.get("")
def markets(
    ws: WS,
    kind: str = "city",
    specialty: Target | Literal["all"] = "all",
    scenario: str = "balanced",
    state: str | None = None,
    key: list[str] = Query(default=[], max_length=12),
    limit: int = Query(50, ge=1, le=250),
):
    c = catalog(ws)
    check(
        kind in KINDS and scenario in c.conf["weights"],
        "Invalid geography or scenario",
        422,
    )
    check(
        all(k.startswith(kind + ":") for k in key),
        "Compare only the same geographic level",
        422,
    )
    return c.rank(kind, specialty, scenario, state, key, limit)


class Selection(Body):
    market: str = Field(max_length=160)
    ids: list[str] = Field(min_length=1, max_length=100)
    confirm: StrictBool


@router.post("/geocode")
def geocode(ws: WS, selection: Selection):
    check(selection.confirm, "Confirm selected Census lookup", 422)
    return locate(ws, selection.market, selection.ids)


@router.post("/expansion")
def expansion(ws: WS, plan: Expansion):
    return allocate(catalog(ws), plan)


@router.get("/houston")
def houston(ws: WS):
    return reconcile(catalog(ws))
