"use client";
import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ChevronDown,
  MapPin,
  Search,
  Star,
  GitCompareArrows,
  X,
  ChevronRight,
} from "lucide-react";
import { api, Query, Dialog, ErrorLine, Info, labels, nice } from "./core";

export const home = "postal:TX:HOUSTON";
export const levels: Query = {
  city: "City area",
  state: "State",
  postal: "Postal city",
  zip: "ZIP",
  county: "County",
  metro: "Metro",
};
const plurals: Query = {
  city: "Cities",
  state: "States",
  metro: "Metros",
  county: "Counties",
  zip: "ZIPs",
  postal: "Postal cities",
};
const scenarios: Query = {
  balanced: "Balanced",
  concentrated: "Concentrated market entry",
  opportunity: "Maximum addressable opportunity",
  expansion: "Multi-location expansion",
};
export const metrics: Query = {
  volume: "Eligible sites",
  concentration: "High fit",
  compactness: "Sites / 100 mi²",
  expansion: "Multi-site",
  quality: "Completeness",
};
const notes: Query = {
  city: "Whole ZIP areas assigned to the Census place with the largest land overlap. Approximate city coverage, outside municipal limits in some cases.",
  county:
    "ZIP areas assigned by largest county land overlap. Density uses total county land.",
  metro:
    "March 2020 metropolitan areas from assigned counties. Cross-state markets include member counties across states.",
  postal:
    "City and state as reported by CMS. Postal names have no consistent land area, so scores are withheld.",
  state:
    "CMS state of the practice address. Density uses total Census land area.",
  zip: "CMS ZIP5 with 2020 Census ZCTA land where available. ZIP codes and ZCTAs can differ.",
};
export type Market = {
  key: string;
  label: string;
  state: string | null;
  kind: string;
  offices: number;
};
export type Ranked = Market & {
  area: number | null;
  score: number | null;
  eligible: number;
  orgs: number;
  high_count: number;
  multi: number;
  density: number | null;
  complete: number | null;
  rank: number | null;
  points: Record<string, number>;
};
type Ranking = {
  items: Ranked[];
  weights: Record<string, number>;
  high: number;
  prior: number;
  source: string;
  release: string;
};
export type Choose = (m: Market, page?: string) => void;
type Shape = { label: string; state: string; path: string };
export const fmt = (n: number | null | undefined, d = 0) =>
  n == null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: d });
export const label = (m: Market) =>
  m.kind === "postal" ? nice(m.label) : m.label;
export const pct = (n: number, total: number) =>
  total ? Math.round((100 * n) / total) + "%" : "—";

function stored(key: string): Market[] {
  try {
    return JSON.parse(localStorage.getItem("fieldatlas." + key) || "[]");
  } catch {
    return [];
  }
}
function save(key: string, rows: Market[]) {
  localStorage.setItem(
    "fieldatlas." + key,
    JSON.stringify(
      rows.map(({ key, label, state, kind, offices }) => ({
        key,
        label,
        state,
        kind,
        offices,
      })),
    ),
  );
}
export function remember(m: Market) {
  save(
    "recentMarkets",
    [m, ...stored("recentMarkets").filter((r) => r.key !== m.key)].slice(0, 8),
  );
  localStorage.setItem("fieldatlas.market", m.key);
}
function Favorite({ m }: { m: Market }) {
  const [saved, set] = useState(() =>
    stored("savedMarkets").some((r) => r.key === m.key),
  );
  return (
    <button
      title={saved ? "Unsave market" : "Save market"}
      aria-label={(saved ? "Unsave " : "Save ") + label(m)}
      onClick={() => {
        const others = stored("savedMarkets").filter((r) => r.key !== m.key);
        save("savedMarkets", saved ? others : [m, ...others]);
        set(!saved);
      }}
    >
      <Star
        color={saved ? "var(--amber)" : "currentColor"}
        fill={saved ? "var(--amber)" : "none"}
      />
    </button>
  );
}

export function MarketSelector({
  market,
  choose,
}: {
  market: string;
  choose: Choose;
}) {
  const [open, toggle] = useState(false);
  const current = useQuery({
    queryKey: ["market-label", market],
    enabled: !!market,
    queryFn: () =>
      api<Market[]>("/markets/search?q=" + encodeURIComponent(market)),
  });
  const item = current.data?.find((m) => m.key === market);
  return (
    <>
      <button
        className="market marketSelect"
        aria-label="Choose market"
        title={item ? label(item) : "Search markets"}
        onClick={() => {
          toggle(true);
        }}
      >
        <MapPin />
        <span>
          {item
            ? label(item) + " · " + levels[item.kind]
            : market === home
              ? "Houston, TX · Postal city"
              : "Search markets"}
        </span>
        <ChevronDown />
      </button>
      {open && (
        <MarketSearch
          close={() => toggle(false)}
          choose={(m) => {
            toggle(false);
            choose(m);
          }}
        />
      )}
    </>
  );
}
export function MarketSearch({
  initial = "",
  close,
  choose,
  kind,
}: {
  initial?: string;
  close: () => void;
  choose: Choose;
  kind?: string;
}) {
  const [q, type] = useState(initial),
    [filter, change] = useState(kind || "");
  const [term, set] = useState(q);
  useEffect(() => {
    const timer = setTimeout(() => set(q), 130);
    return () => clearTimeout(timer);
  }, [q]);
  const results = useQuery({
    queryKey: ["market-search", term, filter],
    queryFn: () =>
      api<Market[]>(
        "/markets/search?q=" +
          encodeURIComponent(term) +
          (filter ? "&kind=" + filter : ""),
      ),
  });
  const section = (title: string, rows: Market[]) =>
    rows.length ? (
      <div>
        <h3>{title}</h3>
        {rows.map((m) => (
          <button key={m.key} onClick={() => choose(m)}>
            <MapPin />
            <span>
              {label(m)}
              <small>
                {levels[m.kind]} · {fmt(m.offices)} CMS locations
              </small>
            </span>
            <ChevronRight />
          </button>
        ))}
      </div>
    ) : null;
  return (
    <Dialog
      title={
        kind
          ? "Compare " + levels[kind].toLowerCase() + " markets"
          : "Find a market"
      }
      close={close}
    >
      <div className="marketSearch">
        <div className="rowline">
          <input
            type="search"
            autoFocus
            placeholder="City, state, county, metro or ZIP"
            aria-label="Search markets"
            value={q}
            onChange={(e) => type(e.target.value)}
          />
          {!kind && (
            <select
              aria-label="Geography type"
              value={filter}
              onChange={(e) => change(e.target.value)}
            >
              <option value="">All types</option>
              {Object.entries(levels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          )}
        </div>
        <div className="scroll marketResults">
          {!q && !filter && section("Saved markets", stored("savedMarkets"))}
          {!q && !filter && section("Recently opened", stored("recentMarkets"))}
          <ErrorLine error={results.error} />
          {results.isLoading || q !== term ? (
            <p>Searching…</p>
          ) : results.data?.length ? (
            section(q ? "Matching markets" : "Browse markets", results.data)
          ) : (
            <p>No matching markets.</p>
          )}
        </div>
      </div>
    </Dialog>
  );
}

export function useRanks(
  kind: string,
  specialty: string,
  scenario: string,
  state = "",
  keys: string[] = [],
) {
  const p = new URLSearchParams({
    kind,
    specialty,
    scenario,
    limit: kind === "state" ? "60" : "50",
  });
  if (state) p.set("state", state);
  keys.forEach((k) => p.append("key", k));
  return useQuery({
    queryKey: ["markets", p.toString()],
    queryFn: () => api<Ranking>("/markets?" + p),
  });
}
// Score steps, painted by .shade0 to .shade5 in screens.css.
const shades = [0, 1, 2, 3, 4, 5];
// Label the largest outline of each state. These are state labels, never practice pins.
function labelPoint(path: string) {
  let best = 0,
    position: number[] = [];
  for (const outline of path.split("M").slice(1)) {
    const points = outline
      .replace(/Z/g, "")
      .split("L")
      .map((pair) => pair.split(",").map(Number));
    let area = 0,
      x = 0,
      y = 0;
    points.forEach(([a, b], i) => {
      const [c, d] = points[(i + 1) % points.length];
      const k = a * d - b * c;
      area += k;
      x += (a + c) * k;
      y += (b + d) * k;
    });
    if (Math.abs(area) > best) {
      best = Math.abs(area);
      position = [x / (3 * area), y / (3 * area)];
    }
  }
  return best > 3350 ? position : null;
}

export function Country({
  states,
  selected,
  coverage,
  drill,
}: {
  states: Ranked[];
  selected: string;
  coverage?: {
    existing: Market[];
    items: Ranked[];
    highlight: (state: string) => void;
  };
  drill: (m: Ranked) => void;
}) {
  const boundaries = useQuery({
    queryKey: ["boundaries"],
    queryFn: () => api<Shape[]>("/markets/boundaries"),
  });
  const [hover, focus] = useState<Ranked | null>(null);
  const byState = new Map(states.map((s) => [s.state, s]));
  const base = new Set(coverage?.existing.map((m) => m.state));
  const recommended = new Set(coverage?.items.map((m) => m.state));
  const stateClass = (key: string) =>
    base.has(key)
      ? recommended.has(key)
        ? "both"
        : "base"
      : recommended.has(key)
        ? "proposed"
        : "outside";
  const values = states.flatMap((s) => (s.score == null ? [] : [s.score]));
  const min = Math.min(...values),
    max = Math.max(...values);
  return (
    <section className={"country" + (coverage ? "" : " perfBox")}>
      {!coverage && (
        <div className="perfTitle">
          <h2>{hover ? hover.label : "United States"}</h2>
          {hover ? (
            <span className="mapHint">
              <b>{fmt(hover.score, 1)}</b> score · {fmt(hover.eligible)} sites
            </span>
          ) : (
            <Info about="this map">
              States are shaded by score. Pick one to see its city areas.
              Outlines are 2017 Census boundaries.
            </Info>
          )}
        </div>
      )}
      <ErrorLine error={boundaries.error} />
      <svg
        role="group"
        aria-label="United States market map"
        viewBox="-64 5 1030 610"
      >
        {boundaries.data?.map((s) => {
          const m = byState.get(s.state);
          if (!m) return null;
          const shade =
            m.score == null
              ? "shade"
              : "shade" +
                Math.round((5 * (m.score - min)) / Math.max(1, max - min));
          return (
            <path
              key={m.key}
              d={s.path}
              role="button"
              aria-label={"Explore " + s.label}
              tabIndex={0}
              fillRule="evenodd"
              className={
                (coverage ? stateClass(s.state) : shade) +
                (selected === s.state ? " highlighted" : "")
              }
              onMouseEnter={() => {
                focus(m);
                coverage?.highlight(s.state);
              }}
              onFocus={() => focus(m)}
              onBlur={() => focus(null)}
              onMouseLeave={() => {
                focus(null);
                coverage?.highlight("");
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  drill(m);
                }
              }}
              onClick={() => drill(m)}
            >
              <title>
                {coverage
                  ? [
                      s.label,
                      ...coverage.items
                        .filter((v) => v.state === s.state)
                        .map(label),
                    ].join(" · ")
                  : s.label + " · " + fmt(m.score, 1)}
              </title>
            </path>
          );
        })}
        {coverage &&
          boundaries.data?.map((s) => {
            if (stateClass(s.state) === "outside") return null;
            const point = labelPoint(s.path);
            return (
              point && (
                <text
                  key={s.state}
                  x={point[0]}
                  y={point[1]}
                  textAnchor="middle"
                  dominantBaseline="central"
                >
                  {s.state}
                </text>
              )
            );
          })}
      </svg>
      {coverage ? (
        <div className="stateKey">
          {base.size > 0 && (
            <span>
              <i className="base" />
              Existing
            </span>
          )}
          <span>
            <i className="proposed" />
            Recommended
          </span>
          {[...base].some((k) => k && recommended.has(k)) && (
            <span>
              <i className="both" />
              Both
            </span>
          )}
        </div>
      ) : (
        <div className="marketLegend">
          Lower score
          {shades.map((n) => (
            <i key={n} className={"shade" + n} />
          ))}
          Higher
        </div>
      )}
    </section>
  );
}
function raw(m: Ranked, k: string) {
  switch (k) {
    case "volume":
      return fmt(m.eligible);
    case "concentration":
      return pct(m.high_count, m.eligible);
    case "compactness":
      return fmt(m.density, 2);
    case "expansion":
      return pct(m.multi, m.eligible);
    default:
      return m.complete === null ? "—" : pct(m.complete, 1);
  }
}
function Comparison({
  active,
  other,
  meta,
  choose,
  compare,
  clear,
}: {
  active: Ranked;
  other?: Ranked;
  meta: Ranking;
  choose: Choose;
  compare: () => void;
  clear: () => void;
}) {
  const group = other ? [active, other] : [active];
  return (
    <section className="perfBox marketFocus">
      <div className="focusCols">
        {group.map((m) => (
          <div key={m.key}>
            <div className="perfTitle">
              <h2>{label(m)}</h2>
              <Favorite m={m} />
              {!other && <Sources group={group} meta={meta} />}
            </div>
            <div className="scoreLine">
              <strong>{fmt(m.score, 1)}</strong>
              <span>{m.rank ? "#" + m.rank + " nationally" : "Unranked"}</span>
            </div>
            <p>
              {fmt(m.eligible)} eligible sites · {fmt(m.orgs)} groups
            </p>
          </div>
        ))}
      </div>
      <dl className="marketFactors">
        {Object.entries(metrics).map(([k, v]) => (
          <div key={k}>
            <dt>{v}</dt>
            <dd>
              {group.map((m) => (
                <span key={m.key}>
                  <b>{raw(m, k)}</b>
                  <span className="perfRatio">
                    <i
                      style={{
                        width:
                          (100 * (m.points[k] || 0)) / (meta.weights[k] || 1) +
                          "%",
                      }}
                    />
                  </span>
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>
      <div className="focusCols">
        {group.map((m) => (
          <button
            key={m.key}
            className={other ? "outline" : "primary"}
            aria-label={"Open territory " + label(m)}
            onClick={() => choose(m, "territory")}
          >
            Open territory <ArrowRight />
          </button>
        ))}
        {!other && (
          <button className="outline" onClick={compare}>
            <GitCompareArrows />
            Compare
          </button>
        )}
      </div>
      {other && (
        <div className="rowline">
          <Sources group={group} meta={meta} />
          <button onClick={clear}>
            <X />
            Close comparison
          </button>
        </div>
      )}
      {group.some((m) => [home, "city:4835000"].includes(m.key)) && (
        <HoustonScope choose={choose} />
      )}
    </section>
  );
}

/** How a score is built and where its inputs come from. */
function Sources({ group, meta }: { group: Ranked[]; meta: Ranking }) {
  return (
    <Info about="this score">
      {group.map((m) => (
        <span className="perfExplain" key={m.key}>
          <b>{label(m)}</b>
          {fmt(m.area, 1)} mi² · {m.high_count} high fit · {m.multi} multi-site
          {m.score == null
            ? ". No eligible sites or comparable land denominator."
            : Object.keys(metrics).map((k) => (
                <span key={k}>
                  <i>+{fmt(m.points[k], 2)}</i>
                  {metrics[k]}, {meta.weights[k]}% of the score
                </span>
              ))}
        </span>
      ))}
      <span className="perfExplain">
        <b>How it is scored</b>
        Density is eligible sites per 100 land mi². Volume and density use log
        scaling within geography and specialty. Density caps at the 99th
        percentile. Shares use a {meta.prior}-site peer prior. High fit starts
        at {meta.high}. Multi-site means two or more eligible sites in the same
        group and market. Completeness checks phone, ZIP, suite suppression and
        specialty.
      </span>
      <span className="perfExplain">
        <b>What it leaves out</b>
        {notes[group[0].kind]} Scores exclude outreach, evidence and map
        coverage. They measure relative opportunity only.
      </span>
      <span className="perfExplain">
        <a href={meta.source}>CMS {meta.release}</a> ·{" "}
        <a
          href="https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.2020.html"
          target="_blank"
          rel="noreferrer"
        >
          Census relationships
        </a>
      </span>
    </Info>
  );
}

export function Explorer({
  q,
  update,
  choose,
}: {
  q: Query;
  update: (v: Query) => void;
  choose: Choose;
}) {
  const [comparing, show] = useState(false),
    [warning, warn] = useState("");
  const kind = q.market?.split(":")[0] || q.level || "city",
    specialty = q.specialty || "all",
    scenario = q.scenario || "balanced";
  const states = useRanks("state", specialty, scenario);
  const ranking = useRanks(kind, specialty, scenario, q.region);
  const keys = [q.market, q.compare].filter(Boolean);
  const selection = useRanks(kind, specialty, scenario, "", keys);
  const active = q.market
    ? selection.data?.items.find((m) => m.key === q.market)
    : ranking.data?.items[0];
  const other = selection.data?.items.find((m) => m.key === q.compare);
  const region = states.data?.items.find((m) => m.state === q.region);
  function drill(m: Ranked) {
    update({ region: m.state || "", level: "city", market: "", compare: "" });
    warn("");
  }
  const most = Math.max(
    1,
    ...(ranking.data?.items.map((m) => m.score || 0) || []),
  );
  return (
    <div className="explorer scroll perf">
      <div className="perfBar">
        <div className="perfTabs" role="group" aria-label="Ranked geography">
          {Object.entries(plurals).map(([k, v]) => (
            <button
              key={k}
              aria-pressed={kind === k}
              onClick={() =>
                update({ market: "", compare: "", level: k, region: "" })
              }
            >
              {v}
            </button>
          ))}
        </div>
        <div className="perfFilters">
          <label className={specialty === "all" ? undefined : "set"}>
            Specialty
            <select
              value={specialty}
              onChange={(e) => update({ specialty: e.target.value })}
            >
              {Object.entries(labels).map(([k, v]) => (
                <option key={k} value={k}>
                  {k === "all" ? "All" : v}
                </option>
              ))}
            </select>
          </label>
          <label className={scenario === "balanced" ? undefined : "set"}>
            Scoring
            <select
              aria-label="Market scenario"
              value={scenario}
              onChange={(e) => update({ scenario: e.target.value })}
            >
              {Object.entries(scenarios).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <div className="perfBody">
        <div className="perfHeading">
          <h1>
            {!active
              ? "Where to go next"
              : other
                ? label(active) + " or " + label(other) + "?"
                : active.rank
                  ? label(active) + " ranks #" + active.rank + " nationwide"
                  : label(active)}
          </h1>
          <button
            className="primary"
            onClick={() => update({ page: "explorer", planner: "1" })}
          >
            Plan expansion <ArrowRight />
          </button>
        </div>
        <ErrorLine error={ranking.error || selection.error || states.error} />
        <div className="exploreGrid">
          <Country
            states={states.data?.items || []}
            selected={q.region || active?.state || ""}
            drill={drill}
          />
          {active && selection.data ? (
            <Comparison
              active={active}
              other={other}
              meta={selection.data}
              choose={choose}
              compare={() => show(true)}
              clear={() => update({ compare: "" })}
            />
          ) : (
            <section className="perfBox">
              {ranking.isLoading || selection.isLoading
                ? "Reading market data…"
                : "No markets found in this scope."}
            </section>
          )}
        </div>
        {warning && <p className="error">{warning}</p>}
        <section className="perfBox rankedMarkets">
          <div className="perfTitle">
            <h2>{region ? "Top markets in " + region.label : "Top markets"}</h2>
            <Info about="this ranking">
              <span className="perfExplain">{notes[kind]}</span>
              <span className="perfExplain">
                Shows up to {kind === "state" ? 60 : 50} markets. Search finds
                every other one. Rank is national within each geography and
                specialty.
              </span>
            </Info>
            {region && (
              <button
                className="outline"
                onClick={() =>
                  update({ region: "", market: "", compare: "", level: kind })
                }
              >
                <X />
                All states
              </button>
            )}
          </div>
          <div className="tablewrap">
            <table className="perfTable marketTable">
              <thead>
                <tr>
                  <th scope="col">Market</th>
                  <th scope="col">Score</th>
                  <th scope="col">Eligible sites</th>
                  <th scope="col">High fit</th>
                  <th scope="col">Sites / 100 mi²</th>
                  <th scope="col">Multi-site</th>
                  <th aria-label="Open" />
                </tr>
              </thead>
              <tbody>
                {ranking.data?.items.map((m) => (
                  <tr key={m.key} className={active?.key === m.key ? "on" : ""}>
                    <th scope="row">
                      <button
                        onClick={() => {
                          choose(m);
                          document.querySelector(".explorer")?.scrollTo(0, 0);
                        }}
                      >
                        <span>{m.rank ?? "—"}</span>
                        {label(m)}
                      </button>
                    </th>
                    <td>
                      <span className="perfRatio">
                        <i
                          style={{ width: (100 * (m.score || 0)) / most + "%" }}
                        />
                      </span>
                      <b>{fmt(m.score, 1)}</b>
                    </td>
                    <td>{fmt(m.eligible)}</td>
                    <td>{pct(m.high_count, m.eligible)}</td>
                    <td>{fmt(m.density, 2)}</td>
                    <td>{pct(m.multi, m.eligible)}</td>
                    <td>
                      {kind === "state" ? (
                        <button
                          title={"City areas in " + label(m)}
                          aria-label={"City areas in " + label(m)}
                          onClick={() => drill(m)}
                        >
                          <ChevronRight />
                        </button>
                      ) : (
                        <button
                          title={"Open territory " + label(m)}
                          aria-label={"Go to territory " + label(m)}
                          onClick={() => choose(m, "territory")}
                        >
                          <ArrowRight />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
      {comparing && active && (
        <MarketSearch
          kind={kind}
          close={() => show(false)}
          choose={(m) => {
            show(false);
            if (m.key === active.key) {
              warn("Select a different market for comparison.");
              return;
            }
            warn("");
            update({ market: active.key, compare: m.key });
          }}
        />
      )}
    </div>
  );
}

type Difference = {
  id: string;
  facility_name: string;
  adr_ln_1: string;
  adr_ln_2?: string;
  zip_code: string;
  reason: string;
};
export function HoustonScope({ choose }: { choose: Choose }) {
  const result = useQuery({
    queryKey: ["houston-scope"],
    queryFn: () =>
      api<{
        postal: number;
        city: number;
        shared: number;
        postal_only: Difference[];
        city_only: Difference[];
      }>("/markets/houston"),
  });
  const d = result.data;
  if (!d) return <ErrorLine error={result.error} />;
  return (
    <details className="scopeNote">
      <summary>
        Houston scope
        <small>
          {d.postal} postal · {d.city} city area · {d.shared} shared
        </small>
      </summary>
      <p>
        Postal uses the city CMS reports. City area assigns whole ZIPs by land
        overlap, so it can include an unincorporated remainder. Neither is the
        exact city limit. All specialties.
      </p>
      {(
        [
          ["Postal city", home, d.postal_only],
          ["City area", "city:4835000", d.city_only],
        ] as const
      ).map(([name, key, items]) => (
        <div key={key}>
          <div className="between">
            <h3>
              {name} only · {items.length}
            </h3>
            <button
              className="outline"
              onClick={() =>
                choose(
                  {
                    key,
                    label: "Houston, TX",
                    state: "TX",
                    kind: key.split(":")[0],
                    offices: 0,
                  },
                  "territory",
                )
              }
            >
              Open {name.toLowerCase()} <ArrowRight />
            </button>
          </div>
          {items.map((s) => (
            <div className="difference" key={s.id}>
              <span>
                {nice(s.facility_name)}
                <small> · {s.id}</small>
              </span>
              <span>
                {nice(s.adr_ln_1)} {s.adr_ln_2} · {s.zip_code.slice(0, 5)}
              </span>
              <span>{s.reason}</span>
            </div>
          ))}
        </div>
      ))}
    </details>
  );
}
