"""Local road provider. Never substitute a straight-line estimate for missing roads."""
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import subprocess
from threading import BoundedSemaphore

ROOT = Path(__file__).resolve().parents[2] / "data"
LIMIT = BoundedSemaphore(2)


class RoadError(ValueError):
    pass


def validate(matrix, n):
    if len(matrix) != n or any(len(row) != n for row in matrix):
        raise RoadError("Incomplete driving matrix")
    for row in matrix:
        for pair in row:
            if len(pair) != 2 or not all(
                isinstance(x, (int, float)) and math.isfinite(x) and x >= 0
                for x in pair
            ):
                raise RoadError("Disconnected stops or missing road coverage")
            pair[0] = math.ceil(pair[0])
    return matrix


class Roads:
    def __init__(self, root=ROOT):
        self.folder = root / "roads"
        self.exe = root / "road-env/bin/python"
        if not self.exe.exists() or not (self.folder / "manifest.json").exists():
            raise RoadError("Install local road extracts and run make roads first")
        self.meta = json.loads((self.folder / "manifest.json").read_text())

    def request(self, mode, points):
        payload = json.dumps(points)
        graph = self.meta["graph"]
        worker = Path(__file__).with_name("roads.py")
        key = hashlib.sha256(
            worker.read_bytes() + (graph + mode + payload).encode()
        ).hexdigest()
        with LIMIT, closing(
            sqlite3.connect(self.folder / "cache.sqlite", timeout=10)
        ) as db:
            db.execute(
                "create table if not exists responses (key text primary key, payload text)"
            )
            row = db.execute(
                "select payload from responses where key=?", [key]
            ).fetchone()
            if row:
                return json.loads(row[0])
            try:
                result = subprocess.run(
                    [self.exe, worker, graph, mode],
                    input=payload,
                    capture_output=True,
                    text=True,
                    timeout=50,
                    check=True,
                )
                data = json.loads(result.stdout.strip().splitlines()[-1])
                if mode == "matrix":
                    validate(data, len(points))
                elif len(data) != len(points) - 1 or any(
                    len(line) < 2 for line in data
                ):
                    raise RoadError("Incomplete road geometry")
            except (
                OSError,
                subprocess.SubprocessError,
                IndexError,
                json.JSONDecodeError,
            ) as e:
                raise RoadError(
                    "Local routing failed. Check road coverage, endpoints and access to drivable roads within 350 m."
                ) from e
            db.execute(
                "insert or ignore into responses values(?,?)", [key, json.dumps(data)]
            )
            db.commit()
            return data
