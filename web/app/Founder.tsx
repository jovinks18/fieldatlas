"use client";
import { ReactNode, useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  GitCompareArrows,
  SlidersHorizontal,
  TriangleAlert,
  X,
} from "lucide-react";
import { api, Query, ErrorLine, Info, labels } from "./core";
import {
  Country,
  MarketSearch,
  Market,
  Choose,
  Ranked,
  home,
  levels,
  fmt,
  label,
  pct,
  metrics,
  useRanks,
  HoustonScope,
} from "./Markets";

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
  existing: Market[];
  total_sites: number;
  total_orgs: number;
  unassigned: number;
  skipped: { label: string; sites: number; shared_metros: string[] }[];
  weights: Record<string, number>;
};

type Picked = Allocation["items"][number];
type OpenMarket = (m: Market, s: string) => void;
const strategies: Query = {
  balanced: "Balanced",
  concentrated: "High density",
  opportunity: "Maximum opportunity",
  regional: "Regional expansion",
};
const defaults = {
  existing: [
    {
      key: home,
      kind: "postal",
      label: "Houston, TX",
      state: "TX",
      offices: 0,
    },
  ] as Market[],
  reps: "7",
  min: "20",
  orgMin: "1",
  strategy: "balanced",
  states: "",
  targets: Object.keys(labels).filter((k) => k !== "all"),
};
type Settings = typeof defaults;
const storage = "fieldatlas.expansion.v1";
function saved(): Settings {
  try {
    const value = JSON.parse(localStorage.getItem(storage) || "null");
    if (
      Array.isArray(value?.existing) &&
      Array.isArray(value.targets) &&
      typeof value.states === "string" &&
      strategies[value.strategy]
    )
      return { ...defaults, ...value };
  } catch {}
  return defaults;
}

function usePlan() {
  const [settings, set] = useState(saved);
  const { existing, reps, min, orgMin, strategy, states, targets } = settings;
  const request = {
    existing: existing.map((m) => m.key),
    reps: +reps,
    minimum: +min,
    minimum_orgs: +orgMin,
    strategy,
    specialties: targets,
    states: states.toUpperCase().split(/[ ,]+/).filter(Boolean),
  };
  const problem = !targets.length
    ? "Select at least one specialty."
    : !Number.isInteger(+reps) || +reps < 1 || +reps > 50
      ? "Choose 1 to 50 representatives."
      : [min, orgMin].some(
            (v) => !Number.isInteger(+v) || +v < 1 || +v > 100000,
          )
        ? "Minimums must be whole numbers from 1 to 100,000."
        : null;
  const result = useQuery({
    queryKey: ["allocation", request],
    enabled: !problem,
    queryFn: () => api<Allocation>("/markets/expansion", "POST", request),
    retry: false,
  });
  useEffect(() => {
    if (result.data && !problem)
      localStorage.setItem(storage, JSON.stringify(settings));
  }, [settings, result.data, problem]);
  function edit<K extends keyof Settings>(key: K, value: Settings[K]) {
    set((prev) => ({ ...prev, [key]: value }));
  }
  return {
    settings,
    edit,
    reset: () => set(defaults),
    data: problem ? undefined : result.data,
    error: problem || result.error,
    loading: result.isLoading,
    specialty: targets.length === 1 ? targets[0] : "all",
  };
}
function Controls({
  settings,
  edit,
  reset,
}: Pick<ReturnType<typeof usePlan>, "settings" | "edit" | "reset">) {
  const { existing, reps, min, orgMin, targets, strategy, states } = settings;
  const [add, show] = useState(false);
  return (
    <section className="perfBox setupPlan planControls">
      <div className="perfTitle">
        <h2>Plan</h2>
        <button className="outline" onClick={reset}>
          Reset
        </button>
      </div>
      <div>
        <h3>Existing markets</h3>
        {existing.map((m) => (
          <button
            className="planChip"
            key={m.key}
            onClick={() =>
              edit(
                "existing",
                existing.filter((v) => v.key !== m.key),
              )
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
            onChange={(e) => edit("reps", e.target.value)}
          />
        </label>
        <label>
          Min. sites
          <input
            type="number"
            min="1"
            value={min}
            onChange={(e) => edit("min", e.target.value)}
          />
        </label>
      </div>
      <label>
        Min. organizations
        <input
          type="number"
          min="1"
          value={orgMin}
          onChange={(e) => edit("orgMin", e.target.value)}
        />
      </label>
      <label>
        Strategy
        <select
          value={strategy}
          onChange={(e) => edit("strategy", e.target.value)}
        >
          <option value="balanced">Balanced</option>
          <option value="concentrated">High density</option>
          <option value="opportunity">Maximum opportunity</option>
          <option value="regional">Regional expansion</option>
        </select>
      </label>
      <fieldset>
        <legend>Specialties</legend>
        {Object.entries(labels)
          .filter(([k]) => k !== "all")
          .map(([k, v]) => (
            <label className="check" key={k}>
              <input
                type="checkbox"
                checked={targets.includes(k)}
                onChange={(e) =>
                  edit(
                    "targets",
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
          onChange={(e) => edit("states", e.target.value)}
        />
      </label>

      {strategy === "regional" && (
        <p>Prioritizes states with existing markets.</p>
      )}
      {targets.length === 2 && (
        <p>Territories and readiness checks use all specialties.</p>
      )}
      {add && (
        <MarketSearch
          close={() => show(false)}
          choose={(m) => {
            show(false);
            if (!existing.some((x) => x.key === m.key))
              edit("existing", [...existing, m]);
          }}
        />
      )}
    </section>
  );
}

const describePlan = (strategy: string, targets: string[], reps: string) =>
  [
    strategies[strategy],
    fmt(+reps) + (+reps === 1 ? " new rep" : " new reps"),
    targets.length === 3
      ? "All specialties"
      : targets.map((k) => labels[k]).join(" and "),
  ].join(" · ");

const counts = "Zero One Two Three Four Five Six Seven Eight Nine".split(" ");
/** What the numbers on Overview mean, one click away from each of them. */
const meaning = {
  eligible:
    "An eligible location lists 3 to 20 clinicians, at least one of them with a target specialty.",
  fit: "High fit is the share of a market's eligible locations that score in the high fit band.",
  groups:
    "An organization counts once across the whole plan. Organizations in your existing markets are left out.",
};
export function Overview({
  planner,
  markets,
  openMarket,
}: {
  planner: () => void;
  markets: (params: Query) => void;
  openMarket: OpenMarket;
}) {
  const { data: d, error, loading, settings, specialty } = usePlan();
  const states = useRanks("state", "all", "balanced");
  const [active, highlight] = useState("");
  const total = states.data?.items.reduce((n, r) => n + r.eligible, 0);
  const items = d?.items || [];
  const base = d?.existing || [];
  const most = Math.max(1, ...items.map((m) => m.eligible));
  const { strategy, targets, reps } = settings;
  const [first, second] = items;
  function browse(params: Query) {
    const scenario = strategy === "regional" ? "balanced" : strategy;
    markets({ level: "city", specialty, scenario, ...params });
  }
  const plural = (n: number, word: string) =>
    fmt(n) + " " + word + (n === 1 ? "" : "s");
  const cards: [string, string, string, ReactNode][] = [
    [
      "Covered today",
      d ? fmt(d.existing_sites) : "—",
      d
        ? base.length === 1
          ? label(base[0])
          : plural(base.length, "market")
        : "",
      "Eligible locations in your existing markets. " + meaning.eligible,
    ],
    [
      "New locations",
      d ? "+" + fmt(d.new_sites) : "—",
      d ? plural(items.length, "market") : "",
      "Eligible locations the recommended markets add. " + meaning.eligible,
    ],
    [
      "New organizations",
      d ? "+" + fmt(d.new_orgs) : "—",
      d ? fmt(d.total_orgs) + " with today's" : "",
      meaning.groups,
    ],
    [
      "Nationwide",
      fmt(total),
      "All specialties",
      "Every eligible location in the country. " + meaning.eligible,
    ],
  ];
  return (
    <div className="explorer scroll perf overview">
      <div className="perfBody">
        <div className="perfHeading">
          <div>
            <h1>
              {d
                ? items.length
                  ? (counts[items.length] || fmt(items.length)) +
                    (items.length === 1 ? " market" : " markets") +
                    " to open next"
                  : "No market fits this plan"
                : "Markets to open next"}
            </h1>
            <p>{describePlan(strategy, targets, reps)}</p>
          </div>
          <div className="rowline">
            <button
              className="outline"
              disabled={!second}
              title={
                second
                  ? "Compare " + first.label + " and " + second.label
                  : "Needs two recommended markets"
              }
              onClick={() => browse({ market: first.key, compare: second.key })}
            >
              <GitCompareArrows />
              Compare top two
            </button>
            <button className="primary" onClick={planner}>
              <SlidersHorizontal />
              Adjust plan
            </button>
          </div>
        </div>
        <ErrorLine error={error || states.error} />
        <dl className="perfCards">
          {cards.map(([name, value, note, about]) => (
            <div key={name}>
              <dt>
                {name}
                <Info about={name.toLowerCase()}>{about}</Info>
              </dt>
              <dd>{value}</dd>
              <small>{note}</small>
            </div>
          ))}
        </dl>
        {!!d?.unassigned && (
          <div className="perfWarn">
            <TriangleAlert />
            <p>
              <b>{plural(d.unassigned, "rep")} without a market.</b> Adjust the
              plan to widen the search.
            </p>
          </div>
        )}
        <div className="overviewSplit">
          <section className="perfBox">
            <div className="perfTitle">
              <h2>Open next</h2>
              <Info about="these markets">
                {[
                  "Markets are listed in the order the plan picks them.",
                  meaning.eligible,
                  meaning.fit,
                  meaning.groups,
                  targets.length === 2 &&
                    "Markets and territories open with all specialties.",
                ]
                  .filter(Boolean)
                  .map((text) => (
                    <span className="perfExplain" key={text as string}>
                      {text}
                    </span>
                  ))}
              </Info>
              <button className="outline" onClick={planner}>
                View plan
              </button>
            </div>
            {!!items.length && (
              <div className="tablewrap">
                <table className="perfTable overviewTable">
                  <thead>
                    <tr>
                      <th scope="col">Market</th>
                      <th scope="col">Locations</th>
                      <th scope="col">High fit</th>
                      <th scope="col">New orgs</th>
                      <th aria-label="Open territory" />
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((m, i) => (
                      <tr
                        key={m.key}
                        onMouseEnter={() => highlight(m.state || "")}
                        onMouseLeave={() => highlight("")}
                        className={active && active === m.state ? "on" : ""}
                      >
                        <th scope="row">
                          <button
                            onFocus={() => highlight(m.state || "")}
                            onBlur={() => highlight("")}
                            title={"View market " + m.label}
                            onClick={() => browse({ market: m.key })}
                          >
                            <span>{i + 1}</span>
                            {m.label}
                          </button>
                        </th>
                        <td>
                          <span className="perfRatio">
                            <i
                              style={{
                                width: (100 * m.eligible) / most + "%",
                              }}
                            />
                          </span>
                          {fmt(m.eligible)}
                        </td>
                        <td title={fmt(m.high_count) + " high-fit locations"}>
                          {pct(m.high_count, m.eligible)}
                        </td>
                        <td>+{fmt(m.new_orgs)}</td>
                        <td>
                          <button
                            title={"Open territory " + m.label}
                            aria-label={"Open territory " + m.label}
                            onClick={() => openMarket(m, specialty)}
                          >
                            <ArrowRight />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {loading && <p>Loading markets…</p>}
          </section>
          <section className="perfBox footprint">
            <div className="perfTitle">
              <h2>Footprint</h2>
              <button className="outline" onClick={() => browse({})}>
                Explore
              </button>
            </div>
            <Country
              states={states.data?.items || []}
              selected={active}
              coverage={{ existing: base, items, highlight }}
              drill={(m) => browse({ region: m.state || "" })}
            />
            <div className="footprintBase">
              <h3>Your markets</h3>
              {base.map((m) => (
                <button
                  className="outline"
                  key={m.key}
                  onClick={() => openMarket(m, specialty)}
                  title={
                    "Open territory " +
                    label(m) +
                    (m.state ? "" : ". Spans states, so it is not on the map")
                  }
                >
                  {label(m)}
                  <ArrowRight />
                </button>
              ))}
              {d && !base.length && (
                <button className="outline" onClick={planner}>
                  Add a market
                </button>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

// Each trade-off compares observed counts with the rest of the proposed plan.
function tradeOff(m: Picked, items: Picked[]) {
  const peers = items.filter((r) => r !== m);
  const otherSites = peers.reduce((n, r) => n + r.eligible, 0);
  if (!otherSites)
    return (
      fmt(m.high_count) +
      " high-fit sites · " +
      fmt(m.multi) +
      " in multi-site groups"
    );
  const high = m.high_count / m.eligible;
  const gap = Math.round(
    100 * (high - peers.reduce((n, r) => n + r.high_count, 0) / otherSites),
  );
  const largest = peers.every((r) => m.eligible > r.eligible);
  const smallest = peers.every((r) => m.eligible < r.eligible);
  const strongest = peers.every((r) => high > r.high_count / r.eligible);
  const overlap =
    fmt(m.shared_orgs) +
    (m.shared_orgs === 1 ? " group overlaps" : " groups overlap");
  if (largest && gap < 0)
    return "Most sites · high fit " + Math.abs(gap) + " pts below peers";
  if (strongest && smallest) return "Highest high-fit share · fewest sites";
  const concentration = pct(m.multi, m.eligible) + " in multi-site groups";
  if (m.shared_orgs) {
    if (gap > 0 && high > 0.5) return "Majority high fit · " + overlap;
    return (
      (m.multi > m.eligible / 2
        ? concentration
        : fmt(m.high_count) + " high-fit sites") +
      " · " +
      overlap
    );
  }
  const density = m.density;
  if (
    density != null &&
    peers.every((r) => r.density != null && density > r.density)
  )
    return "Densest area · " + fmt(m.new_orgs) + " new groups";
  if (m.multi > m.eligible / 2) return "All groups new · " + concentration;
  if (density == null)
    return fmt(m.high_count) + " high-fit sites · density unknown";
  return (
    fmt(m.high_count) +
    " high-fit sites · " +
    fmt(density, 1) +
    " sites per 100 mi²"
  );
}
function Readiness({
  items,
  specialty,
  verify,
}: {
  items: Picked[];
  specialty: string;
  verify: OpenMarket;
}) {
  const [key, pick] = useState("");
  const market = items.find((s) => s.key === key);
  const counts = useQuery({
    queryKey: ["counts", specialty, market?.key],
    enabled: !!market,
    staleTime: 0,
    queryFn: () =>
      api<Record<string, number>>(
        "/verification/counts?" +
          new URLSearchParams({ market: key, specialty }),
      ),
  });
  return (
    <section className="perfBox execution">
      <div className="perfTitle">
        <h2>Ready to visit?</h2>
        <select
          aria-label="Check market readiness"
          value={market?.key || ""}
          onChange={(e) => pick(e.target.value)}
        >
          <option value="">Select a market</option>
          {items.map((m) => (
            <option key={m.key} value={m.key}>
              {m.label}
            </option>
          ))}
        </select>
      </div>
      {!market ? (
        <p>Readiness is unknown until you check a market.</p>
      ) : (
        <>
          <ErrorLine error={counts.error} />
          {counts.isLoading && <p>Checking {market.label}…</p>}
          {counts.data && (
            <div className="readyLine">
              {(
                [
                  ["VISIT_READY", "visit ready"],
                  ["CALL_FIRST", "call first"],
                  ["RESEARCH_REQUIRED", "need research"],
                  ["HOLD", "on hold"],
                ] as const
              ).map(([k, name]) => (
                <span key={k} className={k}>
                  <b>{counts.data[k] || 0}</b> {name}
                </span>
              ))}
              <button
                className="outline"
                onClick={() => verify(market, specialty)}
              >
                Open verification <ArrowRight />
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

export function ExpansionPlanner({
  choose,
  openMarket,
  verify,
  back,
}: {
  choose: Choose;
  openMarket: OpenMarket;
  verify: OpenMarket;
  back: () => void;
}) {
  const plan = usePlan();
  const { settings, data: d, specialty, error, loading } = plan;
  const { strategy, targets, reps } = settings;
  return (
    <div className="explorer scroll perf founder">
      <div className="perfBody">
        <div className="perfHeading">
          <div>
            <h1>
              {d
                ? d.items.length + " of " + reps + " reps have a market"
                : "Plan your expansion"}
            </h1>
            <p>{describePlan(strategy, targets, reps)}</p>
          </div>
          <button className="outline" onClick={back}>
            Market rankings <ArrowUpRight />
          </button>
        </div>
        <div className="allocationGrid">
          <Controls {...plan} />
          <div className="allocationMain">
            <ErrorLine error={error} />
            {loading && <p>Matching eligible practices…</p>}
            {d && (
              <>
                <dl className="perfCards">
                  {[
                    [
                      "Reps placed",
                      d.items.length + " / " + reps,
                      "One per city area",
                    ],
                    [
                      "New locations",
                      "+" + fmt(d.new_sites),
                      fmt(d.total_sites) + " with today's",
                    ],
                    [
                      "New organizations",
                      "+" + fmt(d.new_orgs),
                      fmt(d.total_orgs) + " with today's",
                    ],
                  ].map(([name, value, note]) => (
                    <div key={name}>
                      <dt>{name}</dt>
                      <dd>{value}</dd>
                      <small>{note}</small>
                    </div>
                  ))}
                </dl>
                {d.unassigned > 0 && (
                  <div className="perfWarn">
                    <TriangleAlert />
                    <p>
                      <b>{d.unassigned} without a market.</b> Widen the states
                      or lower a minimum.
                    </p>
                  </div>
                )}
                <section className="perfBox opportunity">
                  <div className="perfTitle">
                    <h2>Where they go</h2>
                    <Info about="how markets are picked">
                      <span className="perfExplain">
                        <b>Score</b>
                        {Object.entries(d.weights).map(([k, w]) => (
                          <span key={k}>
                            <i>{w}%</i>
                            {metrics[k]}
                          </span>
                        ))}
                      </span>
                      <span className="perfExplain">
                        City areas use whole ZIP areas assigned by largest
                        Census land overlap. The score sums weighted national
                        city-area factors. Volume and density use log scales.
                        High-fit, multi-site and completeness shares are
                        adjusted toward national averages for small samples.
                      </span>
                      <span className="perfExplain">
                        Each CMS group-location counts once. New groups exclude
                        organizations in existing markets and earlier picks. Fit
                        share comparisons use the combined sites of the other
                        recommendations.
                      </span>
                      <span className="perfExplain">
                        One city per represented metro. Shared existing sites
                        and metros are excluded. Locations with unknown metro
                        coverage can still qualify.
                      </span>
                    </Info>
                  </div>
                  <div className="tablewrap">
                    <table className="perfTable planTable">
                      <thead>
                        <tr>
                          <th scope="col">Market</th>
                          <th scope="col">Score</th>
                          <th scope="col">Sites</th>
                          <th scope="col">High fit</th>
                          <th scope="col">New orgs</th>
                          <th aria-label="Territory" />
                        </tr>
                      </thead>
                      <tbody>
                        {d.items.map((m) => (
                          <tr key={m.key}>
                            <th scope="row">
                              {m.label}
                              <small>{tradeOff(m, d.items)}</small>
                              {m.regional && <small>In region</small>}
                              {!m.metros.length && <small>Metro unknown</small>}
                            </th>
                            <td>
                              <b>{fmt(m.score, 1)}</b>
                            </td>
                            <td>{fmt(m.eligible)}</td>
                            <td title={m.high_count + " high-fit sites"}>
                              {pct(m.high_count, m.eligible)}
                            </td>
                            <td title={m.orgs + " eligible organizations"}>
                              +{m.new_orgs} <small>of {m.orgs}</small>
                            </td>
                            <td>
                              <button
                                aria-label={"Open " + m.label}
                                title="Open territory"
                                onClick={() => openMarket(m, specialty)}
                              >
                                <ArrowRight />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
                {!!d.items.length && (
                  <Readiness
                    items={d.items}
                    specialty={specialty}
                    verify={verify}
                  />
                )}
                <section className="perfBox scopeNotes">
                  <details className="scopeNote">
                    <summary>
                      Skipped for overlap
                      <small>
                        {d.skipped.length} market
                        {d.skipped.length === 1 ? "" : "s"}
                      </small>
                    </summary>
                    {d.skipped.map((v, i) => (
                      <p key={i}>
                        <b>{v.label}</b> · {v.sites} existing sites ·{" "}
                        {v.shared_metros.join(", ")}
                      </p>
                    ))}
                  </details>
                  <HoustonScope choose={choose} />
                </section>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
