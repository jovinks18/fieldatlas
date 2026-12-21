"""Read-only planning endpoints. Always resolve eligibility and readiness on the server."""
from contextlib import closing
from typing import Annotated
from fastapi import APIRouter, Body, HTTPException
from ..workspace.verification import WS, check
from .optimizer import Schedule, Selection, Day
from .provider import Roads, RoadError

router = APIRouter(prefix="/api/v1/planning")


def resolve(ws, selection):
    sites = []
    with closing(ws.open()) as db:
        db.execute("BEGIN")
        for visit in selection:
            row = db.execute(
                """select * from projection join locality using(id)
            where id=? and (?='all' or specialty=?)
            order by eligible desc,fit desc,target_count desc,observed desc,specialty limit 1""",
                [visit.id, visit.specialty, visit.specialty],
            ).fetchone()
            check(
                row,
                "A selected location is no longer available. Clear the day and reselect.",
                422,
            )
            sites.append(dict(row))
    return sites


@router.post("/sites")
def selected(
    ws: WS, selection: Annotated[list[Selection], Body(min_length=1, max_length=11)]
):
    return resolve(ws, selection)


def check_sites(sites, mode):
    for s in sites:
        check(
            s["eligible"] and s["readiness"] != "EXCLUDED",
            "Remove excluded locations before routing.",
            422,
        )
        check(
            s["status"] == "MATCHED" and s["lat"] is not None and s["lon"] is not None,
            "Each stop needs a matched location. Use Geocode selected in Territory.",
            422,
        )
        check(
            mode == "simulation" or s["readiness"] == "VISIT_READY",
            "Confirmed visits require current Visit ready status at every stop.",
            409,
        )


@router.post("/route")
def route(ws: WS, day: Day):
    sites = resolve(ws, day.visits)
    check_sites(sites, day.mode)
    coords = {s["id"]: (s["lat"], s["lon"]) for s in sites}
    try:
        provider = Roads()
        matrix = provider.request(
            "matrix", [day.origin, *coords.values(), day.destination]
        )
        result = Schedule(day, matrix).compare(sites)
        best = result["optimized"]
        check(best["feasible"], best["reason"], 422)
        path = [day.origin, *[coords[s["id"]] for s in best["stops"]], day.destination]
        lines = provider.request("geometry", path)
    except RoadError as e:
        raise HTTPException(422, str(e)) from e
    check_sites(resolve(ws, day.visits), day.mode)
    return dict(
        mode=day.mode,
        sites=sites,
        methods=result,
        path=path,
        lines=lines,
        source=provider.meta,
    )
