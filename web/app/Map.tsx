import maplibregl, { Map as GLMap, LngLatBounds, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import {
  ChevronRight,
  Maximize,
  MapPin,
  Minus,
  Plus,
  Square,
  SquareCheck,
} from "lucide-react";
import { Site, nice, statuses, Status } from "./core";

type Props = {
  rows: Site[];
  hover: string;
  highlight: (id: string) => void;
  active: string;
  focus: (id: string) => void;
  select: (id: string) => void;
  selected: Set<string>;
  open: (s: Site) => void;
  onFailure: () => void;
};
const point = (r: Site): [number, number] => [r.lon!, r.lat!];
function fit(map: GLMap, rows: Site[]) {
  if (!rows.length) return;
  const bounds = new LngLatBounds();
  rows.forEach((r) => bounds.extend(point(r)));
  map.fitBounds(bounds, {
    padding: { top: 72, bottom: 74, left: 48, right: 64 },
    duration: 0,
    maxZoom: 14,
  });
}
export default function TerritoryMap(props: Props) {
  const element = useRef<HTMLDivElement>(null),
    map = useRef<GLMap | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const [ready, setReady] = useState(false),
    [count, setCount] = useState(0);
  const [overlap, setOverlap] = useState<Site[]>([]);
  const markers = useRef<
    { marker: Marker; button: HTMLButtonElement; sites: Site[] }[]
  >([]);
  const active = props.rows.find((r) => r.id === props.active);
  useEffect(() => {
    let m: GLMap;
    try {
      m = new GLMap({
        container: element.current!,
        style:
          process.env.NEXT_PUBLIC_MAP_STYLE ||
          "https://tiles.openfreemap.org/styles/positron",
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
        renderWorldCopies: false,
        maxZoom: 18,
        center: point(latest.current.rows[0]),
        zoom: 10,
      });
    } catch {
      latest.current.onFailure();
      return;
    }
    map.current = m;
    m.addControl(
      new maplibregl.AttributionControl({ compact: false }),
      "bottom-left",
    );
    let loaded = false,
      tileFailures = 0,
      tilesReady = false;
    const fail = setTimeout(() => {
      if (!loaded) latest.current.onFailure();
    }, 16000);
    m.on("load", () => {
      loaded = true;
      clearTimeout(fail);
      setReady(true);
    });
    m.on("sourcedata", (e) => {
      if (e.sourceId === "openmaptiles" && e.tile && e.tile.state === "loaded")
        tilesReady = true;
    });
    m.on("error", (e) => {
      if ("tile" in e) tileFailures++;
      if ((!tilesReady && tileFailures >= 3) || (!loaded && !("tile" in e)))
        latest.current.onFailure();
    });
    m.on("click", () => {
      setOverlap([]);
      latest.current.focus("");
    });
    const observer = new ResizeObserver(() => m.resize());
    observer.observe(element.current!);
    return () => {
      clearTimeout(fail);
      observer.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    setOverlap([]);
    const redraw = () => {
      markers.current.forEach((x) => x.marker.remove());
      const clusters: { x: number; y: number; sites: Site[] }[] = [];
      for (const s of props.rows) {
        const { x, y } = m.project(point(s));
        const found = clusters.find(
          (p) => (p.x - x) ** 2 + (p.y - y) ** 2 < 40 ** 2,
        );
        if (found) found.sites.push(s);
        else clusters.push({ x, y, sites: [s] });
      }
      markers.current = clusters.map(({ sites }) => {
        const first = sites[0],
          multi = sites.length > 1;
        const button = document.createElement("button");
        button.className = "marker " + (multi ? "cluster" : first.readiness);
        button.title = multi ? sites.length + " locations" : nice(first.name);
        button.setAttribute("aria-label", button.title);
        button.textContent = multi ? String(sites.length) : "";
        button.onmouseenter = () => latest.current.highlight(first.id);
        button.onmouseleave = () => latest.current.highlight("");
        button.onclick = (e) => {
          e.stopPropagation();
          if (multi) {
            const unique = new Set(sites.map((s) => point(s).join(",")));
            if (unique.size > 1 && m.getZoom() < 16) {
              fit(m, sites);
            }
            latest.current.focus("");
            setOverlap(sites);
          } else {
            setOverlap([]);
            latest.current.focus(first.id);
          }
        };
        return {
          sites,
          button,
          marker: new Marker({ element: button })
            .setLngLat(point(first))
            .addTo(m),
        };
      });
      setCount((c) => c + 1);
    };
    fit(m, props.rows);
    redraw();
    m.on("moveend", redraw);
    return () => {
      m.off("moveend", redraw);
    };
  }, [ready, props.rows]);
  useEffect(() => {
    for (const { button, sites } of markers.current) {
      button.classList.toggle(
        "highlight",
        sites.some((r) => r.id === props.hover || r.id === props.active),
      );
      button.classList.toggle(
        "selected",
        sites.some((r) => props.selected.has(r.id)),
      );
    }
  }, [props.hover, props.active, props.selected, count]);
  useEffect(() => {
    if (active && ready) {
      setOverlap([]);
      const m = map.current!;
      if (!m.getBounds().contains(point(active))) m.panTo(point(active));
    }
  }, [active, ready]);
  const shown = active ? [active] : overlap;
  const hover = props.rows.find((s) => s.id === props.hover);
  return (
    <div className="mapwrap">
      <div ref={element} className="mapcanvas" data-testid="map" />
      {!ready && <div className="loadingmap">Loading street map…</div>}
      <div className="mapcount">
        <MapPin />
        {props.rows.length} mapped
      </div>
      <div className="maptools">
        <button
          aria-label="Fit to results"
          title="Fit to results"
          onClick={() => fit(map.current!, props.rows)}
        >
          <Maximize />
        </button>
        <button aria-label="Zoom in" onClick={() => map.current?.zoomIn()}>
          <Plus />
        </button>
        <button aria-label="Zoom out" onClick={() => map.current?.zoomOut()}>
          <Minus />
        </button>
      </div>
      {hover && !shown.length && (
        <div className="hovername">
          {nice(hover.name)} · {statuses[hover.readiness]}
        </div>
      )}
      {shown.length > 0 && (
        <div className="mapinfo">
          <button
            className="mapclose"
            aria-label="Close map selection"
            onClick={() => {
              props.focus("");
              setOverlap([]);
            }}
          >
            ×
          </button>
          {shown.length > 1 && <b>{shown.length} nearby locations</b>}
          {shown.map((r) => (
            <div
              key={r.id}
              className="rowline"
              onMouseEnter={() => props.highlight(r.id)}
              onMouseLeave={() => props.highlight("")}
            >
              <button
                aria-label={"Select on map " + nice(r.name)}
                onClick={() => props.select(r.id)}
              >
                {props.selected.has(r.id) ? <SquareCheck /> : <Square />}
              </button>
              <button className="mapopen" onClick={() => props.open(r)}>
                <b>{nice(r.name)}</b>
                <small>{nice(r.address)}</small>
                <Status value={r.readiness} />
              </button>
              <button aria-label="View location" onClick={() => props.open(r)}>
                <ChevronRight />
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="legend">
        <span className="status location">
          <i />
          Location
        </span>
        <span className="status CALL_FIRST">
          <i />
          Call first
        </span>
        <span className="status HOLD">
          <i />
          Hold
        </span>
        <span className="clusterkey">#</span>Cluster
      </div>
    </div>
  );
}
