"""Pinned 2020-vintage Census relationships, CBSA delineation and projected state topology."""
import csv
import json
import os
from collections import defaultdict
from urllib.request import urlopen
from pathlib import Path
import xlrd
from ..source import checksum

BASE = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_"
FILES = {
    "county20.txt": (
        BASE + "county20_natl.txt",
        "3ed41278d637dc249e0323306f68be8a6c234e3090f4de88ef328dee71aeaaaf",
    ),
    "place20.txt": (
        BASE + "place20_natl.txt",
        "698a5dad71ed419411677d0ffd8ecd9331067f59c472cdd239b92c12f698285d",
    ),
    "metros.xls": (
        "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2020/delineation-files/list1_2020.xls",
        "95b389487efcd818d71ba2a992e1edd43af93228e70c2a9634fd152acb345409",
    ),
    "states.json": (
        "https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/states-albers-10m.json",
        "6e7bb086a3c791490361968a3094f377f7726c5d0c4900fec03cc42db2305a3d",
    ),
}
FIPS = dict(
    x.split(":")
    for x in """01:AL 02:AK 04:AZ 05:AR 06:CA 08:CO 09:CT 10:DE 11:DC 12:FL 13:GA 15:HI
16:ID 17:IL 18:IN 19:IA 20:KS 21:KY 22:LA 23:ME 24:MD 25:MA 26:MI 27:MN 28:MS 29:MO 30:MT 31:NE
32:NV 33:NH 34:NJ 35:NM 36:NY 37:NC 38:ND 39:OH 40:OK 41:OR 42:PA 44:RI 45:SC 46:SD 47:TN 48:TX
49:UT 50:VT 51:VA 53:WA 54:WV 55:WI 56:WY 60:AS 66:GU 69:MP 72:PR 78:VI""".split()
)
NYC = {
    "36005": "Bronx",
    "36047": "Brooklyn",
    "36061": "Manhattan",
    "36081": "Queens",
    "36085": "Staten Island",
}
MI = 2589988.110336


def files(root, fetch=False):
    root.mkdir(exist_ok=True, parents=True)
    for name, (url, sha) in FILES.items():
        path = root / name
        if fetch and not path.exists():
            with urlopen(url, timeout=60) as r:
                body = r.read(30 * 1024**2)
            temp = path.with_suffix(".partial")
            temp.write_bytes(body)
            if checksum(temp) != sha:
                raise ValueError("New geography vintage requires review: " + name)
            os.replace(temp, path)
        if not path.exists() or checksum(path) != sha:
            raise ValueError("Missing or changed geography file: " + name)


def shapes(root):
    # us-atlas states-albers-10m already contains inset Alaska and Hawaii.
    topo = json.loads((root / "states.json").read_text())
    arcs = []
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    for arc in topo["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x += dx
            y += dy
            points.append(f"{x*sx+tx:.1f},{y*sy+ty:.1f}")
        arcs.append(points)
    for g in topo["objects"]["states"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        path = ""
        for poly in polys:
            for ring in poly:
                points = []
                for i in ring:
                    edge = arcs[i] if i >= 0 else arcs[~i][::-1]
                    points.extend(edge[1:] if points else edge)
                path += "M" + "L".join(points) + "Z"
        yield FIPS[g["id"]], g["properties"]["name"], path


def relationships(root, kind):
    # Include the unincorporated remainder as a candidate. Break exact ties by GEOID.
    areas = {}
    winners = {}
    with (root / (kind.lower() + "20.txt")).open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter="|"):
            code = row["GEOID_" + kind + "_20"]
            z = row["GEOID_ZCTA5_20"]
            if code:
                areas[code] = (
                    row["NAMELSAD_" + kind + "_20"],
                    int(row["AREALAND_" + kind + "_20"]) / MI,
                )
            if z and int(row["AREALAND_PART"]) > 0:
                item = (
                    -int(row["AREALAND_PART"]),
                    code,
                    int(row["AREALAND_ZCTA5_20"]) / MI,
                )
                winners[z] = min(winners.get(z, item), item)
    return areas, winners


def tables(db, root):
    files(root)
    states = list(shapes(root))
    names = {k: v for k, v, _ in states} | {
        "GU": "Guam",
        "PR": "Puerto Rico",
        "VI": "US Virgin Islands",
        "MP": "Northern Mariana Islands",
        "AS": "American Samoa",
    }
    db.execute(
        "create or replace table boundaries(state varchar,label varchar,path varchar)"
    )
    db.executemany("insert into boundaries values (?,?,?)", states)
    counties, zc = relationships(root, "COUNTY")
    places, zp = relationships(root, "PLACE")
    sheet = xlrd.open_workbook(str(root / "metros.xls")).sheet_by_index(0)
    metro = {}
    labels = {}
    land = defaultdict(float)
    for i in range(3, sheet.nrows):
        r = sheet.row_values(i)
        if r[4] == "Metropolitan Statistical Area":
            metro[r[9] + r[10]] = r[0]
            labels[r[0]] = r[3]
    for code, (_, area) in counties.items():
        land["state:" + FIPS[code[:2]]] += area
        if code in metro:
            land["metro:" + metro[code]] += area
    # A city area is the union of whole ZCTAs whose largest land overlap is the place.
    for _, place, area in zp.values():
        if place:
            land["city:" + place] += area
    markets = {}

    def add(key, label, state, area, aliases=""):
        markets[key] = (key, key.split(":")[0], label, state, area or None, aliases)

    for state, name in names.items():
        add("state:" + state, name, state, land["state:" + state], state)
    for code, (name, area) in counties.items():
        state = FIPS[code[:2]]
        label = (
            (NYC[code] + " · " + name)
            if code in NYC and not name.startswith(NYC[code])
            else name
        )
        add("county:" + code, label + ", " + state, state, area, NYC.get(code, ""))
    for code, name in labels.items():
        add("metro:" + code, name, None, land["metro:" + code])
    for code, (name, _) in places.items():
        state = FIPS[code[:2]]
        name = name.removesuffix(" city").removesuffix(" town").removesuffix(" village")
        add(
            "city:" + code,
            name + ", " + state,
            state,
            land["city:" + code],
            "NYC New York City five boroughs" if code == "3651000" else "",
        )
    cross = []
    for z, (_, county, area) in zc.items():
        place = zp.get(z, (None, ""))[1]
        add("zip:" + z, z, None, area)
        cross.append(
            (
                z,
                FIPS.get(county[:2]),
                county,
                metro.get(county),
                FIPS.get(place[:2]),
                place or None,
            )
        )
    db.execute(
        "create or replace table crosswalk(zip varchar,cs varchar,county varchar,metro varchar,ps varchar,place varchar)"
    )
    db.execute(
        "create or replace table geography(key varchar,kind varchar,label varchar,state varchar,area double,aliases varchar)"
    )
    # Load lookup rows in bulk.
    from ..intelligence.store import copy_rows

    copy_rows(db, "crosswalk", cross)
    copy_rows(db, "geography", markets.values())


if __name__ == "__main__":
    files(Path(os.getenv("FIELDATLAS_DATA", "data")) / "geography", True)
