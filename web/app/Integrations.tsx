"use client";
import { ReasoningSettings } from "./Intelligence";
import { useState } from "react";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  KeyRound,
  ExternalLink,
  Search,
  Cable,
  CircleStop,
} from "lucide-react";
import { api, base, Dialog, ErrorLine, nice, Info } from "./core";
export const endpoint = "/integrations/tavily";
export const modes = ["QUICK", "STANDARD", "DEEP"] as const;
export type Mode = (typeof modes)[number];
type Config = {
  enabled: boolean;
  stop: boolean;
  default: Mode;
  daily: number;
  monthly: number;
  per_batch: number;
  per_account: number;
  duration: number;
  timeout: number;
  concurrency: number;
  results: number;
  limits: Record<Mode, [number, number]>;
};
export type Integration = {
  name: string;
  config: Config;
  source: string;
  status: string;
  ready: boolean;
  keychain: boolean;
  last_validation: string | null;
  last_search: string | null;
  balance: number | null;
  available: number;
  local_available: number;
  daily_used: number;
  monthly_used: number;
  reported: number | null;
  cached: number;
  usd: number;
  price: number;
  error: string | null;
};
type Usage = {
  id: string;
  requested: string;
  operation: string;
  status: string;
  estimated: number;
  actual: number | null;
  latency_ms: number;
  cached: number;
  retry: number;
};
export function useTavily() {
  return useQuery({
    queryKey: ["integration"],
    queryFn: () => api<Integration>(endpoint),
    staleTime: 0,
  });
}
const date = (d: string | null) => (d ? new Date(d).toLocaleString() : "Never");
const fields = [
  ["daily", "Daily credits", 0, 5000],
  ["monthly", "Monthly credits", 0, 50000],
  ["per_account", "Daily credits per site", 1, 60],
  ["per_batch", "Credits per batch", 1, 60],
  ["duration", "Seconds per site", 10, 300],
  ["timeout", "API timeout (s)", 3, 25],
  ["concurrency", "Concurrent requests", 1, 2],
  ["results", "Results per query", 1, 10],
] as const;
function Controls({
  cfg,
  apply,
  pending,
}: {
  cfg: Config;
  apply: (c: Config) => void;
  pending: boolean;
}) {
  const [s, edit] = useState(cfg);
  return (
    <form
      className="settingsBlock"
      onSubmit={(e) => {
        e.preventDefault();
        apply(s);
      }}
    >
      <div className="settingsHead">
        <div className="perfTitle">
          <h2>Search limits</h2>
          <Info about="these limits">
            All depths use basic search. Limits include retries. Budgets reset
            at midnight UTC. Fieldatlas does not enable paid overages.
          </Info>
        </div>
        <button className="primary" disabled={pending}>
          Save settings
        </button>
      </div>
      <div className="settingGrid">
        <label>
          Research depth
          <select
            value={s.default}
            onChange={(e) => edit({ ...s, default: e.target.value as Mode })}
          >
            {modes.map((m) => (
              <option value={m} key={m}>
                {nice(m)}
              </option>
            ))}
          </select>
        </label>
        {fields.map(([k, label, min, max]) => (
          <label key={k}>
            {label}
            <input
              type="number"
              required
              min={min}
              max={max}
              value={s[k]}
              onChange={(e) => edit({ ...s, [k]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      <details>
        <summary>Search and source limits by depth</summary>
        {modes.map((m, i) => (
          <div className="settingGrid" key={m}>
            <strong>{nice(m)}</strong>
            {["Searches", "Source pages"].map((label, j) => (
              <label key={label}>
                {label}
                <input
                  type="number"
                  min={1}
                  max={
                    [
                      [2, 3],
                      [4, 6],
                      [8, 12],
                    ][i][j]
                  }
                  value={s.limits[m][j]}
                  onChange={(e) => {
                    const limits = structuredClone(s.limits);
                    limits[m][j] = Number(e.target.value);
                    edit({ ...s, limits });
                  }}
                />
              </label>
            ))}
          </div>
        ))}
      </details>
    </form>
  );
}
export default function Integrations({ openCrm }: { openCrm: () => void }) {
  const client = useQueryClient(),
    query = useTavily(),
    d = query.data;
  const ledger = useQuery({
    queryKey: ["usage"],
    queryFn: () => api<Usage[]>(endpoint + "/usage"),
  });
  const [connect, show] = useState(false),
    [message, say] = useState("");
  const update = useMutation({
    mutationFn: async (arg: Config | "test" | "remove" | HTMLFormElement) => {
      if (arg === "test") return api<Integration>(endpoint + "/test", "POST");
      if (arg === "remove" || arg instanceof HTMLFormElement) {
        const remove = arg === "remove";
        const key = remove
          ? ""
          : String(new FormData(arg as HTMLFormElement).get("secret")).trim();
        if (!remove) (arg as HTMLFormElement).reset();
        const res = await fetch(base + endpoint + "/credential", {
          method: remove ? "DELETE" : "PUT",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Fieldatlas": "local",
          },
          body: key,
          cache: "no-store",
        });
        if (!res.ok)
          throw Error(
            "Keychain unavailable or invalid key format. Use TAVILY_API_KEY in the backend shell.",
          );
        return api<Integration>(endpoint);
      }
      return api<Integration>(endpoint, "PUT", arg);
    },
    onMutate: () => say(""),
    onSuccess: (v, arg) => {
      show(false);
      client.setQueryData(["integration"], v);
      client.invalidateQueries({ queryKey: ["usage"] });
      client.invalidateQueries({ queryKey: ["research"] });
      say(
        arg === "test"
          ? v.error
            ? "Validation failed · " + v.error
            : "Connection validated"
          : arg === "remove"
            ? "Removed local credential"
            : arg instanceof HTMLFormElement
              ? "Saved securely. Test the connection to continue."
              : "Settings saved",
      );
    },
  });
  if (!d)
    return (
      <div className="empty">
        <ErrorLine error={query.error} />
        {query.isLoading && "Loading integrations…"}
      </div>
    );
  const cfg = d.config;
  return (
    <div className="settingsPage scroll perf">
      <div className="settingsContent">
        <h1>Integrations</h1>
        <section className="settingsBlock">
          <div className="settingsHead">
            <div className="rowline">
              <span className="settingMark">
                <Cable />
              </span>
              <div>
                <h2>Custom CRM</h2>
                <small>Read-only import, synced by hand</small>
              </div>
            </div>
            <button className="outline" onClick={openCrm}>
              Configure Custom CRM
            </button>
          </div>
        </section>
        <section className="settingsBlock">
          <div className="settingsHead">
            <div className="rowline">
              <span className="settingMark">
                <Search />
              </span>
              <div>
                <div className="perfTitle">
                  <h2>Tavily</h2>
                  <Info about="these controls">
                    Testing uses the usage endpoint and costs 0 estimated search
                    credits. Disabling keeps the key. Emergency stop cancels
                    queued and running discovery.
                  </Info>
                </div>
                <small>Finds practice websites</small>
              </div>
            </div>
            <span className={"connection " + (d.ready ? "ok" : "")}>
              {!cfg.enabled
                ? "Disabled"
                : cfg.stop
                  ? "Stopped"
                  : nice(d.status.replaceAll("_", " "))}
            </span>
          </div>
          <div className="settingGrid">
            {[
              ["Credential source", d.source],
              ["Last validation", date(d.last_validation)],
              ["Last successful search", date(d.last_search)],
              [
                "Plan credits remaining",
                d.balance === null ? "Unknown" : d.balance + " estimated",
              ],
              ["Local usage today", d.daily_used + " / " + cfg.daily],
              ["Local usage this month", d.monthly_used + " / " + cfg.monthly],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v}</b>
              </div>
            ))}
          </div>
          <div className="rowline flex-wrap">
            {d.keychain && (
              <button className="primary" onClick={() => show(true)}>
                <KeyRound />
                {d.source === "None" ? "Connect Tavily" : "Replace key"}
              </button>
            )}
            <button
              className="outline"
              disabled={
                d.source === "None" ||
                !cfg.enabled ||
                cfg.stop ||
                update.isPending
              }
              onClick={() => update.mutate("test")}
            >
              <Cable />
              Test connection
            </button>
            <button
              className="outline"
              disabled={update.isPending}
              onClick={() => update.mutate({ ...cfg, enabled: !cfg.enabled })}
            >
              {cfg.enabled ? "Disable" : "Enable"}
            </button>
            {d.source === "macOS Keychain" && (
              <button
                disabled={update.isPending}
                onClick={() => {
                  if (confirm("Remove the Tavily key from macOS Keychain?"))
                    update.mutate("remove");
                }}
              >
                Remove key
              </button>
            )}
            <button
              className="stopButton"
              disabled={update.isPending}
              onClick={() => update.mutate({ ...cfg, stop: !cfg.stop })}
            >
              <CircleStop />
              {cfg.stop ? "Resume discovery" : "Emergency stop"}
            </button>
          </div>
          {d.source === "None" && (
            <div className="setupNote">
              <a
                href="https://app.tavily.com/"
                target="_blank"
                rel="noreferrer"
              >
                Get a Tavily API key <ExternalLink />
              </a>
              <p>
                {d.keychain
                  ? "Connect securely with macOS Keychain or set "
                  : "Set "}
                <code>TAVILY_API_KEY</code> in the backend shell. Restart with{" "}
                <code>make dev</code> after environment changes, then test the
                connection.
              </p>
            </div>
          )}
          {(message || d.error) && (
            <div className="setupNote" role="status">
              {message || d.error}
            </div>
          )}
          <ErrorLine error={update.error} />
        </section>
        <Controls
          key={JSON.stringify(cfg)}
          cfg={cfg}
          apply={update.mutate}
          pending={update.isPending}
        />
        <section className="settingsBlock">
          <div className="perfTitle">
            <h2>Usage this month</h2>
            <Info about="these estimates">
              Priced at ${d.price} per credit. Local estimates include uncertain
              attempts. The plan allowance is a snapshot adjusted for local
              reservations. Other tools may also spend credits.
            </Info>
          </div>
          <div className="settingGrid">
            {[
              ["Reported credits", d.reported ?? "Unknown"],
              ["Estimated cost", "$" + d.usd.toFixed(3)],
              ["Cache hits", d.cached],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v}</b>
              </div>
            ))}
          </div>
          <ErrorLine error={ledger.error} />
          {ledger.data?.length === 0 ? (
            <p>No provider requests recorded.</p>
          ) : (
            ledger.data?.map((u) => (
              <div className="usageRow" key={u.id}>
                <span>{date(u.requested)}</span>
                <b>
                  {u.operation} · {u.status}
                </b>
                <span>
                  {u.actual ?? "—"} reported / {u.estimated} estimated ·{" "}
                  {u.latency_ms} ms
                </span>
              </div>
            ))
          )}
        </section>
        <ReasoningSettings />
      </div>
      {connect && (
        <Dialog title="Connect Tavily" close={() => show(false)}>
          <form
            className="dialogbody"
            autoComplete="off"
            onSubmit={(e) => {
              e.preventDefault();
              update.mutate(e.currentTarget);
            }}
          >
            <label>
              API key
              <input
                type="password"
                name="secret"
                required
                autoFocus
                autoComplete="off"
                maxLength={220}
                placeholder="Enter your Tavily key"
              />
            </label>
            <p>
              The local backend stores this key in macOS Keychain. It stays
              outside the workspace database.
            </p>
            <ErrorLine error={update.error} />
            <button disabled={update.isPending} className="primary">
              Save to Keychain
            </button>
          </form>
        </Dialog>
      )}
    </div>
  );
}
