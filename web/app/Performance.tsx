"use client";
import { Fragment, ReactNode, useState } from "react";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Cable,
  Check,
  ChevronRight,
  CircleDashed,
  ExternalLink,
  X,
} from "lucide-react";
import { api, Dialog, Empty, ErrorLine, Query, SetQuery } from "./core";
import "./performance.css";

type Money = { currency: string | null; cents: number };
type Result = {
  value: number | Money[] | null;
  status: "ok" | "empty" | "unconfirmed" | "unavailable";
  message: string;
  counted?: number;
  over?: number | null;
  ramping?: number;
  missing?: number;
  usable?: number;
  coverage?: { note: string; count: number }[];
  missing_fields?: string[];
};
type Info = {
  key: string;
  label: string;
  view: string;
  unit: string;
  window: { kind: string; start: string | null; end: string };
  definition: string;
  denominator: string;
  ignored: string[];
};
type Metric = Info & Result & { unknown?: number };
type Setup = {
  metrics: {
    key: string;
    label: string;
    view: string;
    ready: boolean;
    missing: string[];
    resources: string[];
  }[];
  resources: {
    key: string;
    label: string;
    configured: boolean;
    populated: boolean;
  }[];
  unclassified: number;
};
type Base = {
  state: "disconnected" | "not_synced" | "ready";
  connected: boolean;
  last_sync: string | null;
  last_failed: boolean;
  timezone: string;
  today: string;
  start: string;
  end: string;
  options: {
    rep: { id: string; name: string }[];
    territory: string[];
    channel: string[];
  };
  setup: Setup;
};
type Group = {
  id: string | null;
  name: string | null;
  cells: Record<string, Result>;
};
type Report = Base & {
  kpis: Metric[];
  funnel: Metric[];
  period: Metric[];
  columns: Info[];
  reps: Group[];
  territories: Group[];
};
type Deal = {
  id: string;
  name: string;
  branch: string | null;
  territory: string | null;
  channel: string | null;
  owner: string | null;
  stage: string;
  stage_since: string | null;
  opened: string | null;
  last_activity: string | null;
  last_kind: string | null;
  next_due: string | null;
  next_demo: string | null;
  flags: { type: string; reason: string; action: string }[];
  link: string | null;
};
type Pipeline = Base & {
  rules: (Metric & { unknown: number })[];
  items: Deal[];
  thresholds: Preferences;
};
type Partners = Base & {
  totals: Metric[];
  columns: Info[];
  items: (Group & {
    id: string;
    name: string;
    status: "active" | "inactive" | "unknown";
    last_introduction: string | null;
    link: string | null;
  })[];
};
type Item = {
  role: string;
  resource: string;
  id: string;
  name: string;
  branch: string | null;
  owner: string | null;
  territory: string | null;
  channel: string | null;
  partner: string | null;
  dates: { label: string; date: string }[];
  note: string;
  link: string | null;
  value: number | null;
  currency: string | null;
};
type Preferences = {
  inactive_days: number;
  stage_days: number;
  stage_limits: Record<string, number>;
  overdue_grace_days: number;
  demo_window_days: number;
  timezone: string;
  qualified_stages: string[];
  links: Query;
};
type Drill = { metric: string; title?: string } & Query;

const route = "/performance";
const NONE = "__none__";
const views: Query = {
  performance: "Performance",
  pipeline: "Pipeline review",
  partners: "Partners",
};
const periods: Query = {
  quarter: "This quarter",
  last: "Last quarter",
  days: "Last 90 days",
  year: "Year to date",
  custom: "Custom range",
};
/** How a chosen period reads inside a headline. Custom ranges use their dates. */
const spoken: Query = {
  quarter: "this quarter",
  last: "last quarter",
  days: "in 90 days",
  year: "this year",
};
/** Shorter names for cards that show their own context underneath. */
const brief: Query = {
  ramp: "First signature",
  per_rep: "Signed per rep",
  active_partners: "Active partners",
  partner_signed: "Partner-sourced",
};
/** Column titles. The full name and definition stay in the tooltip. */
const columns: Query = {
  signed: "Signed",
  decision_maker: "Decision-maker",
  cycle: "Sales cycle",
  partner_qualified: "Qualified",
  partner_demos: "With a demo",
  partner_signed: "Signed",
  partner_revenue: "Contract value",
};
/** Conversion rates in reading order. Each one follows its own practices. */
const steps: Record<string, [string, string]> = {
  decision_maker: [
    "Decision-maker contacted",
    "Contacted practices with a recorded role",
  ],
  outreach_demo: [
    "Outreach to demo",
    "Practices first contacted in this period",
  ],
  demo_signature: [
    "Demo to signature",
    "Practices with a first demo in this period",
  ],
};
const checks: Query = {
  missing_owner: "Missing owner",
  overdue: "Overdue",
  upcoming_demo: "Upcoming demo",
  missing_next: "No next step",
  inactive: "Inactive",
  stalled: "Stuck in stage",
};
/** One mark per practice stays countable up to these sizes. */
const MARKS = 24;
const CELL_MARKS = 8;
const roles: Query = {
  counted: "Counted",
  base: "In the denominator only",
  ramping: "Still ramping",
  missing: "Missing data",
  context: "Not counted",
};
const kinds: Query = {
  opportunities: "Opportunity",
  activities: "Activity",
  introductions: "Introduction",
  representatives: "Representative",
};
/** Resources no metric strictly requires, and what they add. */
const extras: Query = {
  organizations: "Names and channels",
  locations: "Territories",
  ownership_history: "Past owner credit",
  partners: "Partner names",
};
const day = (s: string | null, year = false) =>
  s
    ? new Date(s + "T12:00:00").toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: year ? "numeric" : undefined,
      })
    : "—";
const iso = (d: Date) =>
  [d.getFullYear(), d.getMonth() + 1, d.getDate()]
    .map((n) => String(n).padStart(2, "0"))
    .join("-");
const one = (n: number) =>
  n.toLocaleString("en-US", { maximumFractionDigits: 1 });
const plural = (n: number, word: string) =>
  n.toLocaleString() + " " + word + (n === 1 ? "" : "s");
/** "Three deals" at the start of a sentence, digits from ten up. */
const count = (n: number, word: string) =>
  (["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"][n] ||
    (n === 9 ? "Nine" : n.toLocaleString())) +
  " " +
  word +
  (n === 1 ? "" : "s");
const since = (from: string, to: string) =>
  Math.round((Date.parse(to) - Date.parse(from)) / 864e5);

function money({ currency, cents }: Money) {
  const options = { maximumFractionDigits: cents % 100 ? 2 : 0 };
  const amount = cents / 100;
  if (!currency)
    return amount.toLocaleString("en-US", options) + " (no currency)";
  try {
    return amount.toLocaleString("en-US", {
      ...options,
      style: "currency",
      currency,
    });
  } catch {
    return amount.toLocaleString("en-US", options) + " " + currency;
  }
}
function show(unit: string, value: Result["value"]) {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.map(money).join(" + ") || "0";
  if (unit === "rate") return Math.round(value) + "%";
  if (unit === "weeks") return one(value) + " wk";
  if (unit === "days") return one(value) + (value === 1 ? " day" : " days");
  return unit === "ratio" ? String(+value.toFixed(2)) : value.toLocaleString();
}
/** Group missing fields by CRM resource, in plain words. */
function needs(missing: string[], setup: Setup) {
  const found: Record<string, string[]> = {},
    rest: string[] = [];
  const name = (k: string) =>
    k === "activities"
      ? "Activities"
      : setup.resources.find((r) => r.key === k)?.label || k;
  const word = (k: string) =>
    k === "external_id"
      ? "record ID"
      : k === "occurred_at"
        ? "date"
        : k.replace(/_at$/, " date").replace(/_id$/, "").replaceAll("_", " ");
  for (const gap of missing) {
    const options = gap.split(" or ").map((v) => v.split("."));
    if (!options[0][1]) rest.push(gap[0].toUpperCase() + gap.slice(1));
    else if (new Set(options.map(([k]) => k)).size === 1)
      (found[options[0][0]] ||= []).push(
        options.map(([, k]) => word(k)).join(" or "),
      );
    else
      rest.push(options.map(([k, v]) => name(k) + " " + word(v)).join(" or "));
  }
  return [
    ...Object.entries(found).map(
      ([k, v]) => name(k) + " (" + v.join(", ") + ")",
    ),
    ...rest,
  ].join(" · ");
}
function span(m: Info) {
  const { kind, start, end } = m.window;
  if (kind === "cohort") return "Everyone started by " + day(end);
  if (kind === "now") return "As of " + day(end);
  if (kind === "quarter")
    return (
      "Q" +
      (Math.floor((+end.slice(5, 7) - 1) / 3) + 1) +
      " " +
      end.slice(0, 4) +
      ", by introduction date"
    );
  return (kind === "started" ? "Started " : "") + day(start) + " – " + day(end);
}
function basis(m: Metric) {
  if (m.status !== "ok") return m.message;
  const n = m.counted || 0;
  if (m.key === "ramp")
    return (
      "Median of " +
      plural(n, "rep") +
      (m.ramping ? " · " + m.ramping + " still ramping" : "")
    );
  if (m.key === "per_rep")
    return plural(n, "practice") + " ÷ " + plural(m.over || 0, "rep");
  if (m.key === "partner_signed")
    return "of " + plural(m.over || 0, "practice") + " signed";
  if (m.unit === "rate") return n + " of " + plural(m.over || 0, "practice");
  if (m.unit === "days") return "Median of " + plural(n, "signature");
  return "";
}

function Setups({ setup, compact }: { setup: Setup; compact?: boolean }) {
  const unlocks = (key: string) =>
    setup.metrics.filter((m) => m.resources.includes(key));
  return (
    <div className={compact ? "perfSetup compact" : "perfSetup"}>
      <section>
        <h2>CRM resources</h2>
        <p>Each one unlocks the metrics that depend on it.</p>
        <ul className="perfResources">
          {setup.resources
            .sort((a, b) => unlocks(b.key).length - unlocks(a.key).length)
            .map((r) => (
              <li key={r.key}>
                {r.configured ? <Check className="ok" /> : <CircleDashed />}
                <b>{r.label}</b>
                <span>
                  {r.populated
                    ? "Synced"
                    : r.configured
                      ? "Mapped, no records"
                      : "Not mapped"}
                </span>
                <small>
                  {extras[r.key] ||
                    "Used by " + plural(unlocks(r.key).length, "metric")}
                </small>
              </li>
            ))}
        </ul>
      </section>
      <section>
        <h2>What each metric needs</h2>
        <p>
          Metrics turn on one at a time. A gap in one never blocks the others.
        </p>
        {Object.entries(views).map(([view, title]) => {
          const items = setup.metrics.filter((m) => m.view === view);
          return (
            <details key={view} open={view === "performance"}>
              <summary>
                {title}
                <small>
                  {items.filter((m) => m.ready).length} of {items.length} mapped
                </small>
              </summary>
              <ul className="perfNeeds">
                {items.map((m) => (
                  <li key={m.key}>
                    {m.ready ? <Check className="ok" /> : <CircleDashed />}
                    <div>
                      <b>{m.label}</b>
                      <small>
                        {m.ready ? "Fields mapped" : needs(m.missing, setup)}
                      </small>
                    </div>
                  </li>
                ))}
              </ul>
            </details>
          );
        })}
      </section>
    </div>
  );
}
function Welcome({ d, connect }: { d: Base; connect: () => void }) {
  const waiting = d.state === "not_synced";
  return (
    <>
      <section className="perfWelcome">
        <div>
          <h2>
            {waiting
              ? "Run the first CRM sync"
              : "Connect your CRM to measure performance"}
          </h2>
          <p>
            {waiting
              ? "The CRM is configured, but no sync has completed. Numbers appear here after the first one."
              : "Ramp time, signatures, pipeline exceptions and partner results come from your CRM. No figures are shown until real records are synced. The connection only reads."}
          </p>
          <button className="primary" onClick={connect}>
            <Cable />
            {waiting ? "Open CRM connection" : "Set up the CRM"}
          </button>
        </div>
        <ol>
          <li className={waiting ? "done" : ""}>
            <b>Connect</b>
            <span>Add the approved read-only address and credential.</span>
          </li>
          <li>
            <b>Map</b>
            <span>
              Match CRM fields and stages. Start with opportunities and
              representatives.
            </span>
          </li>
          <li>
            <b>Sync</b>
            <span>Test, then sync. Mapped metrics turn on right away.</span>
          </li>
        </ol>
      </section>
      <Setups setup={d.setup} />
    </>
  );
}

/** Split a figure so its unit can sit smaller beside it. */
function parts(m: Metric): [string, string] {
  const n = m.value;
  if (typeof n === "number") {
    if (m.unit === "weeks") return [one(n), n === 1 ? "week" : "weeks"];
    if (m.unit === "days") return [one(n), n === 1 ? "day" : "days"];
    if (m.key === "partner_signed" && m.over)
      return [show(m.unit, n), "of " + m.over];
  }
  return [show(m.unit, n), ""];
}
function Figure({
  m,
  open,
  setup,
}: {
  m: Metric;
  open: (d: Drill) => void;
  setup: () => void;
}) {
  if (m.status === "unavailable")
    return (
      <button className="words" onClick={setup}>
        Not available
      </button>
    );
  const [value, unit] = parts(m);
  return (
    <button
      className={
        m.status === "unconfirmed" ? "words" : m.value === null ? "none" : ""
      }
      aria-label={m.label + ", " + show(m.unit, m.value) + ". Show records"}
      onClick={() => open({ metric: m.key })}
    >
      {m.status === "unconfirmed" ? (
        "Unconfirmed"
      ) : (
        <>
          {value}
          {unit && <span> {unit}</span>}
        </>
      )}
    </button>
  );
}
/** What a figure rests on. Dates appear only when they differ from the page's. */
function Notes({ m, hide }: { m: Metric; hide?: boolean }) {
  if (m.status === "unavailable") return <small>Needs more CRM fields</small>;
  const text =
    m.key === "partner_signed" && m.status === "ok"
      ? "Practices signed"
      : basis(m);
  return (
    <>
      {text && !hide && <small>{text}</small>}
      {m.window.kind !== "period" && !hide && <small>{span(m)}</small>}
      {!!m.missing && (
        <small className="partial">
          {plural(m.missing, "record")} missing data
        </small>
      )}
      {!!m.ignored.length && (
        <small className="partial">
          {m.ignored.join(" and ").replace(/^./, (s) => s.toUpperCase())} filter
          not applied
        </small>
      )}
    </>
  );
}
function Tiles({
  items,
  open,
  setup,
}: {
  items: Metric[];
  open: (d: Drill) => void;
  setup: () => void;
}) {
  return (
    <dl className="perfCards">
      {items.map((m) => (
        <div key={m.key} data-metric={m.key}>
          <dt title={m.label}>{brief[m.key] || m.label}</dt>
          <dd>
            <Figure m={m} open={open} setup={setup} />
          </dd>
          <Notes m={m} />
        </div>
      ))}
    </dl>
  );
}
/** One mark per practice, or a plain ratio bar once there are too many to count. */
function Share({
  of,
  over,
  marks,
}: {
  of: number;
  over: number;
  marks: boolean;
}) {
  return (
    <span
      className={marks ? "perfMarks" : "perfRatio"}
      role="img"
      aria-label={of + " of " + plural(over, "practice")}
    >
      {marks ? (
        Array.from({ length: over }, (_, i) => (
          <i key={i} className={i < of ? "on" : ""} />
        ))
      ) : (
        <i style={{ width: (100 * of) / over + "%" }} />
      )}
    </span>
  );
}
function Conversion({
  items,
  open,
  setup,
}: {
  items: Metric[];
  open: (d: Drill) => void;
  setup: () => void;
}) {
  const largest = Math.max(0, ...items.map((m) => m.over || 0));
  const marks = largest <= MARKS;
  return (
    <section>
      <h2>Where practices drop off</h2>
      {!!largest && (
        <p className="perfNote">
          {marks
            ? "One square is one practice. Filled squares moved forward. "
            : "The filled part of each bar moved forward. "}
          Each row counts its own set of practices.
        </p>
      )}
      <dl className="perfSteps">
        {items.map((m) => (
          <div key={m.key} data-metric={m.key}>
            <dt>
              {steps[m.key][0]}
              <small>{steps[m.key][1]}</small>
              <Notes m={m} hide />
            </dt>
            <dd>
              {!!m.over && (
                <Share of={m.counted || 0} over={m.over} marks={marks} />
              )}
              <div>
                <Figure m={m} open={open} setup={setup} />
                {m.status === "ok" ? (
                  <small>
                    {m.counted} of {m.over}
                  </small>
                ) : (
                  m.status !== "unavailable" && <small>{m.message}</small>
                )}
              </div>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
function Activity({
  items,
  open,
  setup,
}: {
  items: Metric[];
  open: (d: Drill) => void;
  setup: () => void;
}) {
  return (
    <section>
      <h2>Activity</h2>
      <dl className="perfList">
        {items.map((m) => (
          <div key={m.key} data-metric={m.key}>
            <dt>
              {m.label}
              <Notes m={m} hide={m.key !== "cycle" && m.status === "ok"} />
            </dt>
            <dd>
              <Figure m={m} open={open} setup={setup} />
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
function Cell({
  info,
  cell,
  open,
  marks,
}: {
  info: Info;
  cell: Result;
  open: () => void;
  marks?: boolean;
}) {
  if (cell.status === "unavailable")
    return <span title="Needs more CRM fields">—</span>;
  return (
    <button onClick={open} title={cell.message || info.label}>
      <span>
        {cell.status === "unconfirmed"
          ? "Unconfirmed"
          : show(info.unit, cell.value)}
      </span>
      {info.unit === "rate" && !!cell.over && (
        <>
          <Share of={cell.counted || 0} over={cell.over} marks={!!marks} />
          {!marks && (
            <small>
              {cell.counted}/{cell.over}
            </small>
          )}
        </>
      )}
    </button>
  );
}
function Comparison({ d, open }: { d: Report; open: (x: Drill) => void }) {
  const [by, change] = useState<"rep" | "territory">("rep");
  const rows = by === "rep" ? d.reps : d.territories;
  const marks = rows.every((r) =>
    d.columns.every(
      (c) => c.unit !== "rate" || (r.cells[c.key].over || 0) <= CELL_MARKS,
    ),
  );
  return (
    <section>
      <div className="perfTitle">
        <h2>{by === "rep" ? "By rep" : "By territory"}</h2>
        <div className="perfSwitch" role="group" aria-label="Compare by">
          {(["rep", "territory"] as const).map((k) => (
            <button key={k} aria-pressed={by === k} onClick={() => change(k)}>
              {k === "rep" ? "Representatives" : "Territories"}
            </button>
          ))}
        </div>
      </div>
      {rows.length ? (
        <div className="tablewrap">
          <table className="perfTable">
            <thead>
              <tr>
                <th scope="col">{by === "rep" ? "Rep" : "Territory"}</th>
                {d.columns.map((c) => (
                  <th
                    scope="col"
                    key={c.key}
                    title={c.label + ". " + c.definition}
                  >
                    {columns[c.key] || c.label}
                  </th>
                ))}
                {by === "rep" && <th scope="col">First signature</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const title =
                  r.name ||
                  (by === "rep"
                    ? "No owner recorded"
                    : "No territory recorded");
                const drill = (metric: string) =>
                  open({ metric, [by]: r.id || NONE, title });
                const ramp = r.cells.ramp;
                return (
                  <tr key={r.id}>
                    <th scope="row">{title}</th>
                    {d.columns.map((c) => (
                      <td key={c.key}>
                        <Cell
                          info={c}
                          cell={r.cells[c.key]}
                          marks={marks}
                          open={() => drill(c.key)}
                        />
                      </td>
                    ))}
                    {by === "rep" && (
                      <td>
                        {!ramp || ramp.status === "unavailable" ? (
                          "—"
                        ) : (
                          <button onClick={() => drill("ramp")}>
                            {ramp.ramping
                              ? "Ramping"
                              : ramp.value !== null
                                ? show("weeks", ramp.value)
                                : ramp.missing
                                  ? "Unknown"
                                  : "—"}
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty
          message={
            by === "rep"
              ? "No representative records match these filters."
              : "No located records match these filters."
          }
        />
      )}
      <p className="perfNote">
        {by === "rep"
          ? "Signatures belong to the owner on the signature date. First signature is all time."
          : "Territory is the city of the practice location."}
      </p>
    </section>
  );
}
function PerformanceView({
  d,
  open,
  setup,
}: {
  d: Report;
  open: (x: Drill) => void;
  setup: () => void;
}) {
  const order = Object.keys(steps);
  const rates = d.funnel
    .filter((m) => steps[m.key])
    .sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key));
  const rest = d.funnel.filter((m) => !steps[m.key]);
  return (
    <>
      <Tiles items={d.kpis} open={open} setup={setup} />
      <div className="perfSplit">
        <Conversion items={rates} open={open} setup={setup} />
        <Activity items={[...d.period, ...rest]} open={open} setup={setup} />
      </div>
      <Comparison d={d} open={open} />
      <Definitions d={d} items={[...d.kpis, ...d.funnel, ...d.period]} />
    </>
  );
}
function Definitions({ d, items }: { d: Base; items: Metric[] }) {
  return (
    <details className="perfDefinitions">
      <summary>Metric definitions and data coverage</summary>
      <p>Days follow {d.timezone.replaceAll("_", " ")} time.</p>
      <dl>
        {items.map((m) => (
          <div key={m.key}>
            <dt>{m.label}</dt>
            <dd>
              {m.definition}
              {m.denominator && (
                <span>
                  <b>Denominator</b> {m.denominator}
                </span>
              )}
              <span>
                <b>Coverage</b>{" "}
                {m.status === "unavailable"
                  ? "Not available until its CRM fields are mapped."
                  : m.unknown !== undefined && m.status === "ok"
                    ? m.unknown
                      ? plural(m.unknown, "record") +
                        " could not be fully checked."
                      : "Every open opportunity was checked."
                    : m.missing === undefined
                      ? m.message + "."
                      : m.usable +
                        " of " +
                        plural((m.usable || 0) + m.missing, "record") +
                        " usable." +
                        (m.coverage || [])
                          .map((c) => " " + c.note + ": " + c.count + ".")
                          .join("")}
              </span>
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

function Records({
  drill,
  params,
  close,
}: {
  drill: Drill;
  params: Query;
  close: () => void;
}) {
  const { title, ...extra } = drill;
  const search = new URLSearchParams({ ...params, ...extra }).toString();
  const [limit, more] = useState(100);
  const q = useQuery({
    queryKey: ["performance", "records", search],
    queryFn: () =>
      api<Metric & { items: Item[] }>(route + "/records?" + search),
  });
  const d = q.data;
  const rows = d?.items.slice(0, limit) || [];
  return (
    <Dialog
      drawer
      title={(d?.label || "Records") + (title ? " · " + title : "")}
      close={close}
    >
      <div className="detail perfRecords">
        <ErrorLine error={q.error} />
        {q.isLoading && <Empty message="Loading records…" />}
        {d && (
          <>
            <div className="perfTotal">
              <strong>{show(d.unit, d.value)}</strong>
              <span>
                {basis(d) || d.message}
                <small>{span(d)}</small>
              </span>
            </div>
            <p>{d.definition}</p>
            {d.denominator && (
              <p>
                <b>Denominator</b> {d.denominator}
              </p>
            )}
            {!!d.ignored.length && (
              <p className="perfWarn">
                This metric does not use the {d.ignored.join(" or ")} filter.
              </p>
            )}
            {!d.items.length && <Empty message="No contributing records." />}
            {rows.map((r, i) => (
              <Fragment key={r.resource + r.id + r.role}>
                {rows[i - 1]?.role !== r.role && (
                  <h3>
                    {roles[r.role]}
                    <small>
                      {d.items.filter((x) => x.role === r.role).length}
                    </small>
                  </h3>
                )}
                <div className="perfRecord" data-role={r.role}>
                  <div>
                    <b>{r.name}</b>
                    <small>
                      {[
                        kinds[r.resource] + " " + r.id,
                        r.branch,
                        r.resource !== "representatives" &&
                          (r.owner || "No owner"),
                        r.territory,
                        r.channel,
                        r.partner && "Via " + r.partner,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                    {r.note && <small className="why">{r.note}</small>}
                  </div>
                  <div>
                    {r.value !== null && (
                      <b>
                        {d.unit === "money"
                          ? money({ currency: r.currency, cents: r.value })
                          : show(d.unit, r.value)}
                      </b>
                    )}
                    {r.dates.map((x) => (
                      <small key={x.label}>
                        {x.label} {day(x.date, true)}
                      </small>
                    ))}
                    <Source href={r.link} />
                  </div>
                </div>
              </Fragment>
            ))}
            {d.items.length > limit && (
              <button className="outline" onClick={() => more(limit + 200)}>
                Show more of {d.items.length.toLocaleString()} records
              </button>
            )}
          </>
        )}
      </div>
    </Dialog>
  );
}
function Source({ href }: { href: string | null }) {
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer">
      Open in CRM
      <ExternalLink />
    </a>
  ) : null;
}

const lanes = ["Act now", "Demos coming up", "Going quiet", "Nothing flagged"];
function lane(r: Deal) {
  const first = r.flags[0]?.type;
  if (!first) return 3;
  if (first === "upcoming_demo") return 1;
  return first === "missing_owner" || first === "overdue" ? 0 : 2;
}
function tone(type: string) {
  return type === "missing_owner" || type === "overdue"
    ? "red"
    : type === "upcoming_demo"
      ? "blue"
      : "amber";
}
function age(d: Pipeline, r: Deal) {
  if (!r.stage_since) return null;
  const days = since(r.stage_since, d.today);
  const limit = d.thresholds.stage_limits[r.stage] ?? d.thresholds.stage_days;
  return { days, limit };
}
function timeline(d: Pipeline, r: Deal) {
  const kind = r.last_kind || "activity";
  const events: [string | null, string][] = [
    [r.opened, "Opened"],
    [r.stage_since, "Entered " + r.stage],
    [r.last_activity, "Last touch, " + kind],
    [d.today, "Today"],
    [r.next_due, "Task due"],
    [r.next_demo, "Demo"],
  ];
  const days: { date: string; labels: string[] }[] = [];
  for (const [date, text] of events) {
    if (!date) continue;
    const same = text !== "Today" && days.find((x) => x.date === date);
    if (same && !same.labels.includes("Today"))
      same.labels.push(text.replace(/^./, (c) => c.toLowerCase()));
    else days.push({ date, labels: [text] });
  }
  return days.sort((a, b) => a.date.localeCompare(b.date));
}
function DealDetail({
  d,
  r,
  position,
  alone,
  move,
  settings,
}: {
  d: Pipeline;
  r: Deal;
  position: string;
  alone: boolean;
  move: (by: number) => void;
  settings: () => void;
}) {
  const owned = d.rules.some(
    (x) => x.key === "missing_owner" && x.status === "ok",
  );
  return (
    <div className="perfDeal">
      <div className="perfTitle">
        <small aria-live="polite">{position}</small>
        <div className="rowline">
          <button className="outline" disabled={alone} onClick={() => move(-1)}>
            Previous
          </button>
          <button className="outline" disabled={alone} onClick={() => move(1)}>
            Next
          </button>
        </div>
      </div>
      <div>
        <h2>{r.name}</h2>
        <p>
          {[r.branch, r.territory, r.channel].filter(Boolean).join(" · ") ||
            "No location recorded"}
          <br />
          {r.owner
            ? "Owned by " + r.owner
            : owned
              ? "No owner"
              : "Owner not available"}
        </p>
      </div>
      <div className="perfAction">
        <small>Suggested next action</small>
        <b>{r.flags[0]?.action || "Nothing needed right now."}</b>
        {r.link ? (
          <a
            className="primary"
            href={r.link}
            target="_blank"
            rel="noopener noreferrer"
          >
            Open in CRM
            <ExternalLink />
          </a>
        ) : (
          <button className="outline" onClick={settings}>
            Add CRM record links
          </button>
        )}
      </div>
      <div>
        <h3>Why it is here</h3>
        <ul>
          {r.flags.map((f) => (
            <li key={f.type}>
              <i className={"perfDot " + tone(f.type)} />
              {f.reason}
            </li>
          ))}
          {!r.flags.length && <li>No exceptions found</li>}
        </ul>
      </div>
      <div>
        <h3>Timeline</h3>
        <ol>
          {timeline(d, r).map((x) => (
            <li
              key={x.date + x.labels[0]}
              aria-current={x.labels[0] === "Today" ? "date" : undefined}
            >
              <time dateTime={x.date}>
                {day(x.date, x.date.slice(0, 4) !== d.today.slice(0, 4))}
              </time>
              <span>{x.labels.join(", ")}</span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
function PipelineView({
  d,
  focus,
  update,
  heading,
  settings,
}: {
  d: Pipeline;
  focus: string;
  update: SetQuery;
  heading: (title: ReactNode, sub: string, extra?: ReactNode) => ReactNode;
  settings: () => void;
}) {
  const [by, group] = useState<"urgency" | "rep">("urgency");
  const [picked, pick] = useState("");
  const [sheet, expand] = useState(false);
  const ready = (key: string) =>
    d.rules.some((r) => r.key === key && r.status === "ok");
  const lead = (r: Deal) => r.flags.find((f) => f.type === focus) || r.flags[0];
  const rows = d.items.filter((r) =>
    focus === "all"
      ? true
      : focus
        ? r.flags.some((f) => f.type === focus)
        : r.flags.length,
  );
  const unowned = ready("missing_owner") ? "No owner" : "Owner not available";
  const names =
    by === "urgency"
      ? lanes
      : [
          unowned,
          ...[...new Set(rows.flatMap((r) => r.owner || []))].sort((a, b) =>
            a.localeCompare(b),
          ),
        ];
  const groups = names
    .map((name, i) => ({
      name,
      rows: rows.filter((r) =>
        by === "urgency" ? lane(r) === i : (r.owner || unowned) === name,
      ),
    }))
    .filter((g) => g.rows.length);
  // The side panel walks deals in the order the groups show them.
  const flat = groups.flatMap((g) => g.rows);
  const at = Math.max(
    0,
    flat.findIndex((r) => r.id === picked),
  );
  const current = flat[at];
  const flagged = d.items.filter((r) => r.flags.length).length;
  const urgent = d.items.filter((r) => lane(r) === 0).length;
  const rule = d.rules.find((r) => r.key === focus);
  const off = d.rules.filter((r) => r.status !== "ok");
  const unknown = d.rules.filter((r) => r.unknown);
  const calm = ["missing_owner", "overdue"].every(
    (k) => ready(k) && !unknown.some((r) => r.key === k),
  );
  const activities = d.setup.resources.some(
    (x) => x.key === "activities" && x.populated,
  );
  const chip = (key: string, label: string, n: number | string) => (
    <button
      key={key}
      aria-pressed={focus === key}
      onClick={() => update({ focus: key })}
    >
      {label}
      <span>{n}</span>
    </button>
  );
  const choose = (id: string) => {
    pick(id);
    // Too narrow for a side panel, so show the same detail in a drawer.
    if (window.matchMedia("(max-width: 1180px)").matches) expand(true);
  };
  const detail = current && (
    <DealDetail
      d={d}
      r={current}
      position={at + 1 + " of " + flat.length}
      alone={flat.length < 2}
      move={(n) => pick(flat[(at + n + flat.length) % flat.length].id)}
      settings={() => {
        expand(false);
        settings();
      }}
    />
  );
  return (
    <div className={"perfReview" + (current ? "" : " alone")}>
      <div className="perfBody">
        {heading(
          urgent
            ? count(urgent, "deal") +
                (urgent === 1 ? " needs" : " need") +
                " action now"
            : calm
              ? "Nothing needs action now"
              : "Pipeline review",
          plural(d.items.length, "open deal") +
            " as of " +
            day(d.today, true) +
            ".",
          !!rows.length && (
            <button
              className="outline"
              onClick={() => group(by === "urgency" ? "rep" : "urgency")}
            >
              Group by {by === "urgency" ? "rep" : "urgency"}
            </button>
          ),
        )}
        <div className="perfChips" role="group" aria-label="Exception type">
          {chip("", "Needs review", flagged)}
          {d.rules
            .filter((r) => r.status === "ok")
            .map((r) =>
              chip(r.key, checks[r.key] || r.label, r.value as number),
            )}
          {(flagged < d.items.length || focus === "all") &&
            chip("all", "All open", d.items.length)}
        </div>
        {rule && <p className="perfNote">{rule.definition}</p>}
        {!!(off.length || unknown.length || d.setup.unclassified) && (
          <div className="perfWarn">
            {!!off.length && (
              <p>
                Not checked: {off.map((r) => r.label.toLowerCase()).join(", ")}.
                These need more CRM data, so an empty list does not clear them.
              </p>
            )}
            {unknown.map((r) => (
              <p key={r.key}>
                {r.label}: {plural(r.unknown, "deal")} could not be fully
                checked because dates are missing.
              </p>
            ))}
            {!!d.setup.unclassified && (
              <p>
                Deals with an unmapped stage: {d.setup.unclassified}. Map the
                stage in CRM settings to include them.
              </p>
            )}
          </div>
        )}
        {rows.length ? (
          <div className="tablewrap perfDeals">
            {groups.map((g) => (
              <table className="perfTable" key={g.name}>
                <thead>
                  <tr>
                    <th scope="col">
                      <b>{g.name}</b> <span>{g.rows.length}</span>
                    </th>
                    <th scope="col">Main reason</th>
                    <th scope="col">Time in stage</th>
                    <th scope="col">Last touch</th>
                    <th scope="col">Owner</th>
                  </tr>
                </thead>
                <tbody>
                  {g.rows.map((r) => {
                    const first = lead(r);
                    const stay = age(d, r);
                    const idle =
                      r.last_activity && since(r.last_activity, d.today);
                    return (
                      <tr
                        key={r.id}
                        className={r === current ? "on" : ""}
                        onClick={() => choose(r.id)}
                      >
                        <th scope="row">
                          <button aria-pressed={r === current}>
                            {r.name}
                            <small>
                              {[r.branch, r.territory]
                                .filter(Boolean)
                                .join(" · ") || "No location"}
                            </small>
                          </button>
                        </th>
                        <td>
                          {first ? (
                            <span className="perfReason">
                              <i className={"perfDot " + tone(first.type)} />
                              <span title={first.reason}>{first.reason}</span>
                              {r.flags.length > 1 && (
                                <small
                                  title={r.flags.length - 1 + " more reasons"}
                                >
                                  +{r.flags.length - 1}
                                </small>
                              )}
                            </span>
                          ) : (
                            <small>No exceptions found</small>
                          )}
                        </td>
                        <td>
                          {r.stage}
                          {stay ? (
                            <>
                              , {stay.days}d
                              <span
                                className={
                                  "perfStay" +
                                  (stay.days > stay.limit ? " over" : "")
                                }
                                title={"Limit " + plural(stay.limit, "day")}
                              >
                                <i
                                  style={{
                                    width:
                                      Math.min(
                                        100,
                                        (50 * stay.days) / stay.limit,
                                      ) + "%",
                                  }}
                                />
                              </span>
                            </>
                          ) : (
                            <small>Time not available</small>
                          )}
                        </td>
                        <td
                          className={
                            r.flags.some((f) => f.type === "inactive")
                              ? "late"
                              : ""
                          }
                        >
                          {idle === null ? (
                            <small>
                              {activities ? "None recorded" : "Not available"}
                            </small>
                          ) : idle ? (
                            idle + "d ago"
                          ) : (
                            "Today"
                          )}
                        </td>
                        <td>
                          {r.owner ||
                            (ready("missing_owner") ? (
                              <span className="perfNone">No owner</span>
                            ) : (
                              <small>Not available</small>
                            ))}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ))}
          </div>
        ) : (
          <Empty
            message={
              !d.rules.some((r) => r.status === "ok")
                ? "Pipeline checks need opportunity stages from the CRM. Open Data setup to see what is missing."
                : !d.items.length
                  ? "No open deals match these filters."
                  : off.length
                    ? "Nothing was found by the checks that could run."
                    : "Nothing needs review under these filters."
            }
          />
        )}
        {rows.some((r) => r.stage_since) && (
          <p className="perfNote">
            The tick on each bar marks the stage limit,{" "}
            {plural(d.thresholds.stage_days, "day")}
            {Object.keys(d.thresholds.stage_limits).length
              ? " unless a stage has its own."
              : "."}
          </p>
        )}
        <Definitions d={d} items={d.rules} />
      </div>
      {detail && (
        <section className="perfSide" aria-label="Selected deal">
          {detail}
        </section>
      )}
      {detail && sheet && (
        <Dialog drawer title="Selected deal" close={() => expand(false)}>
          <div className="detail">{detail}</div>
        </Dialog>
      )}
    </div>
  );
}
function PartnersView({
  d,
  open,
  setup,
}: {
  d: Partners;
  open: (x: Drill) => void;
  setup: () => void;
}) {
  const words: Query = {
    active: "Active",
    inactive: "Inactive",
    unknown: "Unknown",
  };
  return (
    <>
      <Tiles items={d.totals} open={open} setup={setup} />
      <section>
        <h2>By partner</h2>
        {d.items.length ? (
          <div className="tablewrap">
            <table className="perfTable">
              <thead>
                <tr>
                  <th scope="col">Partner</th>
                  <th scope="col">Status</th>
                  {d.columns.map((c) => (
                    <th
                      scope="col"
                      key={c.key}
                      title={c.label + ". " + c.definition}
                    >
                      {columns[c.key] || c.label}
                    </th>
                  ))}
                  <th scope="col">Last introduction</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={r.id}>
                    <th scope="row">
                      {r.name}
                      <Source href={r.link} />
                    </th>
                    <td>
                      <span className={"perfStatus " + r.status}>
                        {words[r.status]}
                      </span>
                    </td>
                    {d.columns.map((c) => (
                      <td key={c.key}>
                        <Cell
                          info={c}
                          cell={r.cells[c.key]}
                          open={() =>
                            open({
                              metric: c.key,
                              partner: r.id,
                              title: r.name,
                            })
                          }
                        />
                      </td>
                    ))}
                    <td>{day(r.last_introduction, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty message="No partners synced yet. Map channel partners and introductions to track them." />
        )}
        <p className="perfNote">
          Active means the partner brought an opportunity last quarter. Status
          ignores filters. Each opportunity is credited to one partner, the
          first to introduce it. Ties are credited to neither.
        </p>
      </section>
      <Definitions d={d} items={d.totals} />
    </>
  );
}

function SettingsDialog({ close }: { close: () => void }) {
  const client = useQueryClient();
  const q = useQuery({
    queryKey: ["performance", "settings"],
    queryFn: () =>
      api<{
        settings: Preferences;
        stages: Record<string, string | null>;
        editable: boolean;
      }>(route + "/settings"),
    staleTime: 0,
    gcTime: 0,
  });
  const save = useMutation({
    mutationFn: (body: Preferences) => api(route + "/settings", "PUT", body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["performance"] });
      close();
    },
  });
  const s = q.data?.settings;
  const stages = Object.entries(q.data?.stages || {});
  const active = stages.filter(([, v]) => v === "open");
  function submit(form: FormData) {
    const n = (k: string) => Number(form.get(k));
    save.mutate({
      inactive_days: n("inactive_days"),
      stage_days: n("stage_days"),
      overdue_grace_days: n("overdue_grace_days"),
      demo_window_days: n("demo_window_days"),
      timezone: String(form.get("timezone")).trim(),
      qualified_stages: form.getAll("qualified").map(String),
      stage_limits: Object.fromEntries(
        active
          .filter(([k]) => form.get("limit:" + k))
          .map(([k]) => [k, n("limit:" + k)]),
      ),
      links: Object.fromEntries(
        ["opportunities", "organizations", "partners"].map((k) => [
          k,
          String(form.get("link:" + k)).trim(),
        ]),
      ),
    });
  }
  return (
    <Dialog title="Review settings" close={close}>
      {!s ? (
        <div className="dialogbody">
          <ErrorLine error={q.error} />
          {q.isLoading && "Loading settings…"}
        </div>
      ) : (
        <form
          className="dialogbody perfSettings"
          onSubmit={(e) => {
            e.preventDefault();
            submit(new FormData(e.currentTarget));
          }}
        >
          <div className="two">
            {(
              [
                ["inactive_days", "Inactive after (days)", 1, 365],
                ["stage_days", "Stage limit (days)", 1, 365],
                ["overdue_grace_days", "Overdue grace (days)", 0, 60],
                ["demo_window_days", "Upcoming demo window (days)", 1, 60],
              ] as const
            ).map(([k, label, min, max]) => (
              <label key={k}>
                {label}
                <input
                  name={k}
                  type="number"
                  required
                  min={min}
                  max={max}
                  defaultValue={s[k]}
                />
              </label>
            ))}
          </div>
          <label>
            Reporting time zone
            <input name="timezone" required defaultValue={s.timezone} />
          </label>
          {!!active.length && (
            <fieldset>
              <legend>Limits for single stages</legend>
              <div className="two">
                {active.map(([k]) => (
                  <label key={k}>
                    {k}
                    <input
                      name={"limit:" + k}
                      type="number"
                      min={1}
                      max={365}
                      placeholder={"Default, " + s.stage_days}
                      defaultValue={s.stage_limits[k]}
                    />
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <fieldset>
            <legend>Stages that count as qualified</legend>
            {stages.length ? (
              stages.map(([k]) => (
                <label className="check" key={k}>
                  <input
                    type="checkbox"
                    name="qualified"
                    value={k}
                    defaultChecked={s.qualified_stages.includes(k)}
                  />
                  {k}
                </label>
              ))
            ) : (
              <small>Map CRM stages first.</small>
            )}
          </fieldset>
          <fieldset>
            <legend>CRM record links (optional)</legend>
            <small>
              Paste a record address and replace its ID with {"{id}"}.
            </small>
            {["opportunities", "organizations", "partners"].map((k) => (
              <label key={k}>
                {k[0].toUpperCase() + k.slice(1)}
                <input
                  name={"link:" + k}
                  placeholder="https://…/{id}"
                  defaultValue={s.links[k]}
                />
              </label>
            ))}
          </fieldset>
          <ErrorLine error={save.error} />
          <footer>
            <button type="button" onClick={close}>
              Cancel
            </button>
            <button className="primary" disabled={save.isPending}>
              Save settings
            </button>
          </footer>
        </form>
      )}
    </Dialog>
  );
}

function range(q: Query): Query {
  const now = new Date();
  const quarter = 3 * Math.floor(now.getMonth() / 3);
  const at = (m: number, d: number) => iso(new Date(now.getFullYear(), m, d));
  if (q.period === "last")
    return { start: at(quarter - 3, 1), end: at(quarter, 0) };
  if (q.period === "days")
    return { start: at(now.getMonth(), now.getDate() - 89) };
  if (q.period === "year") return { start: at(0, 1) };
  if (q.period === "custom")
    return Object.fromEntries(
      ["start", "end"].filter((k) => q[k]).map((k) => [k, q[k]]),
    );
  return {};
}
export default function Performance({
  q,
  update,
  connect,
}: {
  q: Query;
  update: SetQuery;
  connect: () => void;
}) {
  const view = views[q.tab] ? q.tab : "performance";
  const [drill, open] = useState<Drill | null>(null);
  const [dialog, popup] = useState("");
  const params: Query = range(q);
  for (const k of ["rep", "territory", "channel"]) if (q[k]) params[k] = q[k];
  const path =
    (view === "performance" ? "" : "/" + view) +
    "?" +
    new URLSearchParams(params);
  const result = useQuery({
    queryKey: ["performance", view, path],
    queryFn: () => api<Base>(route + path),
    placeholderData: (previous, query) =>
      query?.queryKey[1] === view ? keepPreviousData(previous) : undefined,
    retry: false,
  });
  const d = result.data;
  const filtered = ["rep", "territory", "channel"].some((k) => q[k]);
  const waiting = d?.setup.metrics.filter((m) => !m.ready).length || 0;
  const setup = () => popup("setup");
  const pick = (k: string, label: string, options: [string, string][]) => (
    <label key={k}>
      <span>{label}</span>
      <select
        aria-label={label}
        value={q[k] || ""}
        onChange={(e) => update({ [k]: e.target.value })}
      >
        <option value="">All</option>
        {options.map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
        <option value={NONE}>Not recorded</option>
      </select>
    </label>
  );
  const dates = d && day(d.start) + " to " + day(d.end);
  const heading = (title: ReactNode, sub: ReactNode, extra?: ReactNode) => (
    <div className="perfHeading">
      <div>
        <h1>{title}</h1>
        <p>
          {sub}
          {d?.state === "ready" && (
            <>
              {" "}
              Synced{" "}
              {new Date(d.last_sync!).toLocaleString("en-US", {
                month: "short",
                day: "numeric",
                hour: "numeric",
                minute: "2-digit",
              })}
              .
            </>
          )}
        </p>
      </div>
      {d?.state === "ready" && (
        <div className="rowline">
          {extra}
          {!!waiting && (
            <button className="outline" onClick={setup}>
              Data setup, {waiting} to unlock
            </button>
          )}
          <button className="outline" onClick={() => popup("settings")}>
            Review settings
          </button>
        </div>
      )}
    </div>
  );
  /** The finding, then its period in a quieter tone. */
  function headline() {
    const [key, items] =
      view === "partners"
        ? (["active_partners", (d as Partners).totals] as const)
        : (["signed", (d as Report).period] as const);
    const m = items.find((x) => x.key === key);
    if (m?.status !== "ok")
      return view === "partners"
        ? "Channel partners"
        : "Commercial performance";
    const n = m.value as number;
    return view === "partners" ? (
      <>
        {count(n, "partner")} brought in business{" "}
        <span>in {span(m).split(",")[0]}</span>
      </>
    ) : (
      <>
        {count(n, "practice")} signed{" "}
        <span>{spoken[q.period || "quarter"] || "from " + dates}</span>
      </>
    );
  }
  const body = view === "partners" ? "totals" : "kpis";
  return (
    <div className="explorer scroll perf">
      {d?.state === "ready" && (
        <div className="perfBar">
          <div className="perfTabs" role="group" aria-label="View">
            {Object.entries(views).map(([k, v]) => (
              <button
                key={k}
                aria-pressed={view === k}
                onClick={() =>
                  update({ tab: k === "performance" ? "" : k, focus: "" })
                }
              >
                {v}
              </button>
            ))}
          </div>
          <div className="perfFilters">
            {view !== "pipeline" && (
              <label>
                <span>Dates</span>
                <select
                  aria-label="Date range"
                  value={q.period || "quarter"}
                  onChange={(e) =>
                    update({
                      period:
                        e.target.value === "quarter" ? "" : e.target.value,
                      start: e.target.value === "custom" ? d.start : "",
                      end: e.target.value === "custom" ? d.end : "",
                    })
                  }
                >
                  {Object.entries(periods).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {view !== "pipeline" &&
              q.period === "custom" &&
              ["start", "end"].map((k) => (
                <input
                  key={k}
                  type="date"
                  aria-label={k === "start" ? "Start date" : "End date"}
                  max={d.today}
                  value={q[k] || ""}
                  onChange={(e) => update({ [k]: e.target.value }, true)}
                />
              ))}
            {pick(
              "rep",
              "Rep",
              d.options.rep.map((r) => [r.id, r.name]),
            )}
            {pick(
              "territory",
              "Territory",
              d.options.territory.map((v) => [v, v]),
            )}
            {pick(
              "channel",
              "Channel",
              d.options.channel.map((v) => [v, v]),
            )}
            {filtered && (
              <button
                className="textLink"
                onClick={() => update({ rep: "", territory: "", channel: "" })}
              >
                <X />
                Clear
              </button>
            )}
          </div>
        </div>
      )}
      {d?.state === "ready" && (d.last_failed || !d.connected) && (
        <p className="perfWarn perfStale">
          {d.last_failed
            ? "The latest sync did not finish. "
            : "The CRM is disconnected. "}
          These figures come from the last completed sync.{" "}
          <button className="textLink" onClick={connect}>
            Open CRM connection
            <ChevronRight />
          </button>
        </p>
      )}
      {d?.state === "ready" && view === "pipeline" && "rules" in d ? (
        <PipelineView
          d={d as Pipeline}
          focus={q.focus || ""}
          update={update}
          heading={heading}
          settings={() => popup("settings")}
        />
      ) : (
        <div className="perfBody">
          {d?.state === "ready" && body in d
            ? heading(headline(), dates + ", unless a figure says otherwise.")
            : heading(
                "Commercial performance",
                "Sales results and weekly pipeline review",
              )}
          <ErrorLine error={result.error} />
          {result.isLoading && <Empty message="Loading performance…" />}
          {d && d.state !== "ready" && <Welcome d={d} connect={connect} />}
          {d?.state === "ready" && "kpis" in d && (
            <PerformanceView d={d as Report} open={open} setup={setup} />
          )}
          {d?.state === "ready" && "totals" in d && (
            <PartnersView d={d as Partners} open={open} setup={setup} />
          )}
        </div>
      )}
      {drill && (
        <Records drill={drill} params={params} close={() => open(null)} />
      )}
      {dialog === "settings" && <SettingsDialog close={() => popup("")} />}
      {dialog === "setup" && d && (
        <Dialog drawer title="Data setup" close={() => popup("")}>
          <div className="detail">
            <Setups setup={d.setup} compact />
            <button className="primary" onClick={connect}>
              <Cable />
              Open CRM settings
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
