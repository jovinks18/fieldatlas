"use client";
import {
  Fragment,
  FormEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import dynamic from "next/dynamic";
import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Gauge,
  Globe2,
  LayoutDashboard,
  Layers3,
  BriefcaseBusiness,
  Compass,
  CalendarDays,
  ArrowDownWideNarrow,
  Bookmark,
  ChartNoAxesCombined,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Database,
  Download,
  Folder,
  Map as MapIcon,
  MapPin,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Search,
  SearchCheck,
  Settings,
  Sun,
  SlidersHorizontal,
  Table2,
  Trash2,
  X,
} from "lucide-react";
import {
  Site,
  Page,
  List,
  Query,
  SetQuery,
  api,
  base,
  nice,
  Status,
  labels,
  specialties,
  statuses,
  Dialog,
  ErrorLine,
  Empty,
  Start,
} from "./core";
import {
  Next,
  ReadinessGroup,
  SalesSwitch,
  SalesViews,
  suggestion,
} from "./Sales";
import { AccountsTable, Strategy } from "./Workspaces";
import { MarketSelector, Explorer, Market, home, remember } from "./Markets";
import { Overview, ExpansionPlanner } from "./Founder";
import { AccountDetail } from "./Detail";
import type { ResearchSelection } from "./Research";
import { addDay, fillDay } from "./daySelection";
import { AgentPanel, useAgent } from "./Agent";
const Day = dynamic(() => import("./Day"), { ssr: false });
const Integrations = dynamic(() => import("./Integrations"));
const Crm = dynamic(() => import("./Crm"));
const Performance = dynamic(() => import("./Performance"));
const Research = dynamic(() => import("./Research").then((m) => m.Research), {
  ssr: false,
});
const TerritoryMap = dynamic(() => import("./Map"), { ssr: false });
const workspaces = {
  gtm: [
    ["overview", "Overview", LayoutDashboard],
    ["performance", "Performance", Gauge],
    ["explorer", "Markets", Globe2],
    ["planner", "Expansion Planner", Layers3],
    ["strategy", "Strategy", ChartNoAxesCombined],
    ["research", "Research", SearchCheck],
    ["verification", "Verification", ClipboardCheck],
  ],
  sales: [
    ["territory", "My Territory", MapIcon],
    ["accounts", "Accounts", Table2],
    ["day", "My Day", CalendarDays],
    ["lists", "Saved Lists", Bookmark],
  ],
} as const;
type Space = keyof typeof workspaces;
function pageFor(q: Query) {
  if (q.planner && (!q.page || q.page === "explorer")) return "planner";
  return (
    q.page ||
    (q.market || q.region || q.level || q.compare || q.scenario || q.specialty
      ? "explorer"
      : "overview")
  );
}
function spaceFor(q: Query): Space {
  return workspaces.sales.some(([key]) => key === pageFor(q)) ||
    (q.page === "settings" && q.space === "sales")
    ? "sales"
    : "gtm";
}
const fields = [
  "min_fit",
  "max_fit",
  "min_confidence",
  "max_confidence",
  "min_coverage",
  "max_coverage",
  "min_observed",
  "max_observed",
  "mapped",
  "org",
  "scope",
  "readiness",
];
const blank: Query = Object.fromEntries(fields.map((k) => [k, ""]));
function Filters({
  q,
  update,
  close,
}: {
  q: Query;
  update: SetQuery;
  close: () => void;
}) {
  return (
    <Dialog title="Filter locations" close={close}>
      <form
        className="dialogbody"
        onSubmit={(e) => {
          e.preventDefault();
          update({
            ...blank,
            ...(Object.fromEntries(new FormData(e.currentTarget)) as Query),
          });
          close();
        }}
      >
        <div className="two">
          <label>
            Population
            <select name="scope" defaultValue={q.scope}>
              <option value="">Eligible only</option>
              <option value="all">All candidates</option>
            </select>
          </label>
          <label>
            Readiness
            <select name="readiness" defaultValue={q.readiness}>
              <option value="">All statuses</option>
              {Object.entries(statuses).map(([k, v]) => (
                <option value={k} key={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        </div>
        {Object.entries({
          fit: "Commercial fit",
          confidence: "Data confidence",
          coverage: "Evidence coverage",
          observed: "Clinicians",
        }).map(([k, v]) => (
          <div key={k}>
            <b>{v}</b>
            <div className="two">
              {["min", "max"].map((s) => (
                <input
                  key={s}
                  aria-label={v + " " + s}
                  type="number"
                  step={k === "observed" ? 1 : 0.01}
                  min={k === "observed" ? 1 : 0}
                  max={k === "observed" ? 1000000 : 100}
                  placeholder={s === "min" ? "Minimum" : "Maximum"}
                  name={s + "_" + k}
                  defaultValue={q[s + "_" + k]}
                />
              ))}
            </div>
          </div>
        ))}
        <div className="two">
          <label>
            Mapping
            <select name="mapped" defaultValue={q.mapped}>
              <option value="">All locations</option>
              <option value="true">Mapped</option>
              <option value="false">Unmapped</option>
            </select>
          </label>
          <label>
            Group PAC ID
            <input name="org" placeholder="Any group" defaultValue={q.org} />
          </label>
        </div>
        <footer>
          <button
            type="button"
            onClick={() => {
              update(blank);
              close();
            }}
          >
            Clear filters
          </button>
          <button className="primary">Apply filters</button>
        </footer>
      </form>
    </Dialog>
  );
}
function ListDialog({
  lists,
  ids,
  mode,
  current,
  close,
  done,
}: {
  lists: List[];
  ids: string[];
  mode: string;
  current?: List;
  close: () => void;
  done: (id: string) => void;
}) {
  const [choice, setChoice] = useState("");
  const client = useQueryClient();
  const submit = useMutation({
    mutationFn: async (name: string) => {
      let id = choice || current?.id || "";
      if (mode === "delete") {
        await api("/lists/" + id + "?confirm=true", "DELETE");
        return "";
      }
      if (mode === "rename") {
        await api("/lists/" + id, "PATCH", { name });
        return id;
      }
      if (!choice) id = (await api<List>("/lists", "POST", { name })).id;
      if (ids.length) await api("/lists/" + id + "/accounts", "POST", { ids });
      return id;
    },
    onSuccess: async (id) => {
      await client.invalidateQueries();
      done(id);
    },
  });
  return (
    <Dialog
      title={
        mode === "delete"
          ? "Delete list?"
          : mode === "rename"
            ? "Rename list"
            : ids.length
              ? "Save to list"
              : "Create a list"
      }
      close={close}
    >
      <form
        className="dialogbody"
        onSubmit={(e) => {
          e.preventDefault();
          submit.mutate(String(new FormData(e.currentTarget).get("name")));
        }}
      >
        {mode === "delete" ? (
          <p>
            Permanently delete “{current?.name}” and its membership? Account
            records will remain intact.
          </p>
        ) : (
          <>
            {!!ids.length && (
              <p>
                {ids.length} selected location{ids.length !== 1 ? "s" : ""}.
                Saving a location does not grant visit clearance.
              </p>
            )}
            {!!ids.length && lists.length > 0 && (
              <label>
                Destination
                <select
                  value={choice}
                  onChange={(e) => setChoice(e.target.value)}
                >
                  <option value="">New list</option>
                  {lists.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {!choice && (
              <label>
                List name
                <input
                  name="name"
                  maxLength={80}
                  required
                  autoFocus
                  defaultValue={mode === "rename" ? current?.name : ""}
                />
              </label>
            )}
          </>
        )}
        <ErrorLine error={submit.error} />
        <footer>
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button
            className={mode === "delete" ? "danger" : "primary"}
            disabled={submit.isPending}
          >
            {mode === "delete"
              ? "Delete list"
              : mode === "rename"
                ? "Rename"
                : ids.length
                  ? "Save locations"
                  : "Create list"}
          </button>
        </footer>
      </form>
    </Dialog>
  );
}
function Workspace() {
  const [research, investigate] = useState<ResearchSelection | null>(null);
  const [q, set] = useState<Query>({}),
    [loaded, load] = useState(false),
    [collapsed, collapse] = useState(false),
    [light, brighten] = useState(false),
    [mobile, toggleMobile] = useState(false);
  const [text, change] = useState(""),
    [modal, show] = useState(""),
    [selected, pick] = useState(new Set<string>()),
    [detail, open] = useState<Site | null>(null);
  const [active, focus] = useState(""),
    [hover, highlight] = useState(""),
    [mobileMap, switchMap] = useState(false),
    [failed, fail] = useState(false);
  const [notice, notify] = useState("");
  const search = useRef<HTMLInputElement>(null),
    panel = useRef<HTMLDivElement>(null);
  const page = pageFor(q),
    space = spaceFor(q),
    nav = workspaces[space],
    founder =
      page === "overview" || page === "planner" || page === "performance",
    explorer = page === "explorer",
    // These screens carry their own heading; market search sits in the sidebar.
    simpleHeader = founder || explorer || page === "research",
    territory = page === "territory",
    finding = territory && q.agent === "1",
    sales = territory || page === "accounts",
    salesView =
      q.sales === "all" || (!q.sales && q.sort) ? "all" : "recommended",
    recommended = sales && salesView === "recommended",
    verification = page === "verification",
    list = page === "lists",
    listHome = list && !q.list_id,
    compact = simpleHeader || listHome || page === "settings" || page === "day";
  const update: SetQuery = (v, replace = false) => {
    const next: Query = { ...q, offset: "", ...v };
    Object.keys(next).forEach((k) => {
      if (!next[k]) delete next[k];
    });
    const url = "?" + new URLSearchParams(next).toString();
    if (replace) window.history.replaceState(null, "", url);
    else window.history.pushState(null, "", url);
    set(next);
    change(next.q || "");
    toggleMobile(false);
    focus("");
    highlight("");
    const switchingViews =
      (territory && v.page === "accounts") ||
      (page === "accounts" && v.page === "territory");
    if (switchingViews) switchMap(false);
    else if (
      v.page ||
      v.specialty ||
      v.list_id !== undefined ||
      v.readiness !== undefined
    ) {
      pick(new Set());
      switchMap(false);
    }
  };
  useEffect(() => {
    function sync() {
      const next = Object.fromEntries(new URLSearchParams(location.search));
      if (
        !location.search &&
        localStorage.getItem("fieldatlas.workspace") === "sales"
      ) {
        next.page = "territory";
      }
      // Resolve legacy market-only URLs before restoring the last selected market.
      next.page = pageFor(next);
      if (!next.market && !next.region && !next.level) {
        const prev = localStorage.getItem("fieldatlas.market");
        if (prev) next.market = prev;
      }
      set(next);
      change(next.q || "");
      open(null);
      show("");
      pick(new Set());
      focus("");
    }
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        search.current?.focus();
      }
      if (e.key === "Escape") toggleMobile(false);
    }
    sync();
    load(true);
    collapse(localStorage.getItem("fieldatlas.collapse") === "1");
    brighten(document.documentElement.dataset.theme === "light");
    window.addEventListener("popstate", sync);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener("keydown", key);
    };
  }, []);
  useEffect(() => {
    if (text === (q.q || "")) return;
    const timer = setTimeout(() => update({ q: text }, true), 200);
    return () => clearTimeout(timer);
  }, [text, q]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => notify(""), 3500);
    return () => clearTimeout(timer);
  }, [notice]);
  const client = useQueryClient();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<{ release: string }>("/health"),
  });
  const lists = useQuery({
    queryKey: ["lists"],
    queryFn: () => api<List[]>("/lists"),
  });
  const current = lists.data?.find((l) => l.id === q.list_id);
  const level = verification ? q.readiness || "RESEARCH_REQUIRED" : q.readiness;
  const params = new URLSearchParams();
  for (const k of [
    ...fields,
    "market",
    "q",
    "specialty",
    "view",
    "direction",
    "sort",
    "offset",
    "list_id",
  ])
    if (q[k]) params.set(k, q[k]);
  if (sales) params.set("sales", salesView);
  if (level) params.set("readiness", level);
  params.set("limit", "50");
  const qs = params.toString(),
    pageNum = Math.floor(+(q.offset || 0) / 50);
  const query = useQuery({
    queryKey: ["sites", territory, qs],
    enabled:
      loaded &&
      !explorer &&
      !simpleHeader &&
      page !== "day" &&
      page !== "settings" &&
      page !== "strategy" &&
      (!list || !!q.list_id),
    queryFn: () => api<Page>((territory ? "/map" : "/accounts") + "?" + qs),
  });
  const rows = query.data?.items,
    total = query.data?.total || 0;
  const agent = useAgent(q.market || home, loaded && finding);
  // While the agent is open, the map shows its picks instead of the full list.
  const picked = finding ? agent.data?.last?.result?.picks : undefined;
  const mapped = useMemo(
    () =>
      (picked ? picked.map((p) => p.site) : rows)?.filter(
        (s) => s.status === "MATCHED",
      ) || [],
    [rows, picked],
  );
  const counts = useQuery({
    queryKey: ["counts", q.specialty, q.market],
    enabled: verification,
    queryFn: () =>
      api<Record<string, number>>(
        "/verification/counts?" +
          new URLSearchParams({
            specialty: q.specialty || "orthopedic",
            market: q.market || home,
          }),
      ),
  });
  const locate = useMutation({
    mutationFn: (ids: string[]) =>
      api<{ requested: number; mapped: number }>("/markets/geocode", "POST", {
        market: q.market || home,
        ids,
        confirm: true,
      }),
    onSuccess: async (d) => {
      await client.invalidateQueries();
      notify(d.mapped + " of " + d.requested + " selected locations mapped.");
      if (!finding) pick(new Set());
    },
    onError: (e) => notify(e.message),
  });
  function choose(
    m: Market,
    destination = page,
    specialty = q.specialty || (explorer ? "all" : "orthopedic"),
  ) {
    remember(m);
    const region =
      explorer &&
      q.region === m.state &&
      m.kind === "city" &&
      destination === "explorer"
        ? q.region
        : "";
    const fresh: Query = Object.fromEntries(Object.keys(q).map((k) => [k, ""]));
    update({
      ...fresh,
      market: m.key,
      region,
      page: destination,
      specialty,
      scenario: q.scenario || "",
    });
    pick(new Set());
    open(null);
    fail(false);
  }
  const remove = useMutation({
    mutationFn: (s: Site) =>
      api("/lists/" + q.list_id + "/accounts/" + s.id, "DELETE"),
    onSuccess: () => {
      client.invalidateQueries();
      pick(new Set());
      notify("Location removed");
    },
  });
  function toggle(id: string) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    pick(next);
  }
  function all() {
    if (!rows) return;
    const next = new Set(selected),
      clean = rows.every((r) => next.has(r.id));
    rows.forEach((r) => (clean ? next.delete(r.id) : next.add(r.id)));
    pick(next);
  }
  useEffect(() => {
    if (!loaded || page === "settings") return;
    sessionStorage.setItem(
      "fieldatlas.view." + space,
      new URLSearchParams(q).toString(),
    );
  }, [loaded, page, q, space]);
  function replaceView(next: Query) {
    const clear = Object.fromEntries(Object.keys(q).map((k) => [k, ""]));
    update({ ...clear, ...next });
    pick(new Set());
    fail(false);
  }
  function switchSpace(target: Space) {
    if (space === target && page !== "settings") return;
    localStorage.setItem("fieldatlas.workspace", target);
    const previous = Object.fromEntries(
      new URLSearchParams(
        sessionStorage.getItem("fieldatlas.view." + target) || "",
      ),
    );
    const market =
      q.market ||
      (q.region || q.level ? "" : localStorage.getItem("fieldatlas.market")) ||
      "";
    if (previous.page && (previous.market || home) === (market || home)) {
      replaceView(previous);
    } else {
      replaceView({
        page: target === "gtm" ? "overview" : "territory",
        market,
        specialty: q.specialty || "all",
      });
    }
  }
  function navigate(p: string, lid = "") {
    if (p === "settings") {
      replaceView({
        page: p,
        space,
        market: q.market || "",
        specialty: q.specialty || "",
      });
      return;
    }
    if (p === page && !lid && !(list && q.list_id)) {
      toggleMobile(false);
      return;
    }
    if (p === "planner" && explorer) {
      update({ page: "explorer", planner: "1", offset: q.offset || "" });
      return;
    }
    if (p === "explorer" && page === "planner") {
      update({ page: "explorer", planner: "", offset: q.offset || "" });
      return;
    }
    if (p === "overview" || p === "planner" || p === "explorer") {
      replaceView({
        page: p === "planner" ? "explorer" : p,
        planner: p === "planner" ? "1" : "",
        market: q.market || "",
        specialty: q.specialty || "all",
        scenario: q.scenario || "",
      });
      return;
    }
    if (territory && p === "accounts") {
      update({ page: p });
      return;
    }
    if (page === "accounts" && p === "territory") {
      // Map pins always represent individual locations.
      update({ page: p, view: "", sales: salesView, sort: "", direction: "" });
      return;
    }
    const fresh: Query = Object.fromEntries(Object.keys(q).map((k) => [k, ""]));
    update({
      ...fresh,
      market: q.market || "",
      scenario: q.scenario || "",
      page: p,
      specialty:
        p === "strategy" && q.specialty === "all"
          ? "orthopedic"
          : // A saved list opens with everything in it.
            lid
            ? "all"
            : q.specialty || "orthopedic",
      list_id: lid,
    });
  }
  const filterCount = fields.filter(
    (f) => q[f] && (!verification || f !== "readiness"),
  ).length;
  const filterButton = (
    <button className="outline" onClick={() => show("filters")}>
      <SlidersHorizontal />
      Filters{filterCount ? " · " + filterCount : ""}
    </button>
  );
  const title = (
    <>
      <h2>
        {total.toLocaleString()}{" "}
        {(q.view === "organizations" ? "organization" : "location") +
          (total === 1 ? "" : "s")}
      </h2>
      {sales && <SalesSwitch view={salesView} update={update} />}
    </>
  );
  const saveButton = (
    <button className="primary" onClick={() => show("save")}>
      <Bookmark />
      Save {selected.size}
    </button>
  );
  const sideOpen = mobile ? " open" : "";
  const fallback = failed || !mapped.length;
  return (
    <main className={collapsed ? "collapsed" : undefined}>
      {mobile && (
        <button
          className="mobileback"
          aria-label="Dismiss navigation"
          onClick={() => toggleMobile(false)}
        />
      )}
      <aside className={sideOpen}>
        <div className="brand">
          <svg width="26" height="26" viewBox="0 0 28 28" fill="none">
            <path
              d="M2 6 10 2v20l-8 4zM12 2l7 4v20l-7-4zM21 6l5-3v20l-5 3z"
              fill="currentColor"
            />
          </svg>
          <strong>Fieldatlas</strong>
        </div>
        <div className="workspaceSwitch" role="group" aria-label="Workspace">
          {(["gtm", "sales"] as const).map((k) => {
            const Icon = k === "gtm" ? Compass : BriefcaseBusiness;
            const name = k === "gtm" ? "GTM" : "Sales";
            return (
              <button
                key={k}
                title={name + " workspace"}
                aria-label={name + " workspace"}
                aria-pressed={space === k}
                onClick={() => switchSpace(k)}
              >
                <Icon />
                <span>{name}</span>
              </button>
            );
          })}
        </div>
        {simpleHeader && (
          <MarketSelector
            market=""
            choose={(m) => choose(m, "explorer", q.specialty || "all")}
          />
        )}
        <nav aria-label={space === "gtm" ? "GTM" : "Sales"}>
          {nav.map(([k, v, Icon]) => (
            <button
              key={k}
              title={v}
              className={page === k ? "active" : ""}
              aria-current={page === k ? "page" : undefined}
              onClick={() => navigate(k)}
            >
              <Icon />
              <span>{v}</span>
            </button>
          ))}
        </nav>
        {space === "sales" && !!lists.data?.length && (
          <div className="pinned">
            <small>Saved lists</small>
            {lists.data.slice(0, 7).map((l) => (
              <button
                className={l.id === q.list_id ? "active" : ""}
                key={l.id}
                onClick={() => navigate("lists", l.id)}
              >
                <Folder />
                <span>{l.name}</span>
                <small>{l.size}</small>
              </button>
            ))}
          </div>
        )}
        <div className="bottom">
          <button
            title={light ? "Dark mode" : "Light mode"}
            onClick={() => {
              const theme = light ? "dark" : "light";
              document.documentElement.dataset.theme = theme;
              localStorage.setItem("fieldatlas.theme", theme);
              brighten(!light);
            }}
          >
            {light ? <Moon /> : <Sun />}
            <span>{light ? "Dark mode" : "Light mode"}</span>
          </button>
          <button
            title="Settings"
            className={page === "settings" ? "active" : ""}
            onClick={() => navigate("settings")}
          >
            <Settings />
            <span>Settings</span>
          </button>
          <div className="source">
            <Database />
            <div>
              CMS release<small>{health.data?.release || "Checking…"}</small>
            </div>
          </div>
          <button
            className="collapseSidebar"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => {
              collapse(!collapsed);
              localStorage.setItem(
                "fieldatlas.collapse",
                collapsed ? "0" : "1",
              );
            }}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            <span>Collapse sidebar</span>
          </button>
        </div>
      </aside>
      <div className="work">
        <header className={"topbar" + (compact ? " compactHeader" : "")}>
          <button
            className="hamb"
            aria-label="Open navigation"
            onClick={() => toggleMobile(true)}
          >
            <Menu />
          </button>
          <h2>
            {page === "settings"
              ? "Settings"
              : nav.find((n) => n[0] === page)?.[1]}
          </h2>
          {!compact && (
            <>
              <MarketSelector market={q.market || home} choose={choose} />
              <select
                className="specialty"
                aria-label="Specialty"
                value={q.specialty || "orthopedic"}
                onChange={(e) => update({ specialty: e.target.value })}
              >
                {Object.entries(labels)
                  .filter(([k]) => page !== "strategy" || k !== "all")
                  .map(([k, v]) => (
                    <option value={k} key={k}>
                      {v}
                    </option>
                  ))}
              </select>
              <div className="flex-1" />
              {page !== "strategy" && (
                <label className="search">
                  <Search />
                  <input
                    ref={search}
                    type="search"
                    aria-label="Search accounts"
                    placeholder="Search accounts or addresses"
                    value={text}
                    onChange={(e) => change(e.target.value)}
                  />
                  <kbd>⌘ K</kbd>
                </label>
              )}
              {page !== "strategy" && (
                <a
                  className="outline export"
                  title="Export filtered CSV"
                  href={base + "/export.csv?" + qs}
                >
                  <Download />
                  <span>Export</span>
                </a>
              )}
            </>
          )}
        </header>
        {!loaded ? null : page === "overview" ? (
          <Overview
            planner={() => navigate("planner")}
            markets={(params) => replaceView({ page: "explorer", ...params })}
            openMarket={(m, s) => choose(m, "territory", s)}
          />
        ) : page === "performance" ? (
          <Performance
            q={q}
            update={update}
            connect={() =>
              replaceView({
                page: "settings",
                space: "gtm",
                integration: "crm",
              })
            }
          />
        ) : page === "research" ? (
          <Research
            selection={{ ids: [], specialty: "all" }}
            inline
            close={() => navigate("overview")}
          />
        ) : page === "day" ? (
          <Day open={open} accounts={() => navigate("accounts")} />
        ) : page === "planner" ? (
          <ExpansionPlanner
            choose={(m) => choose(m, "territory", "all")}
            openMarket={(m, s) => choose(m, "territory", s)}
            verify={(m, s) => choose(m, "verification", s)}
            back={() => navigate("explorer")}
          />
        ) : explorer ? (
          <Explorer q={q} choose={choose} update={update} />
        ) : page === "settings" ? (
          q.integration === "crm" ? (
            <Crm back={() => update({ integration: "" })} />
          ) : (
            <Integrations openCrm={() => update({ integration: "crm" })} />
          )
        ) : page === "strategy" ? (
          <Strategy q={q} update={update} open={open} />
        ) : listHome ? (
          <div className="savedhome scroll perf">
            <div className="perfBody">
              <div className="perfHeading">
                <h1>
                  {!lists.data?.length
                    ? "Saved lists"
                    : lists.data.length === 1
                      ? "1 saved list"
                      : lists.data.length + " saved lists"}
                </h1>
                <button className="primary" onClick={() => show("new")}>
                  <Plus />
                  New list
                </button>
              </div>
              <ErrorLine error={lists.error} />
              <div className="listGrid">
                {lists.data?.map((l) => (
                  <button
                    key={l.id}
                    className="perfBox"
                    onClick={() => navigate("lists", l.id)}
                  >
                    <Folder />
                    <b>{l.name}</b>
                    <span>
                      {l.size} {l.size === 1 ? "location" : "locations"}
                    </span>
                    <ChevronRight />
                  </button>
                ))}
              </div>
              {lists.data?.length === 0 && (
                <Start
                  icon={<Bookmark />}
                  title="No lists yet"
                  action="Choose accounts"
                  go={() => navigate("accounts")}
                >
                  Select locations in Accounts or My Territory, then save them.
                </Start>
              )}
            </div>
          </div>
        ) : (
          <div
            className={
              "workspace " +
              (territory ? "territory " : "") +
              (mobileMap ? "mapmode " : "") +
              (fallback ? "fallback" : "")
            }
          >
            <div className={sales ? "results salesResults" : "results"}>
              {finding ? (
                <AgentPanel
                  key={q.market || home}
                  market={q.market || home}
                  place={agent.data?.place || "this market"}
                  data={agent.data}
                  selected={selected}
                  pick={pick}
                  hover={hover}
                  highlight={highlight}
                  active={active}
                  focus={focus}
                  open={open}
                  close={() => {
                    update({ agent: "" });
                    pick(new Set());
                  }}
                  openList={(id) => navigate("lists", id)}
                  addToDay={(sites) => {
                    const added = fillDay(sites);
                    notify(
                      added
                        ? added + " added. My Day holds 11 stops."
                        : "These are already in My Day, or it is full.",
                    );
                    if (added) navigate("day");
                  }}
                  locate={(ids) => locate.mutate(ids)}
                  locating={locate.isPending}
                  notify={notify}
                />
              ) : (
                <>
                  {sales && (
                    <SalesViews
                      counts={query.data?.readiness_counts}
                      update={update}
                      q={q}
                    />
                  )}
                  {verification && (
                    <label className="mobilequeue">
                      Queue
                      <select
                        aria-label="Verification queue"
                        value={level}
                        onChange={(e) => update({ readiness: e.target.value })}
                      >
                        {Object.entries(statuses).map(([v, label]) => (
                          <option key={v} value={v}>
                            {v === "HOLD" ? "Conflicting evidence" : label}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {verification && (
                    <div className="tabs tiles">
                      {Object.entries(statuses).map(([k, label]) => (
                        <button
                          key={k}
                          aria-pressed={level === k}
                          onClick={() => update({ readiness: k })}
                        >
                          <span className={"status " + k}>
                            <i />
                            {k === "HOLD" ? "Conflicting evidence" : label}
                          </span>
                          <b>{(counts.data?.[k] ?? 0).toLocaleString()}</b>
                        </button>
                      ))}
                    </div>
                  )}
                  {list && (
                    <div className="listtitle">
                      <h2>{current?.name}</h2>
                      <button
                        className="outline"
                        onClick={() => show("rename")}
                      >
                        <Pencil />
                        Rename
                      </button>
                      <button
                        className="outline"
                        onClick={() => show("delete")}
                      >
                        <Trash2 />
                        Delete
                      </button>
                      <button
                        className="primary"
                        onClick={() =>
                          investigate({
                            ids: [],
                            specialty: "all",
                            list: q.list_id,
                          })
                        }
                      >
                        Research list
                      </button>
                    </div>
                  )}
                  {(territory || query.isLoading) && (
                    <div className="toolbar">
                      {title}
                      {territory && (
                        <button
                          className="primary"
                          onClick={() => {
                            update({ agent: "1" });
                            pick(new Set());
                          }}
                        >
                          <SearchCheck />
                          Find practices
                        </button>
                      )}
                      {territory && (
                        <button
                          className="mobileToggle outline"
                          disabled={fallback}
                          onClick={() => switchMap(!mobileMap)}
                        >
                          {mobileMap ? "List" : "Map"}
                        </button>
                      )}
                      {filterButton}
                      {territory && (
                        <label className="sort">
                          <ArrowDownWideNarrow />
                          <select
                            aria-label="Sort territory"
                            value={
                              recommended ? "recommended" : q.sort || "fit"
                            }
                            onChange={(e) =>
                              update({
                                sales:
                                  e.target.value === "recommended"
                                    ? "recommended"
                                    : "all",
                                sort:
                                  e.target.value === "recommended"
                                    ? ""
                                    : e.target.value,
                                direction:
                                  e.target.value === "name" ? "asc" : "desc",
                              })
                            }
                          >
                            <option value="recommended">Priority</option>
                            <option value="fit">Fit</option>
                            <option value="name">Name</option>
                            <option value="confidence">Confidence</option>
                            <option value="observed">Clinicians</option>
                          </select>
                        </label>
                      )}
                    </div>
                  )}
                  {selected.size > 0 && (
                    <div className="bulk">
                      <b>{selected.size} selected</b>
                      {!verification && (
                        <button
                          className="outline"
                          onClick={() => {
                            if (
                              !addDay(
                                [...selected],
                                q.specialty || "orthopedic",
                              )
                            ) {
                              notify(
                                "My Day holds 11 stops. Remove stops or select fewer locations.",
                              );
                              return;
                            }
                            navigate("day");
                          }}
                        >
                          <CalendarDays />
                          Add to My Day
                        </button>
                      )}
                      <button
                        className="outline"
                        onClick={() =>
                          investigate({
                            ids: [...selected],
                            specialty: q.specialty || "orthopedic",
                          })
                        }
                      >
                        Research accounts
                      </button>
                      {territory && (
                        <button
                          className="outline"
                          disabled={selected.size > 100 || locate.isPending}
                          title="Send up to 100 selected public business streets to the US Census Geocoder"
                          onClick={() => {
                            if (
                              confirm(
                                "Look up " +
                                  selected.size +
                                  " selected public business addresses with the US Census Geocoder? Cached addresses will be reused.",
                              )
                            )
                              locate.mutate([...selected]);
                          }}
                        >
                          {locate.isPending ? "Mapping…" : "Geocode selected"}
                        </button>
                      )}
                      {saveButton}
                      <button
                        title="Clear selection"
                        aria-label="Clear selection"
                        onClick={() => pick(new Set())}
                      >
                        <X />
                      </button>
                    </div>
                  )}
                  <ErrorLine error={query.error || remove.error} />
                  {query.isLoading ? (
                    <Empty message="Loading locations…" />
                  ) : territory ? (
                    <>
                      <div className="sublabel">
                        <label>
                          <input
                            aria-label="Select results"
                            type="checkbox"
                            checked={
                              !!rows?.length &&
                              rows.every((r) => selected.has(r.id))
                            }
                            onChange={all}
                          />
                          {q.scope === "all"
                            ? "All candidates"
                            : "Eligible locations"}
                        </label>
                        <button
                          onClick={() =>
                            update({ mapped: q.mapped ? "" : "false" })
                          }
                        >
                          {q.mapped
                            ? "Show both"
                            : total - mapped.length + " unmapped"}
                        </button>
                      </div>
                      {failed && (
                        <p className="error">
                          Basemap unavailable. Showing list only.{" "}
                          <button onClick={() => fail(false)}>Retry map</button>
                        </p>
                      )}
                      {!mapped.length && !!rows?.length && (
                        <div className="perfWarn">
                          <MapPin />
                          <p>
                            No mapped locations in these results. Select up to
                            100 to geocode.
                          </p>
                        </div>
                      )}
                      <div className="cards scroll" ref={panel}>
                        {rows?.map((r, i) => (
                          <Fragment key={r.id}>
                            {recommended &&
                              rows[i - 1]?.readiness !== r.readiness && (
                                <ReadinessGroup
                                  state={r.readiness}
                                  count={
                                    query.data?.readiness_counts[r.readiness]
                                  }
                                />
                              )}
                            <div
                              data-id={r.id}
                              className={
                                "card " +
                                (r.id === active || selected.has(r.id)
                                  ? "chosen "
                                  : "") +
                                (hover === r.id ? "hover" : "")
                              }
                              onMouseEnter={() => highlight(r.id)}
                              onMouseLeave={() => highlight("")}
                            >
                              <input
                                type="checkbox"
                                aria-label={"Select " + nice(r.name)}
                                checked={selected.has(r.id)}
                                onChange={() => toggle(r.id)}
                              />
                              <button
                                className="cardtext"
                                onClick={() => {
                                  focus(r.id);
                                  open(r);
                                }}
                              >
                                <b>{nice(r.name)}</b>
                                <span>
                                  {nice(r.address)} · {nice(r.city)}, {r.state}
                                </span>
                                <small>
                                  {q.specialty === "all"
                                    ? specialties[r.specialty] + " · "
                                    : ""}
                                  {r.observed} observed{" "}
                                  {r.observed === 1
                                    ? "clinician"
                                    : "clinicians"}
                                  {!r.lat && " · Unmapped"}
                                </small>
                                <div className="cardPlan">
                                  {!recommended && (
                                    <Status value={r.readiness} />
                                  )}
                                  <Next site={r} />
                                  <span>
                                    {suggestion(r, query.data?.angles?.[r.id])}
                                  </span>
                                </div>
                              </button>
                              <div className="cardend">
                                {r.lat && (
                                  <button
                                    title="Locate on map"
                                    aria-label={"Locate " + nice(r.name)}
                                    onClick={() => {
                                      focus(r.id);
                                      switchMap(true);
                                    }}
                                  >
                                    <MapPin />
                                  </button>
                                )}
                              </div>
                            </div>
                          </Fragment>
                        ))}
                        {!rows?.length && !query.error && (
                          <Empty message="No locations match these filters." />
                        )}
                      </div>
                    </>
                  ) : (
                    <>
                      <AccountsTable
                        title={title}
                        filter={filterButton}
                        salesView={sales ? salesView : undefined}
                        counts={query.data?.readiness_counts}
                        angles={query.data?.angles}
                        rows={rows || []}
                        q={q}
                        update={update}
                        selected={selected}
                        toggle={toggle}
                        all={all}
                        open={open}
                        verify={verification}
                        remove={list ? (r) => remove.mutate(r) : undefined}
                      />
                      <footer className="pager">
                        <span>
                          {total ? 1 + pageNum * 50 : 0}–
                          {Math.min(total, 50 * (pageNum + 1))} of {total}
                        </span>
                        <button
                          aria-label="Previous page"
                          disabled={!pageNum}
                          onClick={() =>
                            update({ offset: String((pageNum - 1) * 50) })
                          }
                        >
                          <ChevronLeft />
                        </button>
                        <button
                          aria-label="Next page"
                          disabled={50 * (pageNum + 1) >= total}
                          onClick={() =>
                            update({ offset: String((pageNum + 1) * 50) })
                          }
                        >
                          <ChevronRight />
                        </button>
                      </footer>
                    </>
                  )}
                </>
              )}
            </div>
            {territory && !fallback && (
              <TerritoryMap
                key={q.market || home}
                rows={mapped}
                active={active}
                focus={(id) => {
                  focus(id);
                  if (id)
                    panel.current
                      ?.querySelector('[data-id="' + CSS.escape(id) + '"]')
                      ?.scrollIntoView({ block: "nearest" });
                }}
                hover={hover}
                highlight={(id) => {
                  highlight(id);
                  if (id)
                    panel.current
                      ?.querySelector('[data-id="' + CSS.escape(id) + '"]')
                      ?.scrollIntoView({ block: "nearest" });
                }}
                selected={selected}
                select={toggle}
                open={open}
                onFailure={() => {
                  fail(true);
                  switchMap(false);
                }}
              />
            )}
          </div>
        )}
      </div>
      {detail && (
        <AccountDetail
          key={detail.id}
          site={detail}
          plan={(s) => {
            if (s.readiness !== "VISIT_READY") return;
            if (!addDay([s.id], s.specialty)) {
              notify(
                "My Day holds 11 stops. Remove a stop before adding another.",
              );
              return;
            }
            open(null);
            navigate("day");
          }}
          open={open}
          close={() => open(null)}
          save={() => show("one")}
          research={() =>
            investigate({ ids: [detail.id], specialty: detail.specialty })
          }
        />
      )}
      {modal === "filters" ? (
        <Filters q={q} update={update} close={() => show("")} />
      ) : (
        modal && (
          <ListDialog
            mode={modal}
            current={current}
            lists={lists.data || []}
            ids={
              modal === "save"
                ? [...selected]
                : modal === "one" && detail
                  ? [detail.id]
                  : []
            }
            close={() => show("")}
            done={(id) => {
              show("");
              pick(new Set());
              notify(id ? "List saved" : "List deleted");
              if (list) navigate("lists", id);
            }}
          />
        )
      )}
      {research && (
        <Research selection={research} close={() => investigate(null)} />
      )}
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
    </main>
  );
}

export default function Home() {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30000, retry: 1, refetchOnWindowFocus: false },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <Workspace />
    </QueryClientProvider>
  );
}
