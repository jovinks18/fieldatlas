import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, base, Site, ErrorLine, nice, Info } from "./core";

type Line = { text: string; refs: string[] };
type Finding = {
  id: string;
  field: string;
  value: string;
  scopes: string[];
  purposes: string[];
  conflicts: string[];
  sources: number;
  pending: boolean;
  observations: {
    id: string;
    value: string;
    excerpt: string;
    scope: string;
    purpose: string | null;
    context: { id: string; excerpt: string } | null;
    conflict: string | null;
    review: string | null;
    decision: string;
    source: string;
    method: string;
  }[];
};
export type Brief = {
  sales_angle: import("./Sales").Hint | null;
  why: Line;
  persona: Line;
  action: Line;
  risks: Line[];
  verified: Line[];
  questions: Line[];
  opportunities: (Line & {
    scope: string;
    product: string;
    url: string;
    review: string;
  })[];
  refs: Record<string, { label: string; url: string }>;
  sources: Record<
    string,
    {
      url: string;
      domain: string;
      authority: string;
      outcome: string;
      reasons: string[];
      retrieved: string;
    }
  >;
  items: Finding[];
  raw: number;
  pending: number;
  mode: string;
  model: string;
  digest: string;
  can_request: boolean;
};

export function useBrief(site: Site) {
  const route =
    "/accounts/" + site.id + "/intelligence?specialty=" + site.specialty;
  const query = useQuery({
    queryKey: ["intelligence", route],
    queryFn: () => api<Brief>(route),
    staleTime: 0,
  });
  const [all, show] = useState(false);
  const [filter, select] = useState("");
  function reveal(id: string) {
    show(true);
    select("");
    requestAnimationFrame(() => {
      const node = document.getElementById(id) as HTMLDetailsElement | null;
      if (node) {
        node.open = true;
        node.scrollIntoView({ block: "start" });
        node.focus({ preventScroll: true });
      }
    });
  }
  return { route, query, all, show, filter, select, reveal };
}
export function Intelligence({
  brief,
}: {
  brief: ReturnType<typeof useBrief>;
}) {
  const client = useQueryClient();
  const { route, query, all, show, filter, select, reveal } = brief;
  const request = useMutation({
    mutationFn: (b: Brief) =>
      api(route, "POST", { model: b.model, digest: b.digest, authorize: true }),
    retry: false,
    onSettled: () => client.invalidateQueries({ queryKey: ["intelligence"] }),
  });
  const d = query.data;
  if (!d)
    return query.error ? (
      <ErrorLine error={query.error} />
    ) : (
      <p>Consolidating evidence…</p>
    );
  function cite(line: Line) {
    return (
      <>
        {line.text}{" "}
        {(line.refs[0]?.startsWith("F")
          ? line.refs.slice(0, 3)
          : line.refs
        ).map((id) => {
          const ref = d!.refs[id];
          return id.startsWith("F") ? (
            <button
              className="ref"
              key={id}
              title={ref.label}
              onClick={() => reveal(id)}
            >
              Finding {d!.items.findIndex((item) => item.id === id) + 1}
            </button>
          ) : (
            <a
              className="ref"
              href={ref.url}
              key={id}
              title={ref.label}
              target="_blank"
              rel="noreferrer"
            >
              {id === "CMS" ? "CMS" : ref.label}
            </a>
          );
        })}
        {line.refs[0]?.startsWith("F") && line.refs.length > 3 && (
          <button
            className="ref"
            onClick={() => {
              show(true);
              select("conflict");
              document.getElementById("findings")?.scrollIntoView();
            }}
          >
            All discrepancies
          </button>
        )}
      </>
    );
  }
  const items = d.items.filter((i) =>
    filter === "conflict" ? i.conflicts.length : !filter || i.field === filter,
  );
  return (
    <section className="intelligence">
      <h3>
        Supporting research <small>{d.mode}</small>
      </h3>
      {d.mode.includes("OpenAI") && <small>{d.model}</small>}
      <p>
        <b>Why this account</b> · {cite(d.why)}
      </p>
      <h3>Verified business facts</h3>
      {d.verified.length === 0 ? (
        <p>No verified business facts on file.</p>
      ) : (
        d.verified.map((x, i) => <p key={i}>{cite(x)}</p>)
      )}
      <h3>Unresolved risks</h3>
      {d.risks.map((x, i) => (
        <p key={i}>{cite(x)}</p>
      ))}
      {!d.risks.length && <p>Check pending findings before relying on them.</p>}
      <div className="hypotheses">
        <h3>Workflow ideas to test</h3>
        {d.opportunities.length === 0 && (
          <p>
            Defer product fit until the location and workflow are corroborated.
          </p>
        )}
        {d.opportunities.map((o) => (
          <p key={o.product}>
            <a target="_blank" rel="noreferrer" href={o.url}>
              Akomi · {o.product}
            </a>
            <small>
              {o.scope} · {o.review}
            </small>
            {cite(o)}
          </p>
        ))}
        <p>
          <b>Suggested buyer</b> · {cite(d.persona)}
        </p>
        <h3>Discovery questions</h3>
        <ol>
          {d.questions.map((q) => (
            <li key={q.text}>{cite(q)}</li>
          ))}
        </ol>
      </div>
      <p>
        <b>Next action</b> · {cite(d.action)}
      </p>
      {d.can_request && (
        <button
          className="outline"
          disabled={request.isPending}
          onClick={() => {
            if (
              window.confirm(
                "Authorize one paid OpenAI request for this account using " +
                  d.model +
                  "? Only public business counts and workflow categories will be sent.",
              )
            )
              request.mutate(d);
          }}
        >
          {request.isPending
            ? "Prioritizing…"
            : "Prioritize with OpenAI · paid"}
        </button>
      )}
      <ErrorLine error={request.error} />
      <h3 id="findings">Consolidated findings</h3>
      <p>
        {d.raw} discovery proposals · {d.items.length} findings · {d.pending}{" "}
        pending. Matching is provisional.
      </p>
      {!d.raw ? (
        <small>No discovery evidence for this location.</small>
      ) : (
        <>
          <select
            aria-label="Filter findings"
            value={filter}
            onChange={(e) => {
              select(e.target.value);
              show(false);
            }}
          >
            <option value="">All findings</option>
            <option value="conflict">Discrepancies</option>
            {[...new Set(d.items.map((i) => i.field))].sort().map((k) => (
              <option key={k} value={k}>
                {nice(k.replaceAll("_", " "))}
              </option>
            ))}
          </select>
          {!items.length && <p>No matching findings.</p>}
          {items.slice(0, all ? items.length : 4).map((i) => (
            <details id={i.id} key={i.id} tabIndex={-1}>
              <summary>
                {nice(i.field.replaceAll("_", " "))} · {i.value}
                <small>
                  {[...i.scopes, ...i.purposes].join(" · ")} · {i.sources}{" "}
                  source URLs · {i.observations.length} observations{" "}
                  {i.conflicts.length > 0 && "· Discrepancy"}
                </small>
              </summary>
              {i.conflicts.map((c) => (
                <p key={c}>{c}</p>
              ))}
              {i.observations.map((o) => {
                const s = d.sources[o.source];
                return (
                  <div key={o.id} className="original">
                    <a href={s.url} target="_blank" rel="noreferrer">
                      {s.domain} ↗
                    </a>{" "}
                    · {s.authority} · {s.outcome}
                    <small>
                      {s.retrieved} · {o.method}
                    </small>
                    <p>
                      {o.value} {o.purpose && " · " + o.purpose}
                    </p>
                    {o.excerpt !== o.value && <p>“{o.excerpt}”</p>}
                    {o.context && (
                      <small>Purpose clue · “{o.context.excerpt}”</small>
                    )}
                    <small>
                      {o.scope} · {o.decision}{" "}
                      {o.review && " · Source " + o.review} · {o.conflict}
                    </small>
                    <small>{s.reasons.join(" · ")}</small>
                  </div>
                );
              })}
            </details>
          ))}
          {items.length > 4 && (
            <button className="outline" onClick={() => show(!all)}>
              {all ? "Show fewer" : "Show all " + items.length + " findings"}
            </button>
          )}
        </>
      )}
    </section>
  );
}

const endpoint = "/integrations/openai";
type Settings = {
  configured: boolean;
  keychain: boolean;
  source: string;
  model: string;
  rates: Record<string, number[]>;
  allowed: boolean;
  usage: {
    inputs: number;
    outputs: number;
    cached: number;
    usd: number;
    unknown: number;
    attempts: number;
  };
};

export function ReasoningSettings() {
  const client = useQueryClient();
  const settings = useQuery({
    queryKey: ["intelligence", "settings"],
    queryFn: () => api<Settings>(endpoint),
  });
  const save = useMutation({
    mutationFn: async (arg: string | HTMLFormElement | null) => {
      if (typeof arg === "string")
        return api<Settings>(endpoint, "PUT", { model: arg });
      const body = arg ? String(new FormData(arg).get("secret")).trim() : "";
      arg?.reset();
      const res = await fetch(base + endpoint + "/credential", {
        method: arg ? "PUT" : "DELETE",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Fieldatlas": "local",
        },
        body,
        cache: "no-store",
      });
      if (!res.ok)
        throw Error("Check the key format and macOS Keychain access.");
      return api<Settings>(endpoint);
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["intelligence"] }),
  });
  const d = settings.data;
  if (!d) return <ErrorLine error={settings.error} />;
  const u = d.usage;
  return (
    <section className="settingsBlock">
      <div className="settingsHead">
        <h2>OpenAI</h2>
        <b>
          {d.configured ? "Key present · " + d.source : "No key configured"}
        </b>
      </div>
      <p>
        Optional.{" "}
        {d.allowed
          ? "Requires confirmation per account"
          : "Paid inference disabled"}
        .
        <Info about="OpenAI reasoning">
          <span className="perfExplain">
            Saving a key or picking a model sends no requests. Local briefs keep
            working without it.
          </span>
          <span className="perfExplain">
            <b>{d.model}</b>
            USD per million tokens, for input, cached input and output:{" "}
            {d.rates[d.model].join(" / ")}
          </span>
        </Info>
      </p>
      <label>
        Reasoning model{" "}
        <select
          value={d.model}
          disabled={save.isPending}
          onChange={(e) => save.mutate(e.target.value)}
        >
          {Object.keys(d.rates).map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      </label>
      {d.keychain ? (
        <form
          className="rowline flex-wrap"
          autoComplete="off"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(e.currentTarget);
          }}
        >
          <input
            type="password"
            name="secret"
            aria-label="OpenAI key"
            placeholder="OpenAI key"
            maxLength={512}
            autoComplete="off"
            required
          />
          <button className="outline" disabled={save.isPending}>
            Save OpenAI key to Keychain
          </button>
          {d.configured && (
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => {
                if (window.confirm("Remove the OpenAI key from Keychain?"))
                  save.mutate(null);
              }}
            >
              Remove OpenAI key
            </button>
          )}
        </form>
      ) : (
        <small>Use OPENAI_API_KEY in the backend environment.</small>
      )}
      <ErrorLine error={save.error} />
      <p>
        All models · {u.attempts} attempts · {u.inputs} input tokens ({u.cached}{" "}
        cached) · {u.outputs} output tokens · ${u.usd.toFixed(6)} estimated ·{" "}
        {u.unknown} attempts with unknown cost
      </p>
    </section>
  );
}
