"use client";
import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  GitCompareArrows,
  SlidersHorizontal,
  X,
  MapPin,
  ClipboardCheck,
  ChevronRight,
} from "lucide-react";
import { api, Query, ErrorLine, labels } from "./core";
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
    <section className="setupPlan planControls">
      <div className="between">
        <h2>Plan settings</h2>
        <button className="textLink" onClick={reset}>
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
          Min. eligible sites
          <input
            type="number"
            min="1"
            value={min}
            onChange={(e) => edit("min", e.target.value)}
          />
        </label>
      </div>
      <label>
        Min. eligible organizations
        <input
          type="number"
          min="1"
          value={orgMin}
          onChange={(e) => edit("orgMin", e.target.value)}
        />
      </label>
      <label>
        Commercial strategy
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
        <legend>Target specialties</legend>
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

function Metrics({ entries }: { entries: [string, string, string][] }) {
  return (
    <dl className="founderMetrics">
      {entries.map(([name, n, note]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{n}</dd>
          <small>{note}</small>
        </div>
      ))}
    </dl>
  );
}
function Scope({ settings }: { settings: Settings }) {
  const { strategy, targets, reps } = settings;
  return (
    <p className="planScope">
      {strategies[strategy]} strategy <span>·</span>{" "}
      {targets.length === 3
        ? "All specialties"
        : targets.map((k) => labels[k]).join(" and ")}{" "}
      <span>·</span> {reps} new{" "}
      {reps === "1" ? "representative" : "representatives"}
    </p>
  );
}

export function Overview({
  planner,
  markets,
  openMarket,
}: {
  planner: () => void;
  markets: (params: Query) => void;
  openMarket: OpenMarket;
}) {
  const { data: d, error, settings, specialty } = usePlan();
  const states = useRanks("state", "all", "balanced");
  const [active, highlight] = useState("");
  const total = states.data?.items.reduce((n, r) => n + r.eligible, 0);
  const items = d?.items || [];
  const scenario =
    settings.strategy === "regional" ? "balanced" : settings.strategy;
  function browse(params: Query) {
    markets({ level: "city", specialty, scenario, ...params });
  }
  const first = items[0],
    second = items[1];
  const base = d?.existing || [];
  return (
    <div className="explorer scroll founder">
      <div className="founderBody">
        <div className="between founderHeading">
          <div>
            <h1>Expansion overview</h1>
            <Scope settings={settings} />
          </div>
          <div className="rowline">
            <button
              className="outline"
              disabled={!second}
              title={
                second
                  ? "Compare " + first.label + " and " + second.label
                  : "Requires two recommendations"
              }
              onClick={() => browse({ market: first.key, compare: second.key })}
            >
              <GitCompareArrows />
              Compare markets
            </button>
            <button className="primary" onClick={planner}>
              <SlidersHorizontal />
              Adjust strategy
            </button>
          </div>
        </div>
        <ErrorLine error={error || states.error} />
        <Metrics
          entries={[
            ["Eligible locations", fmt(total), "Nationwide · All specialties"],
            [
              "Existing markets",
              d ? fmt(base.length) : "—",
              d ? fmt(d.existing_sites) + " eligible locations" : "",
            ],
            [
              "Recommended markets",
              d ? fmt(items.length) : "—",
              d ? fmt(d.new_sites) + " additional locations" : "",
            ],
            [
              "Incremental organizations",
              d ? "+" + fmt(d.new_orgs) : "—",
              d ? fmt(d.total_orgs) + " total across markets" : "",
            ],
          ]}
        />
        <div className="overviewGrid">
          <section className="coveragePane">
            <div className="between">
              <h2>Market footprint</h2>
              <button className="textLink" onClick={() => browse({})}>
                Explore markets <ArrowUpRight />
              </button>
            </div>
            <Country
              states={states.data?.items || []}
              selected={active}
              coverage={{ existing: base, items, highlight }}
              drill={(m) => browse({ region: m.state || "" })}
            />
            <div className="baseMarkets">
              <h3>Existing markets</h3>
              {base.map((m) => (
                <button
                  key={m.key}
                  onClick={() => openMarket(m, specialty)}
                  title={"Open territory " + label(m)}
                >
                  <MapPin />
                  <b>{label(m)}</b>
                  <span>{levels[m.kind]}</span>
                  <ArrowRight />
                </button>
              ))}
              {d && !base.length && (
                <button className="textLink" onClick={planner}>
                  Add an existing market
                </button>
              )}
              {base.some((m) => !m.state) && (
                <p>Markets without a single state are listed only.</p>
              )}
            </div>
          </section>
          <section className="shortlist">
            <div className="between">
              <h2>Recommended markets</h2>
              <button className="textLink" onClick={planner}>
                View plan <ArrowRight />
              </button>
            </div>
            {d?.unassigned ? (
              <p>
                {d.unassigned} unallocated. Adjust your plan to broaden the
                search.
              </p>
            ) : null}
            <div className="scroll">
              <table className="overviewTable">
                <thead>
                  <tr>
                    <th>City area</th>
                    <th>Sites</th>
                    <th>High fit</th>
                    <th>New orgs</th>
                    <th aria-label="Open territory" />
                  </tr>
                </thead>
                <tbody>
                  {items.map((m, i) => (
                    <tr
                      key={m.key}
                      onMouseEnter={() => highlight(m.state || "")}
                      onMouseLeave={() => highlight("")}
                      className={active === m.state ? "linked" : ""}
                    >
                      <td>
                        <button
                          onFocus={() => highlight(m.state || "")}
                          onBlur={() => highlight("")}
                          title={"View market " + m.label}
                          onClick={() => browse({ market: m.key })}
                        >
                          <span>{i + 1}</span>
                          {m.label}
                        </button>
                      </td>
                      <td>{fmt(m.eligible)}</td>
                      <td>{pct(m.high_count, m.eligible)}</td>
                      <td>
                        <b>+{fmt(m.new_orgs)}</b>
                      </td>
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
            {!d && !error && <p>Loading recommendations…</p>}
            <div className="shortlistNote">
              New organizations count once across all territories.
              {settings.targets.length === 2
                ? " Markets and territories open with all specialties."
                : ""}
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
    <section className="execution">
      <div className="between">
        <h2>
          <ClipboardCheck />
          Execution readiness
        </h2>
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
        <p>
          Visit readiness is unknown until checked. It does not affect market
          scores.
        </p>
      ) : (
        <>
          <ErrorLine error={counts.error} />
          {counts.isLoading && <p>Checking {market.label}…</p>}
          {counts.data && (
            <div className="between readyLine">
              <p>
                <b>{counts.data.VISIT_READY || 0} visit ready</b> ·{" "}
                {counts.data.CALL_FIRST || 0} call first ·{" "}
                {counts.data.RESEARCH_REQUIRED || 0} need research ·{" "}
                {counts.data.HOLD || 0} on hold
              </p>
              <button
                className="textLink"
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
  return (
    <div className="explorer scroll founder">
      <div className="founderBody">
        <div className="between founderHeading">
          <div>
            <h1>Expansion Planner</h1>
            <Scope settings={settings} />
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
                <Metrics
                  entries={[
                    [
                      "Reps allocated",
                      d.items.length + " / " + settings.reps,
                      "One per city area",
                    ],
                    [
                      "New locations",
                      fmt(d.new_sites),
                      fmt(d.total_sites) + " total sites",
                    ],
                    [
                      "New organizations",
                      "+" + fmt(d.new_orgs),
                      fmt(d.total_orgs) + " total groups",
                    ],
                  ]}
                />
                <section className="opportunity">
                  <div className="between">
                    <h2>Commercial opportunity</h2>
                    <small>Ranked by market score</small>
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
                          <th>High fit</th>
                          <th>New orgs</th>
                          <th>Commercial trade-off</th>
                          <th aria-label="Territory" />
                        </tr>
                      </thead>
                      <tbody>
                        {d.items.map((m) => (
                          <tr key={m.key}>
                            <td>
                              <b>{m.label}</b>
                              {m.regional && <small>In region</small>}
                              {!m.metros.length && <small>Metro unknown</small>}
                            </td>
                            <td>
                              <strong>{fmt(m.score, 1)}</strong>
                            </td>
                            <td>{fmt(m.eligible)}</td>
                            <td title={m.high_count + " high-fit sites"}>
                              {pct(m.high_count, m.eligible)}
                            </td>
                            <td title={m.orgs + " eligible organizations"}>
                              +{m.new_orgs} <small>of {m.orgs}</small>
                            </td>
                            <td>{tradeOff(m, d.items)}</td>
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
                <details className="scopeNote">
                  <summary>Scoring and geographic assumptions</summary>
                  <p>
                    {Object.entries(d.weights)
                      .map(([k, w]) => metrics[k] + " " + w + "%")
                      .join(" · ")}
                  </p>
                  <p>
                    City areas use whole ZIP areas assigned by largest Census
                    land overlap. The score sums weighted national city-area
                    factors. Volume and density use log scales. High-fit,
                    multi-site and completeness shares are adjusted toward
                    national averages for small samples.
                  </p>
                  <p>
                    Each CMS group-location counts once. New groups exclude
                    organizations in existing markets and earlier picks. Fit
                    share comparisons use the combined sites of the other
                    recommendations.
                  </p>
                  <p>
                    One city per represented metro. Shared existing sites and
                    metros are excluded. Locations with unknown metro coverage
                    can still qualify.
                  </p>
                </details>
                <details className="scopeNote">
                  <summary>
                    {d.skipped.length} markets excluded for overlap
                  </summary>
                  {d.skipped.map((v, i) => (
                    <p key={i}>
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
      </div>
    </div>
  );
}
