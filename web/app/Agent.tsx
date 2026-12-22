import { Fragment, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ExternalLink,
  LoaderCircle,
  MapPin,
  Plus,
  X,
} from "lucide-react";
import { ErrorLine, Info, Site, api, nice, specialties } from "./core";

type Source = { url: string; title: string; quote: string };
type Reason = { text: string; source?: Source | null };
type Aside = {
  id: string;
  specialty: string;
  name: string;
  reason: string;
  source?: Source | null;
};
type Choice = {
  id: string;
  score: number;
  owner: string;
  confirmed: boolean;
  reasons: Reason[];
  site: Site;
};
export type AgentRun = {
  id: string;
  request: string;
  status: "RUNNING" | "READY" | "APPROVED" | "FAILED" | "CANCELLED";
  error: string | null;
  list_id: string | null;
  searches: number;
  used: number;
  steps: { seq: number; kind: string; text: string }[];
  result: {
    target: number;
    strict: boolean;
    picks: Choice[];
    skipped: Aside[];
    large: Aside[];
    customers: Aside[];
  } | null;
};
export type AgentState = {
  blocker: string | null;
  place: string;
  model: string;
  searches: number;
  last: AgentRun | null;
};
/** The last run in this market, refreshed while it is working. */
export function useAgent(market: string, enabled: boolean) {
  return useQuery({
    queryKey: ["agent", market],
    enabled,
    queryFn: () => api<AgentState>("/agent?" + new URLSearchParams({ market })),
    refetchInterval: (query) =>
      query.state.data?.last?.status === "RUNNING" ? 1000 : false,
  });
}
function Link({ source }: { source?: Source | null }) {
  // Page addresses come from search results, so only open web links.
  if (!source || !/^https?:\/\//.test(source.url)) return null;
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      title={"“" + source.quote + "”"}
    >
      Source
      <ExternalLink />
    </a>
  );
}
function Others({
  title,
  rows,
  children,
}: {
  title: string;
  rows: Aside[];
  children?: React.ReactNode;
}) {
  if (!rows.length) return null;
  return (
    <details className="agentOthers">
      <summary>
        {title}
        <span>{rows.length}</span>
      </summary>
      {children}
      <ul>
        {rows.map((r) => (
          <li key={r.id}>
            <b>{nice(r.name)}</b>
            <span>
              {r.reason} <Link source={r.source} />
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
export function AgentPanel({
  market,
  place,
  data,
  selected,
  pick,
  hover,
  highlight,
  active,
  focus,
  open,
  close,
  openList,
  addToDay,
  locate,
  locating,
  notify,
}: {
  market: string;
  place: string;
  data?: AgentState;
  selected: Set<string>;
  pick: (ids: Set<string>) => void;
  hover: string;
  highlight: (id: string) => void;
  active: string;
  focus: (id: string) => void;
  open: (s: Site) => void;
  close: () => void;
  openList: (id: string) => void;
  addToDay: (sites: Site[]) => void;
  locate: (ids: string[]) => void;
  locating: boolean;
  notify: (text: string) => void;
}) {
  const client = useQueryClient();
  const [request, write] = useState("");
  const run = data?.last;
  const working = run?.status === "RUNNING";
  const found = run?.result;
  const city = place.split(",")[0];
  const suggestion = "Find me 15 practices to visit in " + city;
  const show = (last: AgentRun) =>
    client.setQueryData<AgentState>(
      ["agent", market],
      (d) => d && { ...d, last },
    );
  const ask = useMutation({
    mutationFn: () =>
      api<AgentRun>("/agent/runs", "POST", {
        market,
        request: request.trim() || suggestion,
      }),
    onSuccess: show,
  });
  const stop = useMutation({
    mutationFn: () =>
      api<AgentRun>("/agent/runs/" + run!.id + "/cancel", "POST"),
    onSuccess: show,
  });
  const approve = useMutation({
    mutationFn: (name: string) =>
      api<{ id: string; size: number }>(
        "/agent/runs/" + run!.id + "/approve",
        "POST",
        {
          name,
          ids: found!.picks.map((p) => p.id).filter((i) => selected.has(i)),
        },
      ),
    onSuccess: async () => {
      await client.invalidateQueries();
      notify("List saved");
    },
  });
  const large = useMutation({
    mutationFn: () =>
      api("/agent/runs/" + run!.id + "/large", "POST", {
        name: (city + " large groups").slice(0, 80),
        ids: found!.large.map((x) => x.id),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["lists"] });
      notify("Large groups saved to their own list");
    },
  });
  // Start with every pick chosen, except unconfirmed ones when the rep asked for
  // independent practices.
  useEffect(() => {
    if (run?.status === "READY" && run.result)
      pick(
        new Set(
          run.result.picks
            .filter((p) => p.confirmed || !run.result!.strict)
            .map((p) => p.id),
        ),
      );
  }, [run?.id, run?.status]);
  const chosen = found?.picks.filter((p) => selected.has(p.id)).length || 0;
  const unmapped =
    found?.picks.filter((p) => p.site.status !== "MATCHED").map((p) => p.id) ||
    [];
  return (
    <>
      <div className="toolbar agentTop">
        <h2>Find practices</h2>
        <Info about="Find practices">
          Your request, practice names and public web text go to Google Gemini,
          which may use them to improve its products. Customer names, CRM data
          and rep notes are never sent. Do not type them here. Each search uses
          one Tavily credit.
        </Info>
        <button aria-label="Close Find practices" onClick={close}>
          <X />
        </button>
      </div>
      <div className="cards scroll agent">
        {data?.blocker && !working && (
          <p className="agentNote" role="status">
            {data.blocker}
          </p>
        )}
        {!working && (
          <form
            className="agentAsk"
            onSubmit={(e) => {
              e.preventDefault();
              ask.mutate();
            }}
          >
            <textarea
              aria-label="What to find"
              rows={2}
              maxLength={300}
              placeholder={suggestion}
              value={request}
              onChange={(e) => write(e.target.value)}
            />
            <div>
              <small>Up to {data?.searches ?? 40} searches</small>
              <button
                className={found ? "outline" : "primary"}
                disabled={!data || !!data.blocker || ask.isPending}
              >
                {found ? "Search again" : "Find practices"}
              </button>
            </div>
          </form>
        )}
        <ErrorLine
          error={ask.error || stop.error || approve.error || large.error}
        />
        {run && (working || !found) && (
          <section className="agentSteps" aria-live="polite">
            <header>
              <h3>{working ? "Working" : "Stopped"}</h3>
              <small>
                {run.used} of {run.searches} searches
              </small>
              {working && (
                <button
                  className="outline"
                  disabled={stop.isPending}
                  onClick={() => stop.mutate()}
                >
                  Stop
                </button>
              )}
            </header>
            <Steps run={run} />
            {run.error && run.status === "FAILED" && (
              <p className="agentNote">{run.error}</p>
            )}
          </section>
        )}
        {found && (
          <>
            <header className="agentHead">
              <h3>
                {found.picks.length}{" "}
                {found.picks.length === 1 ? "practice" : "practices"} to visit
              </h3>
              {found.picks.length < found.target && (
                <small>You asked for {found.target}</small>
              )}
              {!!unmapped.length && (
                <button
                  className="outline"
                  disabled={locating}
                  title="Look up these public business addresses with the US Census Geocoder"
                  onClick={() => locate(unmapped)}
                >
                  <MapPin />
                  {locating
                    ? "Mapping…"
                    : unmapped.length === found.picks.length
                      ? "Show on map"
                      : "Map " + unmapped.length + " more"}
                </button>
              )}
            </header>
            {run!.error && <p className="agentNote">{run!.error}</p>}
            {found.picks.map((p, i) => (
              <Fragment key={p.id}>
                {(i === 0 || found.picks[i - 1].confirmed !== p.confirmed) && (
                  <h4 className={"agentGroup" + (p.confirmed ? " ok" : "")}>
                    {p.confirmed ? "Independent" : "Ownership not confirmed"}
                    <span>
                      {
                        found.picks.filter((x) => x.confirmed === p.confirmed)
                          .length
                      }
                    </span>
                  </h4>
                )}
                <div
                  data-id={p.id}
                  className={
                    "card pick " +
                    (p.id === active || selected.has(p.id) ? "chosen " : "") +
                    (hover === p.id ? "hover" : "")
                  }
                  onMouseEnter={() => highlight(p.id)}
                  onMouseLeave={() => highlight("")}
                >
                  <input
                    type="checkbox"
                    aria-label={"Choose " + nice(p.site.name)}
                    checked={selected.has(p.id)}
                    onChange={() => {
                      const next = new Set(selected);
                      if (!next.delete(p.id)) next.add(p.id);
                      pick(next);
                    }}
                  />
                  <div className="cardtext">
                    <button
                      onClick={() => {
                        focus(p.id);
                        open(p.site);
                      }}
                    >
                      <b>
                        {i + 1}. {nice(p.site.name)}
                      </b>
                      <span>{nice(p.site.address)}</span>
                      <small>{specialties[p.site.specialty]}</small>
                    </button>
                    <ul>
                      {p.reasons.map((r) => (
                        <li key={r.text}>
                          {r.text} <Link source={r.source} />
                        </li>
                      ))}
                    </ul>
                  </div>
                  <strong className="agentScore" title="Agent score out of 100">
                    {p.score}
                  </strong>
                </div>
              </Fragment>
            ))}
            <Others title="Skipped" rows={found.skipped} />
            <Others title="Large groups" rows={found.large}>
              <button
                className="outline"
                disabled={large.isPending || large.isSuccess}
                onClick={() => large.mutate()}
              >
                {large.isSuccess ? <Check /> : <Plus />}
                {large.isSuccess ? "Saved" : "Save as its own list"}
              </button>
            </Others>
            <Others title="Customers" rows={found.customers} />
            <details className="agentOthers">
              <summary>
                Steps
                <span>{run!.used} searches</span>
              </summary>
              <Steps run={run!} />
            </details>
          </>
        )}
      </div>
      {run?.status === "READY" && (
        <form
          className="agentApprove"
          onSubmit={(e) => {
            e.preventDefault();
            approve.mutate(
              String(new FormData(e.currentTarget).get("name")).trim(),
            );
          }}
        >
          <input
            name="name"
            aria-label="List name"
            required
            maxLength={80}
            defaultValue={
              city +
              " visits " +
              new Date().toLocaleDateString("en-US", {
                month: "short",
                day: "numeric",
              })
            }
          />
          <button className="primary" disabled={!chosen || approve.isPending}>
            <Check />
            Approve {chosen}
          </button>
        </form>
      )}
      {run?.status === "APPROVED" && (
        <div className="agentApprove">
          <b>
            <Check />
            Saved
          </b>
          <button className="outline" onClick={() => openList(run.list_id!)}>
            Open list
          </button>
          <button
            className="primary"
            onClick={() =>
              addToDay(
                found!.picks
                  .filter((p) => !selected.size || selected.has(p.id))
                  .map((p) => p.site),
              )
            }
          >
            Add to My Day
          </button>
        </div>
      )}
    </>
  );
}
function Steps({ run }: { run: AgentRun }) {
  const last = run.steps.at(-1)?.seq;
  const working = run.status === "RUNNING";
  return (
    <ol>
      {!run.steps.length && working && (
        <li className="now">
          <LoaderCircle />
          Filtering the territory
        </li>
      )}
      {run.steps.map((s) => (
        <li key={s.seq} className={working && s.seq === last ? "now" : ""}>
          {working && s.seq === last ? <LoaderCircle /> : <Check />}
          {s.text}
        </li>
      ))}
    </ol>
  );
}
