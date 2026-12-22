import { useTavily } from "./Integrations";
import { Candidate, SearchRow, Configure, Sources } from "./Discovery";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink, SearchCheck, RotateCcw } from "lucide-react";
import {
  api,
  Dialog,
  Status,
  nice,
  ErrorLine,
  specialties,
  Page,
  telephone,
  Start,
} from "./core";
type Job = {
  stage: string | null;
  discovery_batch: string | null;
  remaining: string | null;
  searches: number;
  official: number;
  matched: number;
  retrieved: number;
  candidates: number;
  estimated: number;
  reported: number | null;
  id: string;
  site: string;
  address: string;
  specialty: string;
  name: string;
  status: string;
  pending: number;
  proposals: number;
  conflicts: number;
  sources: number;
  done: number;
  total: number;
  finished: string;
  started: string;
  created: string;
  requests: number;
  cost: number;
  error: string;
  options: string;
};
type Fact = {
  id: string;
  field: string;
  value: string;
  excerpt: string;
  method: string;
  conflict: string;
  check_type: string;
  verdict: string;
  status: string;
  signal?: { category: string; hypothesis: string; question: string };
  history: {
    seq: number;
    decision: string;
    notes: string;
    correction: string;
    reviewed: string;
  }[];
};
type Source = {
  id: string;
  url: string;
  category: string;
  priority: number;
  error: string;
  cached: number;
  metadata?: {
    url: string;
    title: string;
    organization: string;
    retrieved: string;
    hash: string;
  };
  match_info?: { score: number; outcome: string; reasons: string[] };
  facts: Fact[];
};
type Data = {
  discovery: Candidate[];
  queries: SearchRow[];
  account: {
    facility_name: string;
    adr_ln_1: string;
    adr_ln_2: string;
    zip_code: string;
    city: string;
    state: string;
    reported_phones: string;
    readiness: string;
    confidence: number;
    coverage: number;
    risks: string;
    next_action: string;
  };
  revision: number;
  sources: Source[];
  existing: {
    observed_value: string;
    source_url: string;
    evidence_type: string;
  }[];
};
type Scores = { confidence: number; readiness: string; coverage: number };
type Impact = { before: Scores; after: Scores; reason: string };
export type ResearchSelection = {
  ids: string[];
  specialty: string;
  list?: string;
};
const running = (j: Job) => ["RUNNING", "QUEUED"].includes(j.status);
function Review({
  job,
  source,
  fact,
  data,
}: {
  job: Job;
  source: Source;
  fact: Fact;
  data: Data;
}) {
  const client = useQueryClient();
  const [action, setAction] = useState("ACCEPT"),
    [notes, setNotes] = useState(""),
    [correction, correct] = useState("");
  const [impact, preview] = useState<Impact | null>(null);
  const save = useMutation({
    mutationFn: (commit: boolean) =>
      api<Impact>(
        "/research/" + job.id + "/review/" + fact.id + "?save=" + commit,
        "POST",
        {
          action,
          notes,
          correction: action === "CORRECT" ? correction : "",
          revision: data.revision,
          version: fact.history[0]?.seq || 0,
        },
      ),
    onSuccess: async (r, commit) => {
      if (commit) {
        preview(null);
        setNotes("");
        await client.invalidateQueries();
      } else preview(r);
    },
  });
  const a = data.account,
    meta = source.metadata,
    m = source.match_info;
  return (
    <div className="comparison">
      <section>
        <div className="eyebrow">CMS · {specialties[job.specialty]}</div>
        <h2>{nice(a.facility_name)}</h2>
        <p>
          {nice(a.adr_ln_1)} {nice(a.adr_ln_2 || "")}
          <br />
          {nice(a.city)}, {a.state} {a.zip_code.slice(0, 5)}
        </p>
        <p>
          {a.reported_phones?.split(" | ").map(telephone).join(" · ") ||
            "No unique telephone"}
        </p>
        <small>{job.site}</small>
        <div className="researchBox">
          <Status value={a.readiness} />
          <p>
            Confidence {a.confidence} · Coverage {a.coverage}%
          </p>
          {a.next_action}
        </div>
        {a.risks && (
          <p>{a.risks.replaceAll("_", " ").replaceAll("|", " · ")}</p>
        )}
        {data.existing.map((x, i) => (
          <p key={i}>
            <a href={x.source_url} target="_blank" rel="noreferrer">
              {x.evidence_type} · {x.observed_value}
              <ExternalLink />
            </a>
          </p>
        ))}
        {m && (
          <>
            <h3>Branch match · {m.score}/100</h3>
            <small>
              {m.outcome === "BRANCH"
                ? "Candidate branch"
                : "Uncertain identity"}{" "}
              · Rule score
            </small>
            <ul>
              {m.reasons.map((v) => (
                <li key={v}>{v}</li>
              ))}
            </ul>
          </>
        )}
      </section>
      <section>
        <div className="eyebrow">
          {fact.status} · {fact.method}
        </div>
        <h2>{nice(fact.field.replaceAll("_", " "))}</h2>
        <strong>{fact.value}</strong>
        <blockquote>{fact.excerpt}</blockquote>
        {meta && (
          <>
            <a href={meta.url} target="_blank" rel="noreferrer">
              {meta.title || meta.url}
              <ExternalLink />
            </a>
            <small>
              {source.category} · Priority {source.priority}/5 ·{" "}
              {meta.organization} · {new Date(meta.retrieved).toLocaleString()}
            </small>
            <details>
              <summary>Source details</summary>
              {meta.url}
              <br />
              SHA-256 {meta.hash}
            </details>
          </>
        )}
        {fact.conflict && <p className="warn">{fact.conflict}</p>}
        {fact.signal && (
          <div className="researchBox">
            <b>{fact.signal.category} · Hypothesis</b>
            <p>{fact.signal.hypothesis}</p>
            {fact.signal.question}
          </div>
        )}
        <p>
          {fact.check_type
            ? "On acceptance · " +
              fact.check_type.replace("_", " ") +
              " / " +
              fact.verdict
            : "Context only. Verify the branch separately before changing readiness."}
        </p>
        {fact.history.map((h) => (
          <div className="researchBox" key={h.seq}>
            <strong>{h.decision}</strong> ·{" "}
            {new Date(h.reviewed).toLocaleString()}
            <p>{h.notes}</p>
            {h.correction}
          </div>
        ))}
        {!["ACCEPT", "REJECT"].includes(fact.status) && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate(!!impact);
            }}
            onChange={() => preview(null)}
          >
            <fieldset disabled={save.isPending}>
              <label>
                Review decision
                <select
                  value={action}
                  onChange={(e) => setAction(e.target.value)}
                >
                  <option value="ACCEPT">Accept evidence</option>
                  <option value="REJECT">Reject evidence</option>
                  <option value="FLAG">Flag for later</option>
                  <option value="CORRECT">Record correction</option>
                </select>
              </label>
              {action === "CORRECT" && (
                <label>
                  Proposed correction · keeps CMS unchanged
                  <input
                    required
                    maxLength={240}
                    value={correction}
                    onChange={(e) => correct(e.target.value)}
                  />
                </label>
              )}
              <label>
                Business notes
                <textarea
                  value={notes}
                  required
                  minLength={4}
                  maxLength={1100}
                  rows={2}
                  placeholder="Evidence and limitations. No patient information."
                  onChange={(e) => setNotes(e.target.value)}
                />
              </label>
              {impact && (
                <div className="researchBox">
                  <h3>Review impact</h3>
                  <Status value={impact.before.readiness} /> →{" "}
                  <Status value={impact.after.readiness} />
                  <p>
                    Confidence {impact.before.confidence} →{" "}
                    {impact.after.confidence} · Coverage{" "}
                    {impact.before.coverage}% → {impact.after.coverage}%
                  </p>
                  {impact.reason}
                </div>
              )}
              <ErrorLine error={save.error} />
              <button className="primary">
                {impact ? "Confirm decision" : "Preview decision"}
              </button>
            </fieldset>
          </form>
        )}
      </section>
    </div>
  );
}

function ResearchFrame({
  inline,
  close,
  children,
}: {
  inline: boolean;
  close: () => void;
  children: React.ReactNode;
}) {
  return inline ? (
    <div className="researchPage scroll perf">
      <div className="perfBody">{children}</div>
    </div>
  ) : (
    <Dialog title="Account research" close={close}>
      {children}
    </Dialog>
  );
}

export function Research({
  inline = false,
  selection,
  close,
}: {
  inline?: boolean;
  selection: ResearchSelection;
  close: () => void;
}) {
  const [start, setStart] = useState(
      !!(selection.ids.length || selection.list),
    ),
    [id, select] = useState(""),
    [pid, pick] = useState(""),
    [choice, choose] = useState(""),
    [retrySelection, restart] = useState<ResearchSelection | null>(null);
  const integration = useTavily();
  const provider = choice || (integration.data?.ready ? "tavily" : "manual");
  const target = retrySelection || selection;
  const client = useQueryClient();
  const index = useQuery({
    queryKey: ["research"],
    queryFn: () =>
      api<{ jobs: Job[]; search: boolean; model: boolean }>("/research"),
    refetchInterval: (q) => (q.state.data?.jobs.some(running) ? 1100 : false),
  });
  const jobs = index.data?.jobs || [],
    job = jobs.find((j) => j.id === id);
  const detail = useQuery({
    queryKey: ["research", id, job?.status, job?.done, job?.stage],
    refetchInterval: job && running(job) ? 1100 : false,
    enabled: !!job,
    queryFn: () => api<Data>("/research/" + id),
  });
  const sources = detail.data?.sources || [],
    pairs = sources.flatMap((source) =>
      source.facts.map((fact) => ({ source, fact })),
    );
  const item = pairs.find((p) => p.fact.id === pid) || pairs[0];
  const waiting = jobs.reduce((sum, j) => sum + j.pending, 0);
  const show = (id: string) => {
    select(id);
    pick("");
    setStart(false);
  };
  const submit = useMutation({
    mutationFn: async (form: FormData) => {
      const ids = target.list
        ? (
            await api<Page>(
              "/accounts?scope=all&specialty=all&limit=5000&list_id=" +
                target.list,
            )
          ).items.map((r) => r.id)
        : target.ids;
      if (!ids.length || ids.length > 150)
        throw Error("Choose between 1 and 150 locations.");
      const urls = String(form.get("urls") || "")
        .split(/\s+/)
        .filter(Boolean);
      return api<string[]>("/research", "POST", {
        ids,
        specialty: target.specialty,
        category: form.get("category"),
        urls,
        provider,
        model: form.has("model"),
        limit: Number(form.get("limit")),
        usd: Number(form.get("usd")),
        permitted: form.has("permitted"),
      });
    },
    onSuccess: async (ids) => {
      await index.refetch();
      show(ids.length === 1 ? ids[0] : "");
    },
  });
  const update = useMutation({
    mutationFn: (path: string) =>
      api<{ id?: string }>("/research/" + path, "POST"),
    onSuccess: async (r) => {
      await client.invalidateQueries({ queryKey: ["research"] });
      if (r.id) show(r.id);
    },
  });
  return (
    <ResearchFrame inline={inline} close={close}>
      <div className="research">
        <ErrorLine error={index.error || detail.error || update.error} />
        {start ? (
          <form
            className="dialogbody"
            onSubmit={(e) => {
              e.preventDefault();
              if (provider === "tavily") return;
              submit.mutate(new FormData(e.currentTarget));
            }}
          >
            <div className="rowline">
              <h2>
                {target.list
                  ? "Research saved list"
                  : target.ids.length +
                    " selected location" +
                    (target.ids.length === 1 ? "" : "s")}
              </h2>
              <button type="button" onClick={() => show("")}>
                View jobs
              </button>
            </div>
            <p>
              Results wait for review. Use only permitted public business pages.
              No portals or patient information.
            </p>
            <label>
              Discovery
              <select value={provider} onChange={(e) => choose(e.target.value)}>
                <option value="tavily">Tavily · automatic discovery</option>
                <option value="manual">Manual URLs</option>
                <option value="brave" disabled={!index.data?.search}>
                  Brave Search{index.data?.search ? "" : " · unconfigured"}
                </option>
              </select>
            </label>
            {provider === "tavily" ? (
              integration.data && (
                <Configure
                  selection={target}
                  info={integration.data}
                  done={async (ids) => {
                    await index.refetch();
                    show(ids.length === 1 ? ids[0] : "");
                  }}
                />
              )
            ) : (
              <>
                <label>
                  Public URLs · up to five, applied to every selected location
                  <textarea
                    name="urls"
                    rows={3}
                    required={provider === "manual"}
                    placeholder="One https:// address per line"
                  />
                </label>
                <label>
                  Source category
                  <select name="category" defaultValue="Location">
                    {[
                      "Practice",
                      "Location",
                      "Health system",
                      "Government",
                      "Directory",
                    ].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
                <div className="two">
                  <label>
                    Request limit per location
                    <input
                      type="number"
                      name="limit"
                      min={1}
                      max={20}
                      defaultValue={8}
                      required
                    />
                  </label>
                  <label>
                    USD per location · $5 total max
                    <input
                      type="number"
                      name="usd"
                      min={0}
                      max={5}
                      step="0.001"
                      defaultValue={0}
                      required
                    />
                  </label>
                </div>
                {index.data?.model && (
                  <label className="check">
                    <input type="checkbox" name="model" />
                    Use configured model on business excerpts
                  </label>
                )}
                <label className="check">
                  <input type="checkbox" name="permitted" required />I checked
                  source terms and have permission for this use.
                </label>
                <ErrorLine error={submit.error} />
                <button className="primary" disabled={submit.isPending}>
                  Queue research
                </button>
              </>
            )}
            {jobs
              .filter((j) => target.ids.includes(j.site))
              .slice(0, 3)
              .map((j) => (
                <button key={j.id} type="button" onClick={() => show(j.id)}>
                  Review {nice(j.name)} · {j.status} · {j.pending} pending
                </button>
              ))}
          </form>
        ) : job ? (
          <>
            <div className="jobtitle">
              <button onClick={() => show("")}>
                <ArrowLeft />
                Jobs
              </button>
              <strong>{nice(job.name)}</strong>
              <span>
                {job.stage ? nice(job.stage.replaceAll("_", " ")) : job.status}{" "}
                · {job.done}/{job.total} sources · {job.requests} page requests
              </span>
              <button
                className="outline"
                disabled={update.isPending}
                onClick={() => {
                  if (job.discovery_batch && !running(job)) {
                    restart({ ids: [job.site], specialty: job.specialty });
                    choose("tavily");
                    setStart(true);
                  } else
                    update.mutate(id + (running(job) ? "/cancel" : "/retry"));
                }}
              >
                <RotateCcw />
                {running(job)
                  ? "Cancel"
                  : job.discovery_batch
                    ? "New search"
                    : "Retry"}
              </button>
            </div>
            {job.discovery_batch && (
              <div className="discoveryProgress">
                <Progress
                  jobs={jobs.filter(
                    (j) => j.discovery_batch === job.discovery_batch,
                  )}
                />
                {job.remaining && JSON.parse(job.remaining).length > 0 && (
                  <p>
                    Remaining objectives ·{" "}
                    {JSON.parse(job.remaining).join(", ")}
                  </p>
                )}
                {detail.data && (
                  <Sources
                    queries={detail.data.queries}
                    rows={detail.data.discovery}
                    select={(source) => {
                      const f = sources.find((s) => s.id === source)?.facts[0];
                      if (f) {
                        pick(f.id);
                        document
                          .querySelector(".researchBody")
                          ?.scrollIntoView();
                      }
                    }}
                  />
                )}
              </div>
            )}
            {job.error && <p className="warn">{job.error}</p>}
            {sources
              .filter((s) => s.error)
              .map((s) => (
                <p className="warn" key={s.id}>
                  {s.url} · {s.error}
                </p>
              ))}
            <div className="researchBody">
              <div className="factList">
                <h3>{pairs.length} proposals</h3>
                {pairs.map(({ fact }) => (
                  <button
                    key={fact.id}
                    className={item?.fact.id === fact.id ? "selected" : ""}
                    onClick={() => pick(fact.id)}
                  >
                    <b>{nice(fact.field.replaceAll("_", " "))}</b>
                    <span>{fact.value}</span>
                    <small>
                      {fact.status}
                      {fact.conflict ? " · Check conflict" : ""}
                    </small>
                  </button>
                ))}
              </div>
              {item && detail.data ? (
                <Review
                  key={
                    item.fact.id +
                    "-" +
                    detail.data.revision +
                    "-" +
                    item.fact.status
                  }
                  {...item}
                  job={job}
                  data={detail.data}
                />
              ) : (
                <p className="empty">
                  {running(job)
                    ? "Checking public sources…"
                    : "No evidence available."}
                </p>
              )}
            </div>
          </>
        ) : (
          <>
            <div className="jobtitle">
              {inline ? (
                <h1>
                  {!index.data
                    ? "Research"
                    : waiting
                      ? waiting +
                        (waiting === 1 ? " finding" : " findings") +
                        " to review"
                      : jobs.length
                        ? "Every finding is reviewed"
                        : "No research yet"}
                </h1>
              ) : (
                <>
                  <h2>Research jobs</h2>
                  <span>{waiting} awaiting review</span>
                </>
              )}
            </div>
            {jobs.some((j) => j.discovery_batch) && (
              <div className="discoveryProgress">
                <b>Latest discovery batch</b>
                <Progress
                  jobs={jobs.filter(
                    (j) =>
                      j.discovery_batch ===
                      jobs.find((r) => r.discovery_batch)?.discovery_batch,
                  )}
                />
              </div>
            )}
            {index.data && !jobs.length && (
              <Start icon={<SearchCheck />} title="Start from an account">
                Open a location, select several, or pick a saved list. Findings
                wait here for your review.
              </Start>
            )}
            {jobs.map((j) => (
              <button className="jobRow" key={j.id} onClick={() => show(j.id)}>
                <SearchCheck />
                <span>
                  <strong>{nice(j.name)}</strong>
                  <small>
                    {nice(j.address)} · {specialties[j.specialty]}
                  </small>
                </span>
                <span>
                  {inline
                    ? nice((j.stage || j.status).replaceAll("_", " "))
                    : j.stage || j.status}{" "}
                  · {j.done}/{j.total} sources
                  <small>
                    {j.error
                      ? inline
                        ? j.error.replaceAll("_", " ").replaceAll(", ", " · ")
                        : j.error
                      : new Date(
                          j.finished || j.started || j.created,
                        ).toLocaleString()}
                  </small>
                </span>
                <span>
                  {j.pending} pending
                  <small>
                    {j.proposals} extracted · {j.conflicts} flags
                  </small>
                </span>
              </button>
            ))}
          </>
        )}
      </div>
    </ResearchFrame>
  );
}

function Progress({ jobs }: { jobs: Job[] }) {
  const total = (
    k:
      | "searches"
      | "candidates"
      | "matched"
      | "official"
      | "retrieved"
      | "proposals"
      | "conflicts"
      | "estimated"
      | "reported",
  ) => jobs.reduce((sum, j) => sum + (j[k] || 0), 0);
  const active = jobs.filter(running).length;
  const number = (n: number, noun: string, plural = noun + "s") =>
    n + " " + (n === 1 ? noun : plural);
  return (
    <div className="progressSummary">
      <progress max={jobs.length} value={jobs.length - active} />
      <p>
        {jobs.length - active} processed · {active} remaining ·{" "}
        {number(total("searches"), "search request")} ·{" "}
        {number(total("candidates"), "result")} ·{" "}
        {number(total("official"), "official domain candidate")} ·{" "}
        {number(total("matched"), "branch match", "branch matches")} ·{" "}
        {number(total("retrieved"), "page")}
      </p>
      <small>
        {total("proposals")} proposals · {total("conflicts")} flags ·{" "}
        {total("estimated")} estimated credits ·{" "}
        {jobs.some((r) => r.reported !== null) ? total("reported") : "Unknown"}{" "}
        reported · {number(jobs.filter((j) => j.error).length, "error")}
      </small>
    </div>
  );
}
