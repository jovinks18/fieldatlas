"""Standalone Valhalla worker. Uses only local tiles in a dedicated environment."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import valhalla

ROOT = Path(__file__).resolve().parents[2] / "data/roads"


def config(graph):
    return valhalla.get_config(tile_extract="", tile_dir=str(ROOT / graph))


def build():
    files = sorted(ROOT.glob("*.osm.pbf"))
    if not files:
        sys.exit("Supply OpenStreetMap .osm.pbf extracts under data/roads")
    hashes = {}
    for file in files:
        with file.open("rb") as f:
            hashes[file.name] = hashlib.file_digest(f, "sha256").hexdigest()
    meta = dict(engine=valhalla.__version__, sources=hashes)
    graph = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()[:24]
    tiles = ROOT / graph
    tiles.mkdir(exist_ok=True)
    cfg = config(graph)
    cfg["logging"]["type"] = "std_out"
    cfg["mjolnir"]["concurrency"] = 3
    path = ROOT / "config.json"
    path.write_text(json.dumps(cfg))
    subprocess.run(
        [
            valhalla.PYVALHALLA_DIR / "bin/valhalla_build_tiles",
            "-c",
            path,
            "-j",
            "3",
            *files,
        ],
        check=True,
        cwd=ROOT,
    )
    tmp = ROOT / "manifest.tmp"
    tmp.write_text(json.dumps(dict(meta, graph=graph), indent=2))
    tmp.replace(ROOT / "manifest.json")


def decode(shape):
    """Valhalla polyline6 deltas are latitude-first. GeoJSON uses longitude first."""
    coords = []
    pos = [0, 0]
    chars = iter(shape)
    for first in chars:
        for axis in (0, 1):
            char = first if axis == 0 else next(chars)
            value = shift = 0
            while True:
                chunk = ord(char) - 63
                value |= (chunk & 31) << shift
                if chunk < 32:
                    break
                char = next(chars)
                shift += 5
            pos[axis] += (value >> 1) ^ -(value & 1)
        coords.append([pos[1] / 1e6, pos[0] / 1e6])
    return coords


def run(graph, mode, points):
    actor = valhalla.Actor(config(graph))
    options = dict(costing="auto", units="kilometers")
    places = [dict(lat=lat, lon=lon, search_cutoff=350) for lat, lon in points]
    if mode == "matrix":
        rows = actor.matrix(
            dict(options, sources=places, targets=places, verbose=True)
        )["sources_to_targets"]
        return [[[x["time"], x["distance"]] for x in row] for row in rows]
    lines = []
    for a, b in zip(places, places[1:]):
        if a == b:
            lines.append([[a["lon"], a["lat"]]] * 2)
            continue
        trip = actor.route(
            dict(
                options,
                locations=[a, b],
                shape_format="polyline6",
                directions_type="none",
            )
        )["trip"]
        lines.append(decode(trip["legs"][0]["shape"]))
    return lines


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        print(json.dumps(run(sys.argv[1], sys.argv[2], json.load(sys.stdin))))
