"use client";
import { useRef, useState, useEffect, FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  CalendarDays,
  ExternalLink,
  X,
  Route,
  TriangleAlert,
} from "lucide-react";
import {
  api,
  Info,
  Site,
  Start,
  Status,
  nice,
  ErrorLine,
  specialties,
} from "./core";
import maplibregl from "maplibre-gl";

import { picks, storage } from "./daySelection";
type Point = [number, number];
type Stop = {
  id: string;
  arrival: number;
  start: number;
  finish: number;
  drive: number;
};
type Method = {
  drive: number;
  km: number;
  finish: number;
  feasible: boolean;
  reason: string;
  stops: Stop[];
};
type Itinerary = {
  sites: Site[];
  mode: string;
  methods: Record<string, Method>;
  path: Point[];
  lines: Point[][];
  source: { engine: string };
};
const clock = (seconds: number) =>
  seconds === 86400
    ? "24:00"
    : new Date(Math.ceil(seconds / 60) * 60000).toISOString().slice(11, 16);
const minutes = (seconds: number) => Math.round(seconds / 60) + " min";
const miles = (km: number) => (km / 1.609344).toFixed(1) + " mi";
const directions = (a: Point, b: Point) => (
  <a
    target="_blank"
    rel="noreferrer"
    href={
      "https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=" +
      a.join(",") +
      "&destination=" +
      b.join(",")
    }
  >
    Directions
    <ExternalLink />
  </a>
);

function RoadMap({
  result,
  select,
}: {
  result: Itinerary;
  select: (n: number) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const [error, fail] = useState(false);
  useEffect(() => {
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: el.current!,
        style:
          process.env.NEXT_PUBLIC_MAP_STYLE ||
          "https://tiles.openfreemap.org/styles/positron",
        dragRotate: false,
        renderWorldCopies: false,
      });
    } catch {
      fail(true);
      return;
    }
    const bounds = new maplibregl.LngLatBounds();
    result.lines.flat().forEach((p) => bounds.extend(p));
    result.path.forEach(([lat, lon]) => bounds.extend([lon, lat]));
    map.fitBounds(bounds, { padding: 50, maxZoom: 14, duration: 0 });
    const pins: maplibregl.Marker[] = [];
    let lastStop = 0;
    function drawPins() {
      pins.splice(0).forEach((p) => p.remove());
      const groups: { point: maplibregl.Point; indices: number[] }[] = [];
      result.path.forEach(([lat, lon], i) => {
        const point = map.project([lon, lat]);
        const nearby = groups.find((g) => g.point.dist(point) < 42);
        if (nearby) nearby.indices.push(i);
        else groups.push({ point, indices: [i] });
      });
      groups.forEach(({ indices }) => {
        const [lat, lon] = result.path[indices[0]];
        const pin = document.createElement("button");
        pin.className = "dayPin";
        pin.textContent = indices
          .map((i) => (i === 0 ? "A" : i === result.path.length - 1 ? "B" : i))
          .join("·");
        pin.title = "Route " + pin.textContent;
        const stops = indices.filter(
          (i) => i > 0 && i < result.path.length - 1,
        );
        pin.onclick = () => {
          if (stops.length) {
            lastStop = stops.find((i) => i > lastStop) ?? stops[0];
            select(lastStop);
          }
          map.easeTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), 14) });
        };
        pins.push(
          new maplibregl.Marker({ element: pin })
            .setLngLat([lon, lat])
            .addTo(map),
        );
      });
    }
    drawPins();
    map.on("moveend", drawPins);
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }));
    const timer = setTimeout(() => fail(true), 16000);
    map.once("load", () => {
      clearTimeout(timer);
      fail(false);
      map.addSource("drive", {
        type: "geojson",
        data: { type: "MultiLineString", coordinates: result.lines },
      });
      for (const [id, color, width] of [
        ["border", "#ffffff", 8],
        ["line", "#205cd5", 4.5],
      ] as const)
        map.addLayer({
          id,
          type: "line",
          source: "drive",
          paint: { "line-color": color, "line-width": width },
          layout: { "line-join": "round", "line-cap": "round" },
        });
    });
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(el.current!);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
      map.off("moveend", drawPins);
      map.remove();
    };
  }, [result, select]);
  return (
    <>
      <div className="dayMap" ref={el} />
      {error && (
        <p>
          Map unavailable. The schedule and external directions are still
          available.
        </p>
      )}
    </>
  );
}

function RouteResult({
  result,
  open,
  edit,
  breaks,
  hours,
}: {
  result: Itinerary;
  open: (s: Site) => void;
  edit: () => void;
  breaks: string[];
  hours: string;
}) {
  const [active, select] = useState(0);
  const best = result.methods.optimized;
  useEffect(() => {
    if (active)
      document
        .getElementById("visit-" + active)
        ?.scrollIntoView({ block: "nearest" });
  }, [active]);
  return (
    <>
      <div className="perfHeading">
        <div>
          <h1>
            {result.mode === "simulation"
              ? "Simulated itinerary"
              : "Confirmed appointments"}
          </h1>
          <p>
            {[hours, ...breaks.map((v) => "Break " + v), "Local time"].join(
              " · ",
            )}
          </p>
        </div>
        <button className="outline" onClick={edit}>
          Edit plan
        </button>
      </div>
      <dl className="perfCards">
        {[
          ["Stops", best.stops.length],
          ["Driving", minutes(best.drive)],
          ["Distance", miles(best.km)],
          ["Finish", clock(best.finish)],
        ].map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="perfWarn">
        <CalendarDays />
        <p>
          {result.mode === "simulation" ? (
            <>
              <b>Planning only.</b> No visits are confirmed.
            </>
          ) : (
            <>
              <b>You confirmed these windows.</b> Recheck readiness before you
              leave.
            </>
          )}
        </p>
      </div>
      <div className="itinerary">
        <div>
          <section className="perfBox">
            <div className="perfTitle">
              <h2>Route</h2>
            </div>
            <RoadMap result={result} select={select} />
            <small>
              A start · B end · Valhalla {result.source.engine} ·{" "}
              <a
                href="https://www.openstreetmap.org/copyright"
                target="_blank"
                rel="noreferrer"
              >
                © OpenStreetMap contributors · ODbL
              </a>
            </small>
          </section>
          <section className="perfBox">
            <div className="perfTitle">
              <h2>Other orders</h2>
              <Info about="these driving times">
                The same stops in a different order. Static road speeds, without
                parking or live traffic. The optimized order drives the least
                within your constraints.
              </Info>
            </div>
            <div className="tablewrap">
              <table className="perfTable">
                <thead>
                  <tr>
                    <th scope="col">Order</th>
                    <th scope="col">Driving</th>
                    <th scope="col">Distance</th>
                    <th scope="col">Finish</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries({
                    optimized: "Optimized",
                    nearest: "Nearest first",
                    commercial: "Best fit first",
                  }).map(([k, v]) => {
                    const r = result.methods[k];
                    return (
                      <tr key={k} className={k === "optimized" ? "on" : ""}>
                        <th scope="row">{v}</th>
                        <td>{minutes(r.drive)}</td>
                        <td>{miles(r.km)}</td>
                        <td>{r.feasible ? clock(r.finish) : r.reason}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
        <section className="perfBox daySchedule">
          <div className="perfTitle">
            <h2>Schedule</h2>
          </div>
          {best.stops.map((v, i) => {
            const s = result.sites.find((r) => r.id === v.id)!;
            return (
              <div
                key={s.id}
                id={"visit-" + (i + 1)}
                className={"visit " + (active === i + 1 ? "selectedVisit" : "")}
              >
                <span className="stopNumber">{i + 1}</span>
                <div>
                  <div className="between">
                    <b>{clock(v.arrival)}</b>
                    <small>{minutes(v.drive)} drive</small>
                  </div>
                  <button className="dayName" onClick={() => open(s)}>
                    {nice(s.name)}
                  </button>
                  <p>{nice(s.address)}</p>
                  <p>
                    {clock(v.start)} – {clock(v.finish)} · {specialties[s.specialty]}
                  </p>
                  <div className="between">
                    <Status value={s.readiness} />
                    {directions(result.path[i], result.path[i + 1])}
                  </div>
                </div>
              </div>
            );
          })}
          <div className="visit">
            <span className="stopNumber">B</span>
            <div className="between">
              <b>{clock(best.finish)} finish</b>
              {directions(result.path.at(-2)!, result.path.at(-1)!)}
            </div>
          </div>
        </section>
      </div>
    </>
  );
}

function Endpoint({ name, sites }: { name: string; sites: Site[] }) {
  const [custom, set] = useState(false);
  return (
    <div>
      <label>
        {name} location
        <select name={name} onChange={(e) => set(e.target.value === "custom")}>
          {sites.map((s) => (
            <option key={s.id} value={[s.lat, s.lon].join(",")}>
              {nice(s.address)}
            </option>
          ))}
          <option value="custom">Custom coordinates</option>
        </select>
      </label>
      {custom && (
        <div className="pair">
          {["Latitude", "Longitude"].map((k) => (
            <input
              key={k}
              aria-label={name + " " + k}
              name={name + k}
              placeholder={k}
              type="number"
              step="any"
              required
            />
          ))}
        </div>
      )}
    </div>
  );
}
function Times({
  field,
  start,
  end,
  required = true,
}: {
  field: string;
  start?: string;
  end?: string;
  required?: boolean;
}) {
  return (
    <div className="pair">
      {[start, end].map((value, i) => (
        <input
          key={i}
          name={field + i}
          aria-label={field + (i ? " end" : " start")}
          type="time"
          required={required}
          defaultValue={value}
        />
      ))}
    </div>
  );
}

export default function Day({
  open,
  accounts,
}: {
  open: (s: Site) => void;
  accounts: () => void;
}) {
  const [entries, set] = useState(picks),
    [confirmed, confirm] = useState(false),
    [breaks, change] = useState<number[]>([0]);
  const [schedule, describe] = useState({ hours: "", breaks: [] as string[] });
  const selection = useQuery({
    queryKey: ["day", entries],
    queryFn: () => api<Site[]>("/planning/sites", "POST", entries),
    enabled: !!entries.length,
    retry: false,
  });
  const sites = selection.data || [];
  const route = useMutation({
    mutationFn: (data: unknown) =>
      api<Itinerary>("/planning/route", "POST", data),
  });
  function remove(id?: string) {
    const next = id ? entries.filter((v) => v.id !== id) : [];
    localStorage.setItem(storage, JSON.stringify(next));
    set(next);
    route.reset();
    confirm(false);
  }
  function plan(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const read = (key: string) => String(f.get(key) || "");
    const time = (s: string) => {
      const [h, m] = s.split(":").map(Number);
      return h * 60 + m;
    };
    const range = (k: string) => [time(read(k + 0)), time(read(k + 1))];
    const text = (k: string) => read(k + 0) + " – " + read(k + 1);
    const endpoint = (k: string) =>
      read(k) === "custom"
        ? [+read(k + "Latitude"), +read(k + "Longitude")]
        : read(k).split(",").map(Number);
    describe({
      hours: text("Hours"),
      breaks: breaks.map((v) => text("Break" + v)),
    });
    route.mutate({
      mode: confirmed ? "confirmed" : "simulation",
      attested: f.has("attested"),
      maximum: +read("maximum"),
      hours: range("Hours"),
      breaks: breaks.map((v) => range("Break" + v)),
      origin: endpoint("Start"),
      destination: endpoint("End"),
      visits: sites.map((s, i) => ({
        id: s.id,
        specialty: s.specialty,
        duration: +read("duration" + i),
        window:
          read("Window" + i + 0) || read("Window" + i + 1)
            ? range("Window" + i)
            : null,
      })),
    });
  }
  const blocked = sites.some(
    (v) => !v.eligible || v.status !== "MATCHED" || v.readiness === "EXCLUDED",
  );
  const ready = sites.every((v) => v.readiness === "VISIT_READY");
  return (
    <div className="explorer scroll perf planning">
      <div className="perfBody">
        {route.data && (
          <RouteResult
            result={route.data}
            edit={() => route.reset()}
            open={open}
            {...schedule}
          />
        )}
        <div hidden={!!route.data}>
          <div className="perfHeading">
            <div>
              <h1>
                {!entries.length
                  ? "Plan a field day"
                  : entries.length === 1
                    ? "1 stop to plan"
                    : entries.length + " stops to plan"}
              </h1>
            </div>
            {entries.length > 0 && (
              <div className="rowline">
                <button
                  className="outline"
                  disabled={route.isPending}
                  onClick={() => remove()}
                >
                  Clear day
                </button>
                <button className="outline" onClick={accounts}>
                  Add accounts
                </button>
                <button
                  form="dayPlan"
                  className="primary"
                  disabled={!sites.length || blocked || route.isPending}
                >
                  <Route />
                  {route.isPending
                    ? "Routing…"
                    : confirmed
                      ? "Plan confirmed visits"
                      : "Simulate route"}
                </button>
              </div>
            )}
          </div>
          <ErrorLine error={selection.error} />
          {!entries.length && (
            <Start
              icon={<Route />}
              title="No stops selected"
              action="Choose accounts"
              go={accounts}
            >
              Pick up to 11 locations and choose Add to My Day.
            </Start>
          )}
          {sites.length > 0 && (
            <form id="dayPlan" onSubmit={plan}>
              <fieldset className="planGrid" disabled={route.isPending}>
                <section className="perfBox setupPlan">
                  <div className="perfTitle">
                    <h2>Schedule</h2>
                    <Info about="the schedule">
                      Every stop is required. Confirmed appointments need Visit
                      ready at every stop and your own confirmation. A visit
                      window must hold the full visit; leave both times blank
                      for a flexible stop.
                    </Info>
                  </div>
                  <label>
                    Plan type
                    <select
                      value={confirmed ? "confirmed" : "simulation"}
                      onChange={(e) => confirm(e.target.value === "confirmed")}
                    >
                      <option value="simulation">Simulation</option>
                      <option disabled={!ready} value="confirmed">
                        Confirmed appointments
                      </option>
                    </select>
                  </label>
                  {!confirmed ? (
                    <p>Planning only. Nothing is confirmed.</p>
                  ) : (
                    <label className="check">
                      <input name="attested" type="checkbox" required />I have
                      confirmed these visits and windows.
                    </label>
                  )}
                  <Endpoint name="Start" sites={sites} />
                  <Endpoint name="End" sites={sites} />
                  <div>
                    Working hours · local
                    <Times field="Hours" start="08:30" end="17:30" />
                  </div>
                  {breaks.map((v) => (
                    <div key={v}>
                      <div className="between">
                        Break
                        <button
                          type="button"
                          aria-label="Remove break"
                          onClick={() => change(breaks.filter((n) => n !== v))}
                        >
                          <X />
                        </button>
                      </div>
                      <Times field={"Break" + v} start="12:00" end="12:30" />
                    </div>
                  ))}
                  {breaks.length < 6 && (
                    <button
                      type="button"
                      className="addMarket"
                      onClick={() =>
                        change([...breaks, Math.max(0, ...breaks) + 1])
                      }
                    >
                      + Add break
                    </button>
                  )}
                  <label>
                    Maximum stops
                    <input
                      type="number"
                      name="maximum"
                      min={1}
                      max={11}
                      defaultValue={Math.max(8, sites.length)}
                    />
                  </label>
                </section>
                <section className="perfBox">
                  <div className="perfTitle">
                    <h2>Stops</h2>
                  </div>
                  {blocked && (
                    <div className="perfWarn">
                      <TriangleAlert />
                      <p>
                        <b>Some stops cannot be routed.</b> Remove excluded or
                        unmapped ones, or geocode them in My Territory first.
                      </p>
                    </div>
                  )}
                  <ErrorLine error={route.error} />
                  {sites.map((s, i) => (
                    <div className="stopSetup" key={s.id}>
                      <div>
                        <b>{nice(s.name)}</b>
                        <p>{nice(s.address)}</p>
                        <Status value={s.readiness} />
                        {s.status !== "MATCHED" && " · Unmapped"}
                      </div>
                      <label>
                        Minutes
                        <input
                          name={"duration" + i}
                          type="number"
                          defaultValue={25}
                          min={1}
                          max={480}
                          required
                        />
                      </label>
                      <div>
                        Visit window
                        <Times field={"Window" + i} required={confirmed} />
                      </div>
                      <button
                        aria-label={"Remove " + s.address}
                        type="button"
                        onClick={() => remove(s.id)}
                      >
                        <X />
                      </button>
                    </div>
                  ))}
                </section>
              </fieldset>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
