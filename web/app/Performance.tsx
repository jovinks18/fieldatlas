"use client";
import { Fragment, useState } from "react";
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
  SlidersHorizontal,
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

function Tiles({
  items,
  open,
  lead,
  setup,
}: {
  items: Metric[];
  open: (d: Drill) => void;
  lead?: boolean;
  setup: () => void;
}) {
  return (
    <dl className={lead ? "founderMetrics perfLead" : "perfTiles"}>
      {items.map((m) => (
        <div key={m.key} data-metric={m.key}>
          <dt>{m.label}</dt>
          <dd
            className={
              ["unavailable", "unconfirmed"].includes(m.status)
                ? "none words"
                : m.value === null
                  ? "none"
                  : ""
            }
          >
            {m.status === "unavailable" ? (
              <button onClick={setup}>Not available</button>
            ) : (
              <button
                aria-label={
                  m.label + ", " + show(m.unit, m.value) + ". Show records"
                }
                onClick={() => open({ metric: m.key })}
              >
                {m.status === "unconfirmed"
                  ? "Unconfirmed"
                  : show(m.unit, m.value)}
              </button>
            )}
          </dd>
          {m.status === "unavailable" ? (
            <small>Needs more CRM fields</small>
          ) : (
            <>
              {basis(m) && <small>{basis(m)}</small>}
              <small>{span(m)}</small>
              {!!m.missing && (
                <small className="partial">
                  {plural(m.missing, "record")} missing data
                </small>
              )}
              {!!m.ignored.length && (
                <small className="partial">
                  {m.ignored
                    .join(" and ")
                    .replace(/^./, (s) => s.toUpperCase())}{" "}
                  filter not applied
                </small>
              )}
            </>
          )}
        </div>
      ))}
    </dl>
  );
}
function Cell({
  info,
  cell,
  open,
}: {
  info: Info;
  cell: Result;
  open: () => void;
}) {
  if (cell.status === "unavailable")
    return <span title="Needs more CRM fields">—</span>;
  const base = info.unit === "rate" && !!cell.over;
  return (
    <button onClick={open} title={cell.message || info.label}>
      {cell.status === "unconfirmed"
        ? "Unconfirmed"
        : show(info.unit, cell.value)}
      {base && (
        <small>
          {cell.counted}/{cell.over}
        </small>
      )}
    </button>
  );
}
function Comparison({ d, open }: { d: Report; open: (x: Drill) => void }) {
  const [by, change] = useState<"rep" | "territory">("rep");
  const rows = by === "rep" ? d.reps : d.territories;
  return (
    <section className="perfSection">
      <div className="between">
        <h2>Compare</h2>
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
                <th>{by === "rep" ? "Representative" : "Territory"}</th>
                {d.columns.map((c) => (
                  <th key={c.key} title={c.definition}>
                    {c.label}
                  </th>
                ))}
                {by === "rep" && <th>First signature</th>}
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
                    <td>{title}</td>
                    {d.columns.map((c) => (
                      <td key={c.key}>
                        <Cell
                          info={c}
                          cell={r.cells[c.key]}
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
function Definitions({ items }: { items: Metric[] }) {
  return (
    <details className="panel scopeNote perfDefinitions">
      <summary>Metric definitions and data coverage</summary>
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

function PipelineView({
  d,
  focus,
  update,
}: {
  d: Pipeline;
  focus: string;
  update: SetQuery;
}) {
  const rows = d.items.filter((r) =>
    focus === "all"
      ? true
      : focus
        ? r.flags.some((f) => f.type === focus)
        : r.flags.length,
  );
  const flagged = d.items.filter((r) => r.flags.length).length;
  const rule = d.rules.find((r) => r.key === focus);
  const off = d.rules.filter((r) => r.status !== "ok");
  const unknown = d.rules.filter((r) => r.unknown);
  const chip = (key: string, label: string, count: number | string) => (
    <button
      key={key}
      aria-pressed={focus === key}
      onClick={() => update({ focus: key })}
    >
      {label}
      <b>{count}</b>
    </button>
  );
  return (
    <>
      <div className="perfChips" role="group" aria-label="Exception type">
        {chip("", "Needs review", flagged)}
        {d.rules
          .filter((r) => r.status === "ok")
          .map((r) => chip(r.key, r.label, r.value as number))}
        {chip("all", "All open", d.items.length)}
      </div>
      <p className="perfNote">
        {rule?.definition ||
          "Open opportunities as of " +
            day(d.today, true) +
            ". The date range does not apply here."}
      </p>
      {rows.length ? (
        <div className="tablewrap">
          <table className="perfTable perfDeals">
            <thead>
              <tr>
                <th>Practice</th>
                <th>Why it is here</th>
                <th>Suggested next action</th>
                <th>Owner</th>
                <th>Last activity</th>
                <th>Dates</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const flags = focus
                  ? [...r.flags].sort(
                      (a, b) => +(b.type === focus) - +(a.type === focus),
                    )
                  : r.flags;
                return (
                  <tr key={r.id}>
                    <td>
                      <b>{r.name}</b>
                      <small>
                        {[r.branch, r.territory, r.channel]
                          .filter(Boolean)
                          .join(" · ") || "No location recorded"}
                      </small>
                      <Source href={r.link} />
                    </td>
                    <td>
                      {flags.map((f) => (
                        <span className={"perfFlag " + f.type} key={f.type}>
                          {f.reason}
                        </span>
                      ))}
                      {!flags.length && <small>No exceptions found</small>}
                    </td>
                    <td>{flags[0]?.action || "—"}</td>
                    <td>{r.owner || <em>No owner</em>}</td>
                    <td>
                      {r.last_activity ? (
                        <>
                          {day(r.last_activity)}
                          <small className="cap">{r.last_kind}</small>
                        </>
                      ) : (
                        <small>
                          {d.setup.resources.some(
                            (x) => x.key === "activities" && x.populated,
                          )
                            ? "None recorded"
                            : "Not available"}
                        </small>
                      )}
                    </td>
                    <td className="perfDates">
                      <small>
                        {r.stage}
                        {r.stage_since && " since " + day(r.stage_since)}
                      </small>
                      {r.next_due && <small>Task due {day(r.next_due)}</small>}
                      {r.next_demo && <small>Demo {day(r.next_demo)}</small>}
                      {r.opened && <small>Opened {day(r.opened)}</small>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty
          message={
            !d.rules.some((r) => r.status === "ok")
              ? "Pipeline checks need opportunity stages from the CRM. Open Data setup to see what is missing."
              : !d.items.length
                ? "No open opportunities match these filters."
                : off.length
                  ? "Nothing was found by the checks that could run."
                  : "Nothing needs review under these filters."
          }
        />
      )}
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
              {r.label}: {plural(r.unknown, "opportunity").replace("ys", "ies")}{" "}
              could not be fully checked because dates are missing.
            </p>
          ))}
          {!!d.setup.unclassified && (
            <p>
              Opportunities with an unmapped stage: {d.setup.unclassified}. Map
              the stage in CRM settings to include them.
            </p>
          )}
        </div>
      )}
      <Definitions items={d.rules} />
    </>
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
      <section className="perfSection">
        <h2>Partners</h2>
        {d.items.length ? (
          <div className="tablewrap">
            <table className="perfTable">
              <thead>
                <tr>
                  <th>Partner</th>
                  <th>Status</th>
                  {d.columns.map((c) => (
                    <th key={c.key} title={c.definition}>
                      {c.label}
                    </th>
                  ))}
                  <th>Last introduction</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.name}
                      <Source href={r.link} />
                    </td>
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
      <Definitions items={d.totals} />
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
  return (
    <div className="explorer scroll founder perf">
      <div className="founderBody">
        <div className="between founderHeading">
          <div>
            <h1>Commercial performance</h1>
            <p className="planScope">
              {d?.state === "ready" ? (
                <>
                  Synced {new Date(d.last_sync!).toLocaleString()}
                  <span>·</span>Days in {d.timezone.replace("_", " ")} time
                </>
              ) : (
                "Sales results and weekly pipeline review"
              )}
            </p>
          </div>
          {d?.state === "ready" && (
            <div className="rowline">
              {!!waiting && (
                <button className="outline" onClick={setup}>
                  <CircleDashed />
                  Data setup · {waiting} to unlock
                </button>
              )}
              <button className="outline" onClick={() => popup("settings")}>
                <SlidersHorizontal />
                Review settings
              </button>
            </div>
          )}
        </div>
        <ErrorLine error={result.error} />
        {result.isLoading && <Empty message="Loading performance…" />}
        {d && d.state !== "ready" && <Welcome d={d} connect={connect} />}
        {d?.state === "ready" && (
          <>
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
                    onClick={() =>
                      update({ rep: "", territory: "", channel: "" })
                    }
                  >
                    <X />
                    Clear
                  </button>
                )}
              </div>
            </div>
            {(d.last_failed || !d.connected) && (
              <p className="perfWarn">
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
            {view === "performance" && "kpis" in d && (
              <>
                <Tiles
                  lead
                  items={(d as Report).kpis}
                  open={open}
                  setup={setup}
                />
                <section className="perfSection">
                  <h2>Conversion</h2>
                  <Tiles
                    items={(d as Report).funnel}
                    open={open}
                    setup={setup}
                  />
                </section>
                <section className="perfSection">
                  <h2>Activity in this period</h2>
                  <Tiles
                    items={(d as Report).period}
                    open={open}
                    setup={setup}
                  />
                </section>
                <Comparison d={d as Report} open={open} />
                <Definitions
                  items={[
                    ...(d as Report).kpis,
                    ...(d as Report).funnel,
                    ...(d as Report).period,
                  ]}
                />
              </>
            )}
            {view === "pipeline" && "rules" in d && (
              <PipelineView
                d={d as Pipeline}
                focus={q.focus || ""}
                update={update}
              />
            )}
            {view === "partners" && "totals" in d && (
              <PartnersView d={d as Partners} open={open} setup={setup} />
            )}
          </>
        )}
      </div>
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
