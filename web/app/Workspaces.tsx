import { Next, ReadinessGroup, SalesView, suggestion } from "./Sales";
import { Fragment, ReactNode, useEffect, useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ColumnDef,
  VisibilityState,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Columns3,
  Trash2,
} from "lucide-react";
import {
  Site,
  SetQuery,
  Query,
  api,
  nice,
  Fit,
  Status,
  Empty,
  Info,
  labels,
  specialties,
  Dialog,
  ErrorLine,
  number,
  statuses,
} from "./core";

const columns: ColumnDef<Site>[] = [
  {
    accessorKey: "name",
    header: "Organization",
    cell: ({ row }) => <b>{nice(row.original.name)}</b>,
  },
  {
    accessorKey: "address",
    header: "Location",
    cell: ({ row }) => (
      <>
        {nice(row.original.address)}{" "}
        <span className="locality">
          {nice(row.original.city)}, {row.original.state}
        </span>
      </>
    ),
  },
  {
    accessorKey: "fit",
    header: "Fit",
    cell: ({ row }) => <Fit value={row.original.fit} />,
  },
  {
    accessorKey: "readiness",
    header: "Readiness",
    cell: ({ row }) => <Status value={row.original.readiness} />,
  },
  { accessorKey: "confidence", header: "Confidence" },
  {
    accessorKey: "coverage",
    header: "Coverage",
    cell: ({ row }) => row.original.coverage + "%",
  },
  {
    accessorKey: "specialty",
    header: "Specialty",
    cell: ({ row }) => specialties[row.original.specialty],
  },
  { accessorKey: "observed", header: "Clinicians" },
  { accessorKey: "target_count", header: "Target" },
  {
    accessorKey: "concentration",
    header: "Share",
    cell: ({ row }) => (row.original.concentration * 100).toFixed(1) + "%",
  },
  { accessorKey: "branches", header: "Sites" },
  { accessorKey: "action", header: "Next action" },
];

type TableProps = {
  salesView?: SalesView;
  counts?: Record<string, number>;
  angles?: Record<string, string>;
  rows: Site[];
  q: Query;
  update: SetQuery;
  selected: Set<string>;
  toggle: (s: string) => void;
  all: () => void;
  open: (s: Site) => void;
  remove?: (s: Site) => void;
  verify?: boolean;
  title: ReactNode;
  filter: ReactNode;
};
export function AccountsTable({
  salesView,
  counts,
  angles,
  rows,
  q,
  update,
  selected,
  toggle,
  all,
  open,
  remove,
  verify,
  title,
  filter,
}: TableProps) {
  const [show, setShow] = useState(false),
    [visible, visibility] = useState<VisibilityState>({});
  const sales = !!salesView,
    grouped = salesView === "recommended";
  const key = sales ? "fieldatlas.sales.columns" : "fieldatlas.columns";
  const tableColumns = useMemo<ColumnDef<Site>[]>(() => {
    if (!sales) return columns;
    const field = (id: keyof Site) =>
      columns.find((c) => "accessorKey" in c && c.accessorKey === id)!;
    return [
      { ...field("name"), header: "Practice" },
      field("address"),
      field("specialty"),
      { ...field("observed"), header: "Observed clinicians" },
      {
        id: "angle",
        header: "Suggested sales angle",
        enableSorting: false,
        accessorFn: (r) => suggestion(r, angles?.[r.id]),
      },
      { ...field("action"), cell: ({ row }) => <Next site={row.original} /> },
      ...(
        [
          "readiness",
          "fit",
          "confidence",
          "coverage",
          "target_count",
          "concentration",
          "branches",
        ] as const
      ).map(field),
    ];
  }, [sales, angles]);
  useEffect(() => {
    const saved = localStorage.getItem(key);
    if (saved) visibility(JSON.parse(saved));
    else if (sales)
      visibility({
        fit: false,
        confidence: false,
        coverage: false,
        readiness: false,
        branches: false,
        concentration: false,
        target_count: false,
      });
    else
      visibility(
        window.innerWidth > 900
          ? {
              branches: false,
              action: false,
              concentration: false,
              target_count: false,
            }
          : {},
      );
  }, [key, sales]);
  const table = useReactTable({
    columns: tableColumns,
    data: rows,
    getCoreRowModel: getCoreRowModel(),
    state: {
      columnVisibility: sales
        ? { specialty: q.specialty === "all", ...visible }
        : visible,
    },
    manualSorting: true,
    onColumnVisibilityChange: (fn) => {
      const next = typeof fn === "function" ? fn(visible) : fn;
      visibility(next);
      localStorage.setItem(key, JSON.stringify(next));
    },
  });
  return (
    <>
      <div className="toolbar">
        {title}
        <div className="perfSwitch" role="group" aria-label="Count by">
          {["locations", "organizations"].map((v) => (
            <button
              key={v}
              aria-pressed={(q.view || "locations") === v}
              onClick={() => update({ view: v })}
            >
              {nice(v)}
            </button>
          ))}
        </div>
        <button className="outline" onClick={() => setShow(true)}>
          <Columns3 />
          Columns
        </button>
        {filter}
      </div>
      {show && (
        <Dialog title="Visible columns" close={() => setShow(false)}>
          <div className="dialogbody">
            {table.getAllLeafColumns().map((c) => (
              <label className="check" key={c.id}>
                <input
                  type="checkbox"
                  disabled={c.id === "name"}
                  checked={c.getIsVisible()}
                  onChange={c.getToggleVisibilityHandler()}
                />
                {String(c.columnDef.header)}
              </label>
            ))}
          </div>
        </Dialog>
      )}
      <div className="tablewrap">
        <table className="accounts">
          <thead>
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                <th>
                  <input
                    type="checkbox"
                    aria-label="Select page"
                    checked={
                      !!rows.length && rows.every((r) => selected.has(r.id))
                    }
                    onChange={all}
                  />
                </th>
                {group.headers.map((h) => (
                  <th
                    key={h.id}
                    className={
                      [
                        "fit",
                        "confidence",
                        "coverage",
                        "observed",
                        "branches",
                        "target_count",
                        "concentration",
                      ].includes(h.id)
                        ? "numeric"
                        : undefined
                    }
                  >
                    {h.column.getCanSort() ? (
                      <button
                        onClick={() =>
                          update({
                            ...(sales ? { sales: "all" } : {}),
                            sort: h.id,
                            direction:
                              q.sort === h.id && q.direction === "asc"
                                ? "desc"
                                : "asc",
                          })
                        }
                      >
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {!grouped && (q.sort || "fit") === h.id ? (
                          q.direction === "asc" ? (
                            <ArrowUp />
                          ) : (
                            <ArrowDown />
                          )
                        ) : (
                          <ArrowUpDown />
                        )}
                      </button>
                    ) : (
                      flexRender(h.column.columnDef.header, h.getContext())
                    )}
                  </th>
                ))}
                {remove && <th>Remove</th>}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map(({ original: r, ...row }, i) => (
              <Fragment key={r.id}>
                {grouped && rows[i - 1]?.readiness !== r.readiness && (
                  <tr className="groupRow">
                    <td colSpan={1 + row.getVisibleCells().length}>
                      <ReadinessGroup
                        state={r.readiness}
                        count={counts?.[r.readiness]}
                      />
                    </td>
                  </tr>
                )}
                <tr
                  data-site={r.id}
                  className={selected.has(r.id) ? "chosen" : ""}
                  onClick={() => open(r)}
                >
                  <td onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={"Select " + nice(r.name)}
                      checked={selected.has(r.id)}
                      onChange={() => toggle(r.id)}
                    />
                  </td>
                  {row.getVisibleCells().map((cell) => (
                    <td
                      key={cell.id}
                      className={"col-" + cell.column.id}
                      title={String(cell.getValue() ?? "")}
                    >
                      {cell.column.id === "name" ? (
                        <>
                          <button
                            className="namelink"
                            onClick={(e) => {
                              e.stopPropagation();
                              open(r);
                            }}
                          >
                            {nice(r.name)}
                          </button>
                          {sales && !grouped && !visible.readiness && (
                            <Status value={r.readiness} />
                          )}
                          <span className="mobileDetails">
                            <Status value={r.readiness} />
                            {!sales && <>Fit {number(r.fit)}</>}
                          </span>
                        </>
                      ) : (
                        flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )
                      )}
                    </td>
                  ))}
                  {remove && (
                    <td>
                      <button
                        aria-label={"Remove " + nice(r.name)}
                        onClick={(e) => {
                          e.stopPropagation();
                          remove(r);
                        }}
                      >
                        <Trash2 />
                      </button>
                    </td>
                  )}
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
        {!rows.length && (
          <Empty
            message={
              verify ? "No locations in this queue." : "No matching locations."
            }
          />
        )}
      </div>
    </>
  );
}

const methods: Query = {
  fit: "Balanced fit",
  baseline: "Milestone 1",
  focused: "Specialty concentration",
  expansion: "Local expansion",
};
export function Strategy({
  q,
  update,
  open,
}: {
  q: Query;
  update: SetQuery;
  open: (s: Site) => void;
}) {
  const left = q.left || "fit",
    right = q.right || "baseline";
  const t = q.specialty === "all" ? "orthopedic" : q.specialty || "orthopedic";
  const result = useQuery({
    queryKey: ["strategy", t, left, right, q.market],
    queryFn: () =>
      api<{
        rankings: Record<string, Site[]>;
        common: string[];
        jaccard: number | null;
      }>(
        "/scenarios/compare?specialty=" +
          t +
          "&left=" +
          left +
          "&right=" +
          right +
          (q.market ? "&market=" + encodeURIComponent(q.market) : ""),
      ),
  });
  const d = result.data;
  if (!d)
    return result.error ? (
      <ErrorLine error={result.error} />
    ) : (
      <Empty message="Comparing strategies…" />
    );
  const order = (k: string, r: Site) =>
    d.rankings[k].findIndex((a) => a.org === r.org) + 1;
  const scenarios = ["fit", "focused", "expansion"];
  const ranks = (r: Site) => scenarios.map((k) => order(k, r));
  const stable = d.rankings.fit.filter((r) =>
    ranks(r).every((i) => i > 0 && i <= 10),
  );
  const sensitivity = (r: Site) =>
    Math.max(...ranks(r)) - Math.min(...ranks(r));
  const panel = (k: string, side: string) => (
    <section className="perfBox rankbox">
      <div className="perfTitle">
        <select
          aria-label={side + " strategy"}
          value={k}
          onChange={(e) => update({ [side]: e.target.value })}
        >
          {Object.entries(methods).map(([v, label]) => (
            <option
              key={v}
              value={v}
              disabled={v === (side === "left" ? right : left)}
            >
              {label}
            </option>
          ))}
        </select>
        <small>{k === "baseline" ? "Target clinicians" : "Fit score"}</small>
      </div>
      {d.rankings[k].slice(0, 10).map((r, i) => {
        const before = order(left, r),
          delta = before - i - 1;
        return (
          <button
            key={r.id}
            title={nice(r.name)}
            className="rankrow"
            onClick={() => open(r)}
          >
            <small>{i + 1}</small>
            <span>{nice(r.name)}</span>
            {side === "right" && (
              <small className={delta > 0 ? "up" : delta < 0 ? "down" : ""}>
                {!before
                  ? "New"
                  : delta > 0
                    ? "↑ " + delta
                    : delta < 0
                      ? "↓ " + -delta
                      : "–"}
              </small>
            )}
            <b>
              {k === "baseline"
                ? r.target_count
                : number(r[k as "fit" | "focused" | "expansion"])}
            </b>
          </button>
        );
      })}
      <div className="distribution">
        <h3>Readiness of these ten</h3>
        {Object.entries(statuses)
          .slice(0, 4)
          .map(([v, label]) => {
            const n = d.rankings[k]
              .slice(0, 10)
              .filter((r) => r.readiness === v).length;
            return (
              <div key={v}>
                <small>{label}</small>
                <span>
                  <i style={{ width: n * 10 + "%" }} />
                </span>
                {n}
              </div>
            );
          })}
        <h3>
          Fit of every organization
          {k === "baseline" && (
            <Info about="this fit">
              Balanced fit is shown for the original branch choices.
            </Info>
          )}
        </h3>
        {["80–100", "65–79", "Below 65"].map((label, i) => {
          const n = d.rankings[k].filter((r) => {
            const score =
              k === "baseline"
                ? r.fit
                : r[k as "fit" | "focused" | "expansion"];
            return (score >= 80 ? 0 : score >= 65 ? 1 : 2) === i;
          }).length;
          return (
            <div key={label}>
              <small>{label}</small>
              <span>
                <i
                  style={{
                    width: (n / Math.max(1, d.rankings[k].length)) * 100 + "%",
                  }}
                />
              </span>
              {n}
            </div>
          );
        })}
      </div>
    </section>
  );
  return (
    <div className="strategy scroll perf">
      <div className="perfBody">
        <div className="perfHeading">
          <div>
            <h1>{d.common.length} of the top 10 stay when scoring changes</h1>
            <p>
              {methods[left]} against {methods[right]} · {labels[t]}
            </p>
          </div>
        </div>
        <dl className="perfCards three">
          {(
            [
              [
                "In both lists",
                d.common.length + " / 10",
                "Organizations in the top ten of both methods. Each one is represented by its best location.",
              ],
              [
                "Similarity",
                d.jaccard?.toFixed(3) ?? "—",
                "Jaccard similarity of the two top tens. 1 means the same organizations, 0 means none in common.",
              ],
              [
                "Steady picks",
                stable.length,
                "Organizations that stay in the top ten under all three fit scenarios.",
              ],
            ] as const
          ).map(([name, value, about]) => (
            <div key={name}>
              <dt>
                {name}
                <Info about={name.toLowerCase()}>{about}</Info>
              </dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <div className="pair">
          {panel(left, "left")}
          {panel(right, "right")}
        </div>
        <section className="perfBox">
          <div className="perfTitle">
            <h2>Who moves most</h2>
            <Info about="rank changes">
              Each organization&apos;s position under the three fit scenarios. A
              blue dot marks the ones that stay in the top ten throughout.
            </Info>
          </div>
          <div className="tablewrap">
            <table className="perfTable moveTable">
              <thead>
                <tr>
                  <th scope="col">Organization</th>
                  <th scope="col">Balanced</th>
                  <th scope="col">Concentration</th>
                  <th scope="col">Expansion</th>
                  <th scope="col">Places moved</th>
                </tr>
              </thead>
              <tbody>
                {[...d.rankings.fit]
                  .sort((a, b) => sensitivity(b) - sensitivity(a))
                  .map((r) => (
                    <tr key={r.id}>
                      <th scope="row">
                        <button onClick={() => open(r)}>
                          <i
                            className={
                              stable.includes(r) ? "perfDot blue" : "perfDot no"
                            }
                          />
                          {nice(r.name)}
                          {stable.includes(r) && (
                            <span className="srOnly">, steady pick</span>
                          )}
                        </button>
                      </th>
                      {ranks(r).map((n, i) => (
                        <td key={i}>{n}</td>
                      ))}
                      <td>
                        <b>{sensitivity(r)}</b>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
