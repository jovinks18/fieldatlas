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
  Globe2,
} from "lucide-react";
import { api, Query, Dialog, ErrorLine, nice, labels } from "./core";

export const home = "postal:TX:HOUSTON";
export const levels: Query = {
  city: "City area",
  state: "State",
  postal: "Postal city",
  zip: "ZIP",
  county: "County",
  metro: "Metro",
};
const scenarios: Query = {
  balanced: "Balanced",
  concentrated: "Concentrated market entry",
  opportunity: "Maximum addressable opportunity",
  expansion: "Multi-location expansion",
};
const metrics: Query = {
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
type Ranked = Market & {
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
type Choose = (m: Market, page?: string) => void;
type Shape = { label: string; state: string; path: string };
const fmt = (n: number | null | undefined, d = 0) =>
  n == null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: d });
const label = (m: Market) => (m.kind === "postal" ? nice(m.label) : m.label);
const pct = (n: number, total: number) =>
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
        color={saved ? "#ba7506" : "currentColor"}
        fill={saved ? "#ffcb61" : "none"}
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
function MarketSearch({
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

function useRanks(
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
const colors = [
  "#dbe9ff",
  "#afcefb",
  "#7eaef3",
  "#4888e2",
  "#265fbd",
  "#19428a",
];
function Country({
  states,
  selected,
  drill,
}: {
  states: Ranked[];
  selected: string;
  drill: (m: Ranked) => void;
}) {
  const boundaries = useQuery({
    queryKey: ["boundaries"],
    queryFn: () => api<Shape[]>("/markets/boundaries"),
  });
  const [hover, focus] = useState<Ranked | null>(null);
  const byState = new Map(states.map((s) => [s.state, s]));
  const values = states.flatMap((s) => (s.score == null ? [] : [s.score]));
  const min = Math.min(...values),
    max = Math.max(...values);
  return (
    <section className="panel country">
      <div className="between">
        <h2>United States</h2>
        <span className="minor">STATE SCORES</span>
      </div>
      <div className="mapHint">
        {hover ? (
          <>
            <b>{hover.label}</b> · {fmt(hover.score, 1)} score ·{" "}
            {fmt(hover.eligible)} eligible sites
          </>
        ) : (
          "Select a state to explore its city areas"
        )}
      </div>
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
              ? "#edf0f4"
              : colors[
                  Math.round((5 * (m.score - min)) / Math.max(1, max - min))
                ];
          return (
            <path
              key={m.key}
              d={s.path}
              role="button"
              aria-label={"Explore " + s.label}
              tabIndex={0}
              fillRule="evenodd"
              fill={shade}
              stroke={selected === s.state ? "#08254b" : "white"}
              strokeWidth={selected === s.state ? 4 : 1.8}
              onMouseEnter={() => focus(m)}
              onFocus={() => focus(m)}
              onBlur={() => focus(null)}
              onMouseLeave={() => focus(null)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  drill(m);
                }
              }}
              onClick={() => drill(m)}
            >
              <title>
                {s.label} · {fmt(m.score, 1)}
              </title>
            </path>
          );
        })}
      </svg>
      <div className="between">
        <small>Census · 2017 boundaries</small>
        <div className="marketLegend">
          Lower
          {colors.map((c) => (
            <i key={c} style={{ background: c }} />
          ))}
          Higher
        </div>
      </div>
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
    <section className="panel marketFocus">
      <div className="between">
        <span className="minor">
          {other ? "MARKET COMPARISON" : levels[active.kind].toUpperCase()}
        </span>
        {other ? (
          <button onClick={clear}>
            <X />
            Close comparison
          </button>
        ) : (
          <button className="outline" onClick={compare}>
            <GitCompareArrows />
            Compare
          </button>
        )}
      </div>
      <div className="focusCols">
        {group.map((m) => (
          <div key={m.key}>
            <div className="between">
              <h2>{label(m)}</h2>
              <Favorite m={m} />
            </div>
            <div className="scoreLine">
              <strong>{fmt(m.score, 1)}</strong>
              {m.rank ? (
                <span>#{m.rank} nationally</span>
              ) : (
                <span>Unranked</span>
              )}
            </div>
            <p>
              {fmt(m.eligible)} eligible sites · {fmt(m.orgs)} groups
            </p>
          </div>
        ))}
      </div>
      <div className="marketFactors">
        {Object.entries(metrics).map(([k, v]) => (
          <div key={k}>
            <div className="between">
              <b>
                {v} <small>{meta.weights[k]}%</small>
              </b>
              <span>{group.map((m) => raw(m, k)).join("  /  ")}</span>
            </div>
            <div className="focusCols">
              {group.map((m) => (
                <div className="meter" key={m.key}>
                  <i
                    style={{
                      width:
                        (100 * (m.points[k] || 0)) / (meta.weights[k] || 1) +
                        "%",
                    }}
                  />
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="focusCols">
        {group.map((m) => (
          <button
            key={m.key}
            className="primary"
            aria-label={"Open territory " + label(m)}
            onClick={() => choose(m, "territory")}
          >
            Open territory <ArrowRight />
          </button>
        ))}
      </div>
      {group.some((m) => [home, "city:4835000"].includes(m.key)) && (
        <HoustonScope choose={choose} />
      )}
      <details>
        <summary>Score contributions &amp; sources</summary>
        {group.map((m) => (
          <p key={m.key}>
            <b>{label(m)}</b> · {fmt(m.area, 1)} mi² · {m.high_count} high fit ·{" "}
            {m.multi} multi-site
            <br />
            {m.score != null
              ? Object.keys(metrics)
                  .map((k) => metrics[k] + " +" + fmt(m.points[k], 2))
                  .join(" · ")
              : "No eligible sites or comparable land denominator."}
          </p>
        ))}
        <p>
          Density is eligible sites per 100 land mi². Volume and density use log
          scaling within geography and specialty. Density caps at the 99th
          percentile. Shares use a {meta.prior}-site peer prior. High fit starts
          at {meta.high}. Multi-site means two or more eligible sites in the
          same group and market. Completeness checks phone, ZIP, suite
          suppression and specialty.
        </p>
        <p>
          {notes[active.kind]} Scores exclude outreach, evidence and map
          coverage. They measure relative opportunity only.
        </p>
        <a href={meta.source}>CMS {meta.release}</a> ·{" "}
        <a
          href="https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.2020.html"
          target="_blank"
          rel="noreferrer"
        >
          Census relationships
        </a>
      </details>
    </section>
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
  return (
    <div className="explorer scroll">
      <div className="explorerBody">
        <div className="between explorerHeading">
          <div>
            <h1>Market attractiveness</h1>
            <p>Compare practice locations across the United States.</p>
          </div>
          <div className="between">
            <button
              className="primary"
              onClick={() => update({ planner: "1" })}
            >
              Expansion Planner <ArrowRight />
            </button>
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
          </div>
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
            <section className="panel">
              {ranking.isLoading || selection.isLoading
                ? "Reading market data…"
                : "No markets found in this scope."}
            </section>
          )}
        </div>
        {warning && <p className="error">{warning}</p>}
        <section className="panel rankedMarkets">
          <div className="between">
            <div className="rowline">
              <button
                title="Nationwide rankings"
                onClick={() =>
                  update({ region: "", market: "", compare: "", level: kind })
                }
              >
                <Globe2 />
                National
              </button>
              {region && (
                <>
                  <ChevronRight />
                  <b>{region.label}</b>
                </>
              )}
            </div>
            <select
              aria-label="Ranked geography"
              value={kind}
              onChange={(e) =>
                update({
                  market: "",
                  compare: "",
                  level: e.target.value,
                  region: "",
                })
              }
            >
              {Object.entries(levels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <p>{notes[kind]}</p>
          <div className="marketTable">
            <table>
              <thead>
                <tr>
                  <th>US rank</th>
                  <th>Market</th>
                  <th>Score</th>
                  <th>Eligible sites</th>
                  <th>High fit</th>
                  <th>Sites / 100 mi²</th>
                  <th>Multi-site</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {ranking.data?.items.map((m) => (
                  <tr
                    key={m.key}
                    className={active?.key === m.key ? "picked" : ""}
                  >
                    <td>{m.rank ?? "—"}</td>
                    <td>
                      <button
                        onClick={() => {
                          choose(m);
                          document.querySelector(".explorer")?.scrollTo(0, 0);
                        }}
                      >
                        {label(m)}
                      </button>
                    </td>
                    <td>
                      <strong>{fmt(m.score, 1)}</strong>
                    </td>
                    <td>{fmt(m.eligible)}</td>
                    <td>{pct(m.high_count, m.eligible)}</td>
                    <td>{fmt(m.density, 2)}</td>
                    <td>{pct(m.multi, m.eligible)}</td>
                    <td>
                      {kind === "state" ? (
                        <button onClick={() => drill(m)}>
                          City areas <ChevronRight />
                        </button>
                      ) : (
                        <button onClick={() => choose(m, "territory")}>
                          Territory <ArrowRight />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <small>
            Showing up to {kind === "state" ? 60 : 50} markets. Use geographic
            search for all locations. Rank is national within each geography and
            specialty.
          </small>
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
function HoustonScope({ choose }: { choose: Choose }) {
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
    <details className="scopeNote panel">
      <summary>
        Houston scope · {d.postal} postal locations / {d.city} city-area
        locations · {d.shared} shared
      </summary>
      <p>
        All specialties. The original territory uses the city reported by CMS.
        National rankings assign whole ZIP areas to the Census place with the
        most land overlap, including the possibility of an unincorporated
        remainder. Neither measures exact city limits.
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

type Allocation = {
  items: (Ranked & {
    new_orgs: number;
    shared_orgs: number;
    metros: string[];
    regional: boolean;
  })[];
  new_sites: number;
  new_orgs: number;
  existing_sites: number;
  total_sites: number;
  total_orgs: number;
  unassigned: number;
  skipped: { label: string; sites: number; shared_metros: string[] }[];
  weights: Record<string, number>;
};
export function ExpansionPlanner({
  choose,
  openMarket,
  back,
}: {
  choose: Choose;
  openMarket: (m: Market, specialty: string) => void;
  back: () => void;
}) {
  const [existing, setExisting] = useState<Market[]>([
    {
      key: home,
      kind: "postal",
      label: "Houston, TX",
      state: "TX",
      offices: 0,
    },
  ]);
  const [add, show] = useState(false),
    [reps, setReps] = useState("7"),
    [min, setMin] = useState("20"),
    [orgMin, setOrgMin] = useState("1"),
    [strategy, setStrategy] = useState("balanced"),
    [states, setStates] = useState(""),
    [targets, setTargets] = useState(
      Object.keys(labels).filter((k) => k !== "all"),
    );
  const plan = {
    existing: existing.map((m) => m.key),
    strategy,
    reps: +reps,
    minimum: +min,
    minimum_orgs: +orgMin,
    specialties: targets,
    states: states.toUpperCase().split(/[ ,]+/).filter(Boolean),
  };
  const query = useQuery({
    queryKey: ["allocation", plan],
    queryFn: () => api<Allocation>("/markets/expansion", "POST", plan),
    retry: false,
  });
  const d = query.data;
  return (
    <div className="explorer scroll">
      <div className="explorerBody planning">
        <div className="between explorerHeading">
          <div>
            <h1>Expansion Planner</h1>
            <p>
              Allocate one city area per representative across distinct markets.
            </p>
          </div>
          <button className="outline" onClick={back}>
            Back to rankings
          </button>
        </div>
        <div className="planGrid">
          <div className="panel setupPlan">
            <h2>Territory settings</h2>
            <div>
              <h3>Existing markets</h3>
              {existing.map((m) => (
                <button
                  className="planChip"
                  key={m.key}
                  onClick={() =>
                    setExisting(existing.filter((v) => v.key !== m.key))
                  }
                >
                  {label(m)} · {levels[m.kind]} <X />
                </button>
              ))}
              <button className="addMarket" onClick={() => show(true)}>
                + Add market
              </button>
            </div>
            <div className="pair">
              <label>
                New reps
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={reps}
                  onChange={(e) => setReps(e.target.value)}
                />
              </label>
              <label>
                Min. eligible sites
                <input
                  type="number"
                  min="1"
                  value={min}
                  onChange={(e) => setMin(e.target.value)}
                />
              </label>
            </div>
            <label>
              Min. eligible organizations
              <input
                type="number"
                min="1"
                value={orgMin}
                onChange={(e) => setOrgMin(e.target.value)}
              />
            </label>
            <label>
              Commercial strategy
              <select
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
              >
                <option value="balanced">Balanced</option>
                <option value="concentrated">High density</option>
                <option value="opportunity">Maximum opportunity</option>
                <option value="regional">Regional expansion</option>
              </select>
            </label>
            <fieldset>
              <legend>Target specialties</legend>
              {Object.entries(labels)
                .filter(([k]) => k !== "all")
                .map(([k, v]) => (
                  <label className="check" key={k}>
                    <input
                      type="checkbox"
                      checked={targets.includes(k)}
                      onChange={(e) =>
                        setTargets(
                          e.target.checked
                            ? [...targets, k]
                            : targets.filter((t) => t !== k),
                        )
                      }
                    />
                    {v}
                  </label>
                ))}
            </fieldset>
            <label>
              Limit to states
              <input
                placeholder="All states · e.g. TX, AZ"
                value={states}
                onChange={(e) => setStates(e.target.value)}
              />
            </label>
            <p>
              Uses CMS eligibility and national city-area scores.{" "}
              {strategy === "regional"
                ? "Existing states come first, then balanced score."
                : ""}{" "}
              {targets.length === 2
                ? "Territory opens with all specialties. "
                : ""}
              Coverage counts unique group-locations and organizations by CMS
              ID.
            </p>
          </div>
          <div className="planOutput">
            <ErrorLine error={query.error} />
            {query.isLoading && <p>Matching eligible practices…</p>}
            {d && (
              <>
                <div className="planStats panel">
                  {[
                    [d.items.length + " / " + reps, "Reps allocated"],
                    [fmt(d.new_sites), "New locations"],
                    [fmt(d.new_orgs), "New organizations"],
                    [fmt(d.total_sites), "Total locations"],
                  ].map(([n, title]) => (
                    <div key={title}>
                      <strong>{n}</strong>
                      <p>{title}</p>
                    </div>
                  ))}
                </div>
                <section className="panel">
                  <div className="between">
                    <h2>Recommended markets</h2>
                    <small>One pick per represented metro</small>
                  </div>
                  {d.unassigned > 0 && (
                    <p>
                      {d.unassigned} unfilled. Widen your geography or lower the
                      minimum.
                    </p>
                  )}
                  <div className="scroll">
                    <table className="planTable">
                      <thead>
                        <tr>
                          <th>City area</th>
                          <th>Score</th>
                          <th>Sites</th>
                          <th>Orgs</th>
                          <th>New orgs</th>
                          <th>Selection rationale</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {d.items.map((m, i) => (
                          <tr key={m.key}>
                            <td>
                              <b>
                                {i + 1}. {m.label}
                              </b>
                            </td>
                            <td>
                              <span className="scorePill">
                                {fmt(m.score, 1)}
                              </span>
                            </td>
                            <td>{m.eligible}</td>
                            <td>{m.orgs}</td>
                            <td
                              title={
                                m.shared_orgs + " organizations already counted"
                              }
                            >
                              {m.new_orgs}
                            </td>
                            <td>
                              {m.regional ? "In region · " : ""}
                              {m.high_count} high fit · {fmt(m.density, 1)} /
                              100 mi²
                              {!m.metros.length ? " · Metro unknown" : ""}
                            </td>
                            <td>
                              <button
                                aria-label={"Open " + m.label}
                                title={
                                  targets.length === 2
                                    ? "Open territory with all specialties"
                                    : "Open territory"
                                }
                                onClick={() =>
                                  openMarket(
                                    m,
                                    targets.length === 1 ? targets[0] : "all",
                                  )
                                }
                              >
                                <ArrowRight />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p>
                    Score weights ·{" "}
                    {Object.entries(d.weights)
                      .map(([k, w]) => metrics[k] + " " + w + "%")
                      .join(" · ")}
                  </p>
                </section>
                <details className="panel scopeNote">
                  <summary>
                    {d.skipped.length} markets excluded for overlap ·{" "}
                    {fmt(d.total_orgs)} distinct organizations across all
                    territories
                  </summary>
                  <p>
                    Skip existing sites and any shared assigned metro.
                    Organizations with separate branches count once in combined
                    coverage. Metro boundaries are estimated from ZIP areas.
                  </p>
                  {d.skipped.map((v) => (
                    <p key={v.label}>
                      {v.label} · {v.sites} existing sites ·{" "}
                      {v.shared_metros.join(", ")}
                    </p>
                  ))}
                </details>
                <HoustonScope choose={choose} />
              </>
            )}
          </div>
        </div>
        {add && (
          <MarketSearch
            close={() => show(false)}
            choose={(m) => {
              show(false);
              if (!existing.some((x) => x.key === m.key))
                setExisting([...existing, m]);
            }}
          />
        )}
      </div>
    </div>
  );
}
