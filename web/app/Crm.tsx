"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronLeft,
  KeyRound,
  Cable,
  ShieldCheck,
  RefreshCw,
  Plus,
  Trash2,
  Eye,
  Database,
  LockKeyhole,
} from "lucide-react";
import { api, base, ErrorLine, Dialog, Info } from "./core";
import "./crm.css";

const route = "/integrations/crm";
type Pairs = Record<string, string>;
type Resource = {
  path: string;
  items: string;
  fields: Pairs;
  pagination: string;
  parameter: string;
  size_parameter: string;
  size: number;
  start: number;
  next_cursor: string;
  since: string;
};
type Settings = {
  base_url: string;
  auth: string;
  header: string;
  resources: Record<string, Resource>;
  stages: Pairs;
  activity_types: Pairs;
  budget: number;
  retries: number;
  timeout: number;
};
type Run = {
  started: string;
  finished: string | null;
  status: string;
  requests: number;
  imported: number;
  unchanged: number;
  archived: number;
  error: string | null;
};
type State = {
  config: Settings | null;
  fields: Record<string, string[]>;
  required: Record<string, string[]>;
  stage_options: string[];
  activity_options: string[];
  metrics: Record<string, string[]>;
  availability: Pairs;
  missing: Record<string, string[]>;
  keychain: boolean;
  bound: boolean;
  configured: boolean;
  health: string;
  validated: string | null;
  error: string | null;
  last_sync: string | null;
  runs: Run[];
  matches: Record<string, number>;
  unclassified: number;
};
type Preview = {
  arrays: string[];
  paths: Pairs;
  valid: boolean;
  sampled: number;
  populated: Record<string, number>;
};
type Review = {
  resource: string;
  external_id: string;
  reason: string;
  candidates: string[];
};
const blank: Resource = {
  path: "",
  items: "",
  fields: {},
  pagination: "single",
  parameter: "",
  size_parameter: "",
  size: 100,
  start: 1,
  next_cursor: "",
  since: "",
};
const defaults: Settings = {
  base_url: "",
  auth: "bearer",
  header: "X-API-Key",
  resources: {},
  stages: {},
  activity_types: {},
  budget: 30,
  retries: 1,
  timeout: 8,
};
const label = (k: string) =>
  k
    .replaceAll("_", " ")
    .replace(/^./, (s) => s.toUpperCase())
    .replace(/\bid\b/g, "ID")
    .replace(/\bcms\b/i, "CMS")
    .replace(/\bzip\b/i, "ZIP");
const date = (s: string | null) => (s ? new Date(s).toLocaleString() : "Never");
const names: Pairs = {
  organizations: "Organizations",
  locations: "Practice locations",
  activities: "Calls, visits, meetings and demos",
  tasks: "Follow-up tasks",
  partners: "Channel partners",
};
const display = (s: string) => names[s] || label(s);

function Codes({
  title,
  values,
  options,
  save,
}: {
  title: string;
  values: Pairs;
  options: string[];
  save: (p: Pairs) => void;
}) {
  const [code, setCode] = useState(""),
    [meaning, setMeaning] = useState(options[0]);
  return (
    <div className="crmCodes">
      <h3>{title}</h3>
      {Object.entries(values).map(([k, v]) => (
        <div className="settingsHead" key={k}>
          <span>
            {k} → {label(v)}
          </span>
          <button
            aria-label={"Remove " + k}
            onClick={() => {
              const next = { ...values };
              delete next[k];
              save(next);
            }}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <div className="rowline flex-wrap">
        <input
          aria-label={title + " source value"}
          placeholder="Exact CRM value"
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
        <select
          aria-label={title + " meaning"}
          value={meaning}
          onChange={(e) => setMeaning(e.target.value)}
        >
          {options.map((v) => (
            <option key={v} value={v}>
              {label(v)}
            </option>
          ))}
        </select>
        <button
          className="outline"
          disabled={!code.trim()}
          onClick={() => {
            save({ ...values, [code.trim()]: meaning });
            setCode("");
          }}
        >
          <Plus />
          Map value
        </button>
      </div>
    </div>
  );
}

function History({ d }: { d: State }) {
  const [offset, page] = useState(0);
  const queue = useQuery({
    queryKey: ["crm", "review", offset, d.config?.base_url, d.last_sync],
    enabled: !!d.matches.review,
    queryFn: () => api<Review[]>(route + "/review?offset=" + offset),
  });
  return (
    <>
      <section className="settingsBlock">
        <div className="settingsHead">
          <h2>Sync history</h2>
          <small>Latest 20</small>
        </div>
        {!d.runs.length ? (
          <p>
            No sync attempts. A connection test or preview won’t import records.
          </p>
        ) : (
          d.runs.map((r, i) => (
            <div className="crmRun" key={i}>
              <b>{label(r.status)}</b>
              <span>{date(r.started)}</span>
              <span>{r.requests} requests</span>
              <span>
                {r.imported} updated · {r.unchanged} unchanged · {r.archived}{" "}
                archived
              </span>
              {r.error && <p className="error">{r.error}</p>}
            </div>
          ))
        )}
      </section>
      <section className="settingsBlock">
        <div className="settingsHead">
          <div className="perfTitle">
            <h2>Practice matching</h2>
            <Info about="matching">
              Organizations and branches link separately. Uncertain matches stay
              apart, and no imported field changes a verified practice record.
            </Info>
          </div>
        </div>
        <div className="settingGrid">
          {["linked", "review", "unmatched"].map((k) => (
            <div key={k}>
              <small>{k === "review" ? "Needs review" : label(k)}</small>
              <b>{d.last_sync ? d.matches[k] || 0 : "—"}</b>
            </div>
          ))}
        </div>
        <ErrorLine error={queue.error} />
        {queue.data?.map((m) => (
          <div className="crmRun" key={m.resource + m.external_id}>
            <b>
              {display(m.resource)} · {m.external_id}
            </b>
            <span>{m.reason}</span>
            <small>Candidate IDs · {m.candidates.join(", ")}</small>
          </div>
        ))}
        {d.matches.review > 25 && (
          <div className="rowline">
            <button disabled={!offset} onClick={() => page(offset - 25)}>
              Previous
            </button>
            <button
              disabled={offset + 25 >= d.matches.review}
              onClick={() => page(offset + 25)}
            >
              Next
            </button>
          </div>
        )}
      </section>
      <section className="settingsBlock">
        <div className="settingsHead">
          <div className="perfTitle">
            <h2>Metric availability</h2>
            <Info about="availability">
              Based on saved mappings. Mapped fields still need populated
              records and valid links.
            </Info>
          </div>
        </div>
        {d.unclassified > 0 && (
          <div className="perfWarn">
            <p>
              <b>{d.unclassified} active opportunities</b> have no stage
              classification.
            </p>
          </div>
        )}
        {Object.entries(d.metrics).map(([key, gaps]) => (
          <div className="crmMetric" key={key}>
            <b>{key}</b>
            <span>
              {gaps.length
                ? "Missing " +
                  gaps
                    .map((v) => v.replaceAll("_", " ").replace(".", " / "))
                    .join(", ")
                : d.availability[key]}
            </span>
          </div>
        ))}
      </section>
    </>
  );
}

function Editor({ d, back }: { d: State; back: () => void }) {
  const cache = useQueryClient();
  const [cfg, set] = useState(d.config || defaults),
    [tab, change] = useState("Setup");
  const [selected, select] = useState(
    Object.keys(cfg.resources)[0] || "organizations",
  );
  const [preview, show] = useState<Preview | null>(null),
    [dialog, open] = useState(false),
    [message, say] = useState("");
  const r = cfg.resources[selected] || blank;
  const dirty = JSON.stringify(cfg) !== JSON.stringify(d.config || defaults);
  const saved = !!d.config && !dirty;
  const canRead = saved && d.configured;
  const missing = Object.entries(d.missing).filter(([, gaps]) => gaps.length);
  function edit(changes: Partial<Settings>) {
    set({ ...cfg, ...changes });
    say("");
  }
  function update(changes: Partial<Resource>) {
    if (changes.path !== undefined || changes.items !== undefined) show(null);
    edit({ resources: { ...cfg.resources, [selected]: { ...r, ...changes } } });
  }
  function switchResource(value: string) {
    select(value);
    show(null);
    say("");
  }
  const command = useMutation({
    mutationFn: async (action: string | HTMLFormElement) => {
      if (action === "save") {
        await api(route, "PUT", cfg);
        return "Configuration saved. Test before syncing.";
      }
      if (typeof action !== "string" || action === "disconnect") {
        const value =
          typeof action === "string"
            ? ""
            : String(new FormData(action).get("secret")).trim();
        if (typeof action !== "string") action.reset();
        const res = await fetch(base + route + "/credential", {
          method: typeof action === "string" ? "DELETE" : "PUT",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Fieldatlas": "local",
          },
          body: value,
          cache: "no-store",
        });
        if (!res.ok)
          throw Error(
            "Credential update failed. Check token format and macOS Keychain access.",
          );
        open(false);
        show(null);
        return value
          ? "Credential stored in macOS Keychain. Test the connection."
          : "Disconnected. Local imports retained.";
      }
      if (action === "preview") {
        const v = await api<Preview>(
          route + "/preview?resource=" + selected,
          "POST",
        );
        show(v);
        return v.valid
          ? "Read-only preview · " + v.sampled + " sampled records"
          : "Choose an array path, save and preview again.";
      }
      await api(route + "/" + action, "POST");
      return action === "sync"
        ? "Import completed. See sync history."
        : "The first resource returned a records array. Check each mapping before syncing.";
    },
    onMutate: (arg) => {
      say("");
      if (arg === "preview" || arg === "save") show(null);
    },
    onSuccess: async (msg, arg) => {
      const next = await api<State>(route);
      cache.setQueryData(["crm"], next);
      if (arg === "save" && next.config) set(next.config);
      say(msg);
    },
    onError: () => cache.invalidateQueries({ queryKey: ["crm"] }),
  });
  const busy = command.isPending;
  const first = Object.keys(cfg.resources)[0];
  const canSave =
    cfg.base_url.startsWith("https://") &&
    !!first &&
    Object.values(cfg.resources).every((item) => item.path.startsWith("/"));
  const actions = (
    <div className="rowline flex-wrap">
      <button
        className="outline"
        disabled={!canRead || busy}
        onClick={() => command.mutate("test")}
      >
        <Cable />
        Test connection
      </button>
      <button
        className="primary"
        disabled={!canRead || !d.validated || !!missing.length || busy}
        onClick={() => command.mutate("sync")}
      >
        <RefreshCw />
        Sync now
      </button>
      <button
        disabled={!d.bound || busy}
        onClick={() => {
          if (
            window.confirm(
              "Remove the CRM credential from Keychain? Local commercial records will be retained.",
            )
          )
            command.mutate("disconnect");
        }}
      >
        Disconnect
      </button>
    </div>
  );
  return (
    <div className="settingsPage scroll perf">
      <div className="settingsContent crm">
        <button className="textLink" onClick={back}>
          <ChevronLeft />
          Integrations
        </button>
        <div className="settingsHead">
          <div>
            <h1>Custom CRM</h1>
          </div>
          <span className="crmHealth">
            <i
              className={d.configured && d.validated && !d.error ? "ok" : ""}
            />
            {d.health}
          </span>
        </div>
        <div className="perfSwitch crmTabs">
          {["Setup", "Field mapping", "Connection"].map((t) => (
            <button
              key={t}
              aria-pressed={tab === t}
              onClick={() => {
                change(t);
                say("");
                command.reset();
              }}
              disabled={busy}
            >
              {t}
            </button>
          ))}
        </div>
        {message && (
          <p className="crmMessage" role="status">
            {message}
          </p>
        )}
        <ErrorLine error={command.error} />
        {d.error && !command.error && <p className="error">{d.error}</p>}
        <fieldset disabled={busy}>
          {tab === "Setup" && (
            <>
              <section className="settingsBlock">
                <div className="settingsHead">
                  <h2>Trusted connection</h2>
                  <small className="rowline">
                    <ShieldCheck /> HTTPS · GET only
                  </small>
                </div>
                <div className="settingGrid">
                  <label className="crmWide">
                    Base URL
                    <input
                      type="url"
                      autoComplete="off"
                      value={cfg.base_url}
                      disabled={d.bound}
                      placeholder="Enter the approved HTTPS base URL"
                      onChange={(e) => edit({ base_url: e.target.value })}
                    />
                  </label>
                  <label>
                    Authentication
                    <select
                      value={cfg.auth}
                      disabled={d.bound}
                      onChange={(e) => edit({ auth: e.target.value })}
                    >
                      <option value="bearer">Bearer token</option>
                      <option value="api_key">API key</option>
                    </select>
                  </label>
                  {cfg.auth === "api_key" && (
                    <label>
                      API key header
                      <input
                        disabled={d.bound}
                        value={cfg.header}
                        onChange={(e) => edit({ header: e.target.value })}
                      />
                    </label>
                  )}
                </div>
                <p>
                  {d.bound
                    ? "Disconnect before changing the trusted connection."
                    : "Use the CRM administrator’s approved origin. Keep credentials out of URLs and field paths."}
                </p>
                <div className="settingsHead crmKey">
                  <div>
                    <b>macOS Keychain</b>
                    <small>
                      {!d.keychain
                        ? "Secure storage unavailable on this backend."
                        : d.configured
                          ? "Credential stored."
                          : !saved
                            ? "Save the connection and a resource path first."
                            : "Use a credential restricted to read-only scope."}
                    </small>
                  </div>
                  <button
                    className="outline"
                    disabled={!saved || !d.keychain}
                    onClick={() => open(true)}
                  >
                    <KeyRound />
                    {d.bound ? "Replace credential" : "Store credential"}
                  </button>
                </div>
              </section>
            </>
          )}
          {tab !== "Connection" && (
            <section className="settingsBlock">
              <div className="settingsHead">
                <h2>
                  {tab === "Setup"
                    ? "Commercial resources"
                    : "Map commercial fields"}
                </h2>
                {tab === "Field mapping" && (
                  <button
                    className="outline"
                    disabled={!canRead || !cfg.resources[selected]}
                    onClick={() => command.mutate("preview")}
                  >
                    <Eye />
                    Preview response
                  </button>
                )}
                {tab === "Setup" && cfg.resources[selected] && (
                  <button
                    onClick={() => {
                      const next = { ...cfg.resources };
                      delete next[selected];
                      edit({ resources: next });
                      switchResource(Object.keys(next)[0] || "organizations");
                    }}
                  >
                    Remove resource
                  </button>
                )}
              </div>
              <div className="settingGrid">
                <label>
                  Resource
                  <select
                    value={selected}
                    onChange={(e) => switchResource(e.target.value)}
                  >
                    {Object.keys(d.fields).map((k) => (
                      <option key={k} value={k}>
                        {display(k)}
                        {cfg.resources[k] ? " ✓" : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Resource path
                  <input
                    value={r.path}
                    placeholder="Relative path starting with /"
                    onChange={(e) => update({ path: e.target.value })}
                  />
                </label>
                <label>
                  Records array path
                  <input
                    list="crm-arrays"
                    value={r.items}
                    placeholder="Blank for a root array"
                    onChange={(e) => update({ items: e.target.value })}
                  />
                </label>
              </div>
              <datalist id="crm-arrays">
                {preview?.arrays.filter(Boolean).map((k) => (
                  <option key={k} value={k} />
                ))}
              </datalist>
              {tab === "Setup" ? (
                <>
                  <p>Only resources with a path are read.</p>
                  <div className="settingGrid">
                    <label>
                      Pagination
                      <select
                        value={r.pagination}
                        onChange={(e) =>
                          update({
                            pagination: e.target.value,
                            start: e.target.value === "page" ? 1 : 0,
                            parameter: "",
                            next_cursor: "",
                          })
                        }
                      >
                        <option value="single">Single response</option>
                        <option value="page">Page number</option>
                        <option value="offset">Offset</option>
                        <option value="cursor">Cursor</option>
                      </select>
                    </label>
                    <label>
                      Incremental parameter
                      <input
                        value={r.since}
                        placeholder="Blank for a full read"
                        onChange={(e) => update({ since: e.target.value })}
                      />
                    </label>
                    <label>
                      Page size parameter
                      <input
                        value={r.size_parameter}
                        placeholder="Optional query key"
                        onChange={(e) =>
                          update({ size_parameter: e.target.value })
                        }
                      />
                    </label>
                    {r.size_parameter && (
                      <label>
                        Page size
                        <input
                          type="number"
                          min="1"
                          max="500"
                          value={r.size}
                          onChange={(e) => update({ size: +e.target.value })}
                        />
                      </label>
                    )}
                    {r.pagination !== "single" && (
                      <label>
                        Paging parameter
                        <input
                          value={r.parameter}
                          onChange={(e) =>
                            update({ parameter: e.target.value })
                          }
                        />
                      </label>
                    )}
                    {["page", "offset"].includes(r.pagination) && (
                      <label>
                        Starting value
                        <input
                          type="number"
                          min="0"
                          value={r.start}
                          onChange={(e) => update({ start: +e.target.value })}
                        />
                      </label>
                    )}
                    {r.pagination === "cursor" && (
                      <label>
                        Next cursor JSON path
                        <input
                          value={r.next_cursor}
                          onChange={(e) =>
                            update({ next_cursor: e.target.value })
                          }
                        />
                      </label>
                    )}
                  </div>
                  {r.since && (
                    <small>
                      Map Updated at to an offset-aware timestamp. The first
                      read uses no checkpoint.
                    </small>
                  )}
                  <details>
                    <summary>
                      Request limits · {cfg.budget} requests per operation
                    </summary>
                    <div className="settingGrid">
                      {(["budget", "timeout", "retries"] as const).map(
                        (key, i) => (
                          <label key={key}>
                            {
                              [
                                "Request budget",
                                "Timeout (seconds)",
                                "Retry limit",
                              ][i]
                            }
                            <input
                              type="number"
                              min={[1, 2, 0][i]}
                              max={[120, 20, 2][i]}
                              value={cfg[key]}
                              onChange={(e) => edit({ [key]: +e.target.value })}
                            />
                          </label>
                        ),
                      )}
                    </div>
                  </details>
                </>
              ) : (
                <>
                  <p>
                    {preview
                      ? "Only field paths, types and presence counts are shown."
                      : "Enter nested JSON paths using dots. Preview a configured resource to select actual response fields."}
                  </p>
                  <datalist id="crm-paths">
                    {Object.entries(preview?.paths || {}).map(([key, type]) => (
                      <option key={key} value={key}>
                        {type}
                      </option>
                    ))}
                  </datalist>
                  <div className="crmFields">
                    <div className="crmField">
                      <b>Fieldatlas field</b>
                      <b>CRM field path</b>
                      <b>Preview</b>
                    </div>
                    {d.fields[selected].map((k) => {
                      const required =
                        k === "external_id" ||
                        d.required[selected]?.includes(k) ||
                        (k === "updated_at" && r.since);
                      const path = r.fields[k];
                      return (
                        <div className="crmField" key={k}>
                          <label htmlFor={"crm-" + k}>
                            {label(k)}
                            {required && <small>Required</small>}
                          </label>
                          <input
                            list="crm-paths"
                            id={"crm-" + k}
                            autoComplete="off"
                            placeholder={
                              required ? "Enter a source field" : "Not mapped"
                            }
                            value={path || ""}
                            onChange={(e) => {
                              const fields = { ...r.fields };
                              if (e.target.value) fields[k] = e.target.value;
                              else delete fields[k];
                              update({ fields });
                            }}
                          />
                          <span>
                            {preview && path
                              ? (preview.paths[path] || "Not found") +
                                (preview.populated[path] !== undefined
                                  ? " · " +
                                    preview.populated[path] +
                                    "/" +
                                    preview.sampled
                                  : "")
                              : "—"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                  {selected === "ownership_history" && (
                    <p>Map exactly one ownership target per change.</p>
                  )}
                  {d.fields[selected].includes("stage") && (
                    <Codes
                      title="Stage definitions"
                      values={cfg.stages}
                      options={d.stage_options}
                      save={(stages) => edit({ stages })}
                    />
                  )}
                  {selected === "activities" && (
                    <Codes
                      title="Activity types"
                      values={cfg.activity_types}
                      options={d.activity_options}
                      save={(activity_types) => edit({ activity_types })}
                    />
                  )}
                  <p className="crmPrivacy">
                    <LockKeyhole />
                    Business fields only. Exclude patient information, clinical
                    records, notes and recordings.
                  </p>
                </>
              )}
            </section>
          )}
          {tab !== "Connection" ? (
            <div className="settingsHead crmFooter">
              <p>
                {!canSave
                  ? "Enter the approved base URL and a resource path."
                  : dirty
                    ? "Saving changes resets the sync checkpoint."
                    : missing.length
                      ? "Finish required mappings before syncing."
                      : "Configuration saved."}
              </p>
              <button
                className="primary"
                disabled={!dirty || !canSave}
                onClick={() => command.mutate("save")}
              >
                Save configuration
              </button>
            </div>
          ) : (
            <>
              <section className="settingsBlock">
                <div className="settingsHead">
                  <h2>Connection health</h2>
                  <small>Manual operations only</small>
                </div>
                <div className="settingGrid">
                  {[
                    [
                      "Credential",
                      d.configured ? "macOS Keychain" : "Not connected",
                    ],
                    ["Last successful test", date(d.validated)],
                    ["Last successful sync", date(d.last_sync)],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <small>{k}</small>
                      <b>{v}</b>
                    </div>
                  ))}
                </div>
                <div className="crmNotice">
                  <Database />
                  <p>
                    {dirty
                      ? "Save your changes before testing or syncing."
                      : !d.config
                        ? "Request the approved base URL, read-only resource paths and response schema from the CRM administrator."
                        : !d.configured
                          ? "Store a read-only credential in Setup to test this connection."
                          : "Test reads the first page of " +
                            display(first) +
                            ". Sync reads all configured resources."}
                  </p>
                </div>
                {missing.map(([name, fields]) => (
                  <p key={name}>
                    {display(name)} needs {fields.map(label).join(", ")}.
                  </p>
                ))}
                {actions}
              </section>
              <History d={d} />
            </>
          )}
        </fieldset>
        {busy && <p role="status">Working…</p>}
        {dialog && (
          <Dialog title="Store CRM credential" close={() => open(false)}>
            <form
              className="dialogbody"
              onSubmit={(e) => {
                e.preventDefault();
                command.mutate(e.currentTarget);
              }}
            >
              <p>Trusted base · {d.config?.base_url}</p>
              <label>
                {cfg.auth === "bearer" ? "Bearer token" : "API key"}
                <input
                  required
                  name="secret"
                  type="password"
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={4096}
                />
              </label>
              <ErrorLine error={command.error} />
              <button className="primary" disabled={busy}>
                Save to Keychain
              </button>
            </form>
          </Dialog>
        )}
      </div>
    </div>
  );
}
export default function Crm({ back }: { back: () => void }) {
  const q = useQuery({
    queryKey: ["crm"],
    queryFn: () => api<State>(route),
    staleTime: 0,
  });
  return q.data ? (
    <Editor d={q.data} back={back} />
  ) : (
    <div className="empty">
      <ErrorLine error={q.error} />
      {q.isLoading && "Loading CRM settings…"}
    </div>
  );
}
