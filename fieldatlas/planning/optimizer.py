"""Directed road-time optimization. All internal times are seconds from local midnight."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from ..workspace.verification import Body
from ..workspace.queries import AnyTarget

Minute = Annotated[int, Field(ge=0, le=1440, strict=True)]
Point = tuple[
    Annotated[float, Field(ge=-90, le=90)], Annotated[float, Field(ge=-180, le=180)]
]
Window = tuple[Minute, Minute]


class Selection(Body):
    id: str = Field(min_length=1, max_length=200)
    specialty: AnyTarget | Literal["all"]


class Visit(Selection):
    duration: int = Field(20, ge=1, le=480)
    window: Window | None = None


class Day(Body):
    visits: list[Visit] = Field(min_length=1, max_length=11)
    origin: Point
    destination: Point
    hours: Window = (540, 1020)
    breaks: list[Window] = Field(default=[], max_length=6)
    maximum: int = Field(8, ge=1, le=11)
    mode: Literal["simulation", "confirmed"] = "simulation"
    attested: bool = False

    @model_validator(mode="after")
    def valid(self):
        if len(self.visits) > self.maximum:
            raise ValueError("Reduce the selection or raise maximum stops")
        if len(set(v.id for v in self.visits)) != len(self.visits):
            raise ValueError("Choose distinct locations")
        a, b = self.hours
        if a >= b:
            raise ValueError("Working hours must end later the same day")
        last = a
        for start, end in sorted(self.breaks):
            if not last <= start < end <= b:
                raise ValueError("Breaks must be separate and within working hours")
            last = end
        for visit in self.visits:
            if visit.window and not a <= visit.window[0] < visit.window[1] <= b:
                raise ValueError("Appointment windows must be within working hours")
        if self.mode == "confirmed" and (
            not self.attested or not all(v.window for v in self.visits)
        ):
            raise ValueError("Confirm appointments and enter every visit window")
        return self


def advance(t, duration, breaks):
    for a, b in breaks:
        if t < b and t + duration > a:
            t = b
    return t + duration


class Schedule:
    """Indices 0 and n+1 are anchors. All selected visits are mandatory."""

    def __init__(self, day, matrix):
        self.day = day
        self.n = len(day.visits)
        self.stops = tuple(range(1, self.n + 1))
        self.start, self.end = (t * 60 for t in day.hours)
        self.breaks = [(a * 60, b * 60) for a, b in sorted(day.breaks)]
        self.matrix = matrix

    def step(self, t, i, j):
        drive = self.matrix[i][j][0]
        arrival = advance(t, drive, self.breaks)
        if j == self.n + 1:
            return arrival, arrival, arrival, self.end
        v = self.day.visits[j - 1]
        lo, hi = v.window or self.day.hours
        finish = advance(max(arrival, lo * 60), v.duration * 60, self.breaks)
        return arrival, finish - v.duration * 60, finish, hi * 60

    def evaluate(self, order):
        i = 0
        t = self.start
        drive = km = 0
        reason = None
        stops = []
        for j in (*order, self.n + 1):
            seconds, distance = self.matrix[i][j]
            drive += seconds
            km += distance
            arrival, start, t, deadline = self.step(t, i, j)
            if t > deadline and not reason:
                reason = (
                    "Outside work hours"
                    if deadline == self.end
                    else "Missed window at stop " + str(len(stops) + 1)
                )
            if j <= self.n:
                stops.append(
                    dict(
                        id=self.day.visits[j - 1].id,
                        arrival=arrival,
                        start=start,
                        finish=t,
                        drive=seconds,
                    )
                )
            i = j
        return dict(
            feasible=not reason,
            reason=reason,
            stops=stops,
            finish=t,
            drive=drive,
            km=round(km, 3),
        )

    def optimize(self):
        # For identical subsets and last stop, keep all non-dominated
        # (driving, finish) labels. Waiting can make either dimension binding.
        layer = {(0, 0): [(0, self.start, ())]}
        for _ in self.stops:
            following = {}
            for (mask, i), labels in layer.items():
                for j in self.stops:
                    bit = 1 << (j - 1)
                    if mask & bit:
                        continue
                    for cost, t, path in labels:
                        _, _, finish, deadline = self.step(t, i, j)
                        if finish > deadline:
                            continue
                        drive = cost + self.matrix[i][j][0]
                        bucket = following.setdefault((mask | bit, j), [])
                        if any(a <= drive and b <= finish for a, b, _ in bucket):
                            continue
                        bucket[:] = [v for v in bucket if v[0] < drive or v[1] < finish]
                        bucket.append((drive, finish, path + (j,)))
            layer = following
        best = None
        for (_, i), labels in layer.items():
            for cost, t, path in labels:
                finish = self.step(t, i, self.n + 1)[0]
                choice = (cost + self.matrix[i][-1][0], finish, path)
                if finish <= self.end and (best is None or choice < best):
                    best = choice
        return (
            self.evaluate(best[2])
            if best
            else dict(
                feasible=False,
                reason="No feasible order. Adjust hours, windows, breaks or selection.",
                stops=[],
            )
        )

    def compare(self, sites):
        commercial = sorted(
            self.stops, key=lambda j: (-sites[j - 1]["fit"], sites[j - 1]["id"])
        )
        nearest = []
        todo = set(self.stops)
        i = 0
        while todo:
            i = min(todo, key=lambda j: (self.matrix[i][j][0], sites[j - 1]["id"]))
            nearest.append(i)
            todo.remove(i)
        return dict(
            commercial=self.evaluate(commercial),
            nearest=self.evaluate(nearest),
            optimized=self.optimize(),
        )
