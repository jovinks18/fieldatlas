import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { api, nice, ErrorLine, Page } from "./core";
import { Integration, Mode, modes } from "./Integrations";
import type { ResearchSelection } from "./Research";
type Preview = {
  count: number;
  organizations: number;
  coverage: number;
  credits: number;
  available: number;
  pages: number;
  usd: number;
  reason: string;
};
const options = {
  website: "Official website",
  address: "Branch address",
  telephone: "Business telephone",
  appointments: "Appointment channels",
  referrals: "Referral workflows",
  insurance: "Insurance workflows",
};
export function Configure({
  selection,
  info,
  done,
}: {
  selection: ResearchSelection;
  info: Integration;
  done: (ids: string[]) => void;
}) {
  const cfg = info.config;
  const [mode, depth] = useState<Mode>(cfg.default),
    [objectives, change] = useState(Object.keys(options)),
    [refresh, force] = useState(false),
    [cap, limit] = useState(cfg.limits[mode][0]),
    [consent, allow] = useState(false);
  const [token] = useState(() => crypto.randomUUID());
  const list = useQuery({
    queryKey: ["discoveryMembers", selection.list],
    enabled: !!selection.list,
    queryFn: () =>
      api<Page>(
        "/accounts?scope=all&specialty=all&limit=5000&list_id=" +
          selection.list,
      ),
  });
  const ids = selection.list
    ? list.data?.items.map((a) => a.id) || []
    : selection.ids;
  const plan = {
    ids,
    mode,
    objectives,
    refresh,
    credits: cap,
    specialty: selection.specialty === "all" ? null : selection.specialty,
    token,
  };
  const preview = useQuery({
    queryKey: ["estimate", plan],
    enabled: !!ids.length && !!objectives.length && cap > 0,
    queryFn: () => api<Preview>("/discovery/preview", "POST", plan),
    retry: false,
  });
  const submit = useMutation({
    mutationFn: () =>
      api<string[]>("/discovery", "POST", { ...plan, permitted: consent }),
    onSuccess: done,
  });
  const p = preview.data;
  return (
    <div className="autoResearch">
      <div className="two">
        <label>
          Research depth
          <select
            value={mode}
            onChange={(e) => {
              const m = e.target.value as Mode;
              depth(m);
              limit(cfg.limits[m][0]);
            }}
          >
            {modes.map((m) => (
              <option value={m} key={m}>
                {nice(m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Credits per location
          <input
            type="number"
            min={1}
            max={cfg.limits[mode][0]}
            value={cap}
            onChange={(e) => limit(Number(e.target.value))}
          />
        </label>
      </div>
      <b>Research objectives</b>
      <div className="goals">
        {Object.entries(options).map(([k, v]) => (
          <label key={k} className="check">
            <input
              type="checkbox"
              checked={objectives.includes(k)}
              onChange={(e) =>
                change(
                  e.target.checked
                    ? [...objectives, k]
                    : objectives.filter((i) => i !== k),
                )
              }
            />
            {v}
          </label>
        ))}
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={refresh}
          onChange={(e) => force(e.target.checked)}
        />
        Refresh sources and bypass cached results
      </label>
      {p && (
        <div className="estimate">
          <strong>
            {p.count} location{p.count === 1 ? "" : "s"} · {p.organizations}{" "}
            organization{p.organizations === 1 ? "" : "s"}
          </strong>
          <p>{p.coverage}% average evidence coverage</p>
          <div>
            <b>
              Up to {p.credits} basic searches · {p.pages} pages
            </b>
            <br />
            Maximum {p.credits} credits · ${p.usd.toFixed(3)} estimated
          </div>
          <small>
            {p.available} credits available under local and plan limits. Stops
            early when objectives are met.
          </small>
        </div>
      )}
      {!info.ready && (
        <p className="warn">
          Connect Tavily and test the connection in{" "}
          <a href="/?page=settings">Settings → Integrations</a>.
        </p>
      )}
      {info.ready && p?.reason && <p className="warn">{p.reason}</p>}
      <label className="check">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => allow(e.target.checked)}
        />
        I authorize public business research within these limits.
      </label>
      <ErrorLine error={submit.error || preview.error || list.error} />
      <button
        type="button"
        className="primary"
        disabled={
          !consent ||
          !p ||
          !!p.reason ||
          !objectives.length ||
          !Number.isInteger(cap) ||
          cap < 1 ||
          cap > cfg.limits[mode][0] ||
          submit.isPending
        }
        onClick={() => submit.mutate()}
      >
        Start research
      </button>
    </div>
  );
}

export type Candidate = {
  id: string;
  excerpts: {
    id: string;
    field: string;
    excerpt: string;
    conflict: string | null;
    decision: string;
  }[];
  destination: string | null;
  retrieved: string | null;
  error: string | null;
  source: string | null;
  review: string | null;
  url: string;
  title: string;
  domain: string;
  query: string;
  created: string;
  provider_rank: number;
  provider_score: number | null;
  classification: string;
  disposition: string;
  assessment: {
    outcome: string;
    reasons: string[];
    organization: number;
    branch: number;
    authority: number;
    relevance: number;
    score: number;
  };
};
export type SearchRow = {
  id: string;
  query: string;
  status: string;
  attempts: number;
  estimate: number;
  reported: number | null;
};
export function Sources({
  rows,
  queries = [],
  select,
}: {
  rows: Candidate[];
  queries?: SearchRow[];
  select?: (source: string) => void;
}) {
  const client = useQueryClient();
  const mark = useMutation({
    mutationFn: (path: string) => api("/discovery/results/" + path, "POST"),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["research"] });
      await client.invalidateQueries({ queryKey: ["sourceHistory"] });
    },
  });
  return (
    <div className="sourceReview">
      {queries.length > 0 && (
        <details>
          <summary>
            {queries.length} discovery{" "}
            {queries.length === 1 ? "query" : "queries"} · Tavily
          </summary>
          {queries.map((q) => (
            <div key={q.id}>
              <p>{q.query}</p>
              <small>
                {q.status} · {q.attempts} requests · {q.estimate} estimated
                credits · {q.reported ?? "Unknown"} reported
              </small>
            </div>
          ))}
        </details>
      )}
      {rows.map((r) => (
        <details className="candidate" key={r.id}>
          <summary>
            {r.domain} · {nice(r.assessment.outcome.replaceAll("_", " "))} ·{" "}
            {r.disposition}
            {r.review && " · " + r.review}
          </summary>
          <a href={r.url} target="_blank" rel="noreferrer">
            {r.title || r.url}
            <ExternalLink />
          </a>
          <small>{r.url}</small>
          {r.destination && r.destination !== r.url && (
            <p>
              Final URL ·{" "}
              <a href={r.destination} target="_blank" rel="noreferrer">
                {r.destination}
              </a>
            </p>
          )}
          {r.error && <p className="warn">{r.error}</p>}
          <p>
            {nice(r.classification.replaceAll("_", " "))} candidate ·{" "}
            {new Date(r.created).toLocaleString()}
          </p>
          <small>
            Tavily rank {r.provider_rank} · Relevance{" "}
            {r.provider_score ?? "Unknown"} · {r.query}
          </small>
          <div className="rating">
            <span>
              Organization <b>{r.assessment.organization}</b>
            </span>
            <span>
              Authority <b>{r.assessment.authority}</b>
            </span>
            <span>
              Branch <b>{r.assessment.branch}</b>
            </span>
            <span>
              Relevance <b>{r.assessment.relevance}</b>
            </span>
          </div>
          <p>
            Fieldatlas score {r.assessment.score} ·{" "}
            {r.assessment.reasons.join(" · ")}
          </p>
          {r.retrieved && (
            <small>
              Retrieved {new Date(r.retrieved).toLocaleString()} ·{" "}
              {r.excerpts.length} proposals
            </small>
          )}
          {!select &&
            r.excerpts.map((f) => (
              <div key={f.id} className="setupNote">
                <b>
                  {nice(f.field.replaceAll("_", " "))} ·{" "}
                  {f.decision === "ACCEPT" ? "Human-approved" : f.decision}
                </b>
                <p>{f.excerpt}</p>
                {f.conflict && <small className="warn">{f.conflict}</small>}
              </div>
            ))}
          <div className="rowline flex-wrap">
            {r.excerpts.length > 0 && select && (
              <button
                type="button"
                className="outline"
                onClick={() => select(r.source!)}
              >
                Review excerpts
              </button>
            )}
            {r.review !== "REJECT" && (
              <>
                <button
                  type="button"
                  disabled={mark.isPending || r.review === "FLAG"}
                  onClick={() => mark.mutate(r.id + "/FLAG")}
                >
                  Flag source
                </button>
                <button
                  type="button"
                  disabled={mark.isPending}
                  onClick={() => {
                    if (
                      confirm(
                        "Reject this source? Existing observations remain in history.",
                      )
                    )
                      mark.mutate(r.id + "/REJECT");
                  }}
                >
                  Reject source
                </button>
              </>
            )}
          </div>
        </details>
      ))}
      <ErrorLine error={mark.error} />
    </div>
  );
}
export function History({
  site,
  research,
}: {
  site: string;
  research: () => void;
}) {
  const q = useQuery({
    queryKey: ["sourceHistory", site],
    queryFn: () =>
      api<{ job: string; stage: string; date: string; results: Candidate[] }[]>(
        "/accounts/" + site + "/discovery",
      ),
  });
  if (!q.data?.length) return <ErrorLine error={q.error} />;
  return (
    <section>
      <h3>Discovery sources</h3>
      <p>
        Search classifications are candidates. Inspect retrieved excerpts and
        approval history in Research.
      </p>
      {q.data.map((j) => (
        <details key={j.job}>
          <summary>
            {new Date(j.date).toLocaleDateString()} ·{" "}
            {nice(j.stage.replaceAll("_", " "))} · {j.results.length} result
            {j.results.length === 1 ? "" : "s"}
          </summary>
          <Sources rows={j.results} />
        </details>
      ))}
      <button className="outline" onClick={research}>
        Review findings or search again
      </button>
    </section>
  );
}
