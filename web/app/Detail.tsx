import { History } from "./Discovery";
import { useState, FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  ClipboardCheck,
  ExternalLink,
  ChevronRight,
  ArrowLeft,
} from "lucide-react";
import {
  api,
  Site,
  checks,
  Query,
  Dialog,
  ErrorLine,
  Status,
  nice,
  telephone,
  labels,
  number,
} from "./core";

type Evidence = {
  evidence_id: string;
  evidence_type: string;
  verification_status: string;
  source_url: string;
  source_name: string;
  checked_at: string;
  notes: string;
  observed_value: string;
};
type State = {
  confidence: number;
  coverage: number;
  readiness: string;
  next_action: string;
};
type Detail = {
  id: string;
  account: {
    specialty_mix: string;
    risks: string;
    reported_phones: string;
    review_guidance: string[];
    zip_code: string;
    num_org_mem: string;
    adrs_id: string;
    observed_quality: number;
    exclusions: string;
  };
  components: Record<
    string,
    Record<
      string,
      { explanation: string; weight: number; points: number; status: string }
    >
  >;
  geo: {
    matched?: string;
    match_type?: string;
    provider?: string;
    retrieved?: string;
  };
  evidence: Evidence[];
  branches: Site[];
  source: { origin: string; release: string };
  brief: {
    commercial_hypotheses: {
      suggested_buyer_persona: string;
      workflows_to_explore: Query;
      discovery_questions: string[];
    };
  } | null;
  history: {
    seq: number;
    created_at: string;
    payload: string;
    previous_scores: string;
    new_scores: string;
  }[];
};

function Verification({
  r,
  d,
  done,
}: {
  r: Site;
  d: Detail;
  done: () => void;
}) {
  const client = useQueryClient();
  const [draft, setDraft] = useState<Query>({}),
    [replace, setReplace] = useState<string[]>([]);
  const [preview, show] = useState<{ before: State; after: State } | null>(
    null,
  );
  const [body, setBody] = useState<object>({});
  const send = useMutation({
    mutationFn: ({ save, payload }: { save: boolean; payload: object }) =>
      api<{ before: State; after: State }>(
        "/accounts/" +
          r.id +
          "/evidence" +
          (save ? "" : "/preview") +
          "?specialty=" +
          r.specialty,
        "POST",
        payload,
      ),
    onSuccess: async (result, args) => {
      if (args.save) {
        await client.invalidateQueries();
        done();
      } else show(result);
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const payload = {
      ...Object.fromEntries(new FormData(e.currentTarget)),
      checks: Object.fromEntries(Object.entries(draft).filter(([, v]) => v)),
      revision: d.history[0]?.seq || 0,
      replace,
    };
    setBody(payload);
    send.mutate({ save: false, payload });
  }
  return (
    <form onSubmit={submit} className="reviewform" onChange={() => show(null)}>
      <button type="button" onClick={done}>
        <ArrowLeft />
        Back to account
      </button>
      <h3>Record verification</h3>
      <p>
        {nice(r.name)} · {nice(r.address)} · {telephone(r.phone)}
      </p>
      <label>
        Source URL
        <input type="url" name="source_url" placeholder="https://" required />
      </label>
      <div className="two">
        <label>
          Source type
          <select name="source_type">
            {[
              "Practice website",
              "Health system",
              "Public directory",
              "Vendor policy",
              "Other public source",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Date checked
          <input
            type="date"
            required
            name="checked_at"
            defaultValue={new Date().toLocaleDateString("sv-SE")}
          />
        </label>
      </div>
      <p>
        Record only what the source establishes. A published address alone does
        not confirm vendor access.
      </p>
      {Object.entries(checks).map(([k, v]) => (
        <div key={k}>
          <label className="reviewcheck">
            {v}
            <select
              value={draft[k] || ""}
              onChange={(e) => {
                setDraft({ ...draft, [k]: e.target.value });
                setReplace(
                  replace.filter(
                    (id) =>
                      !d.evidence.some(
                        (x) => x.evidence_type === k && x.evidence_id === id,
                      ),
                  ),
                );
              }}
            >
              <option value="">No change</option>
              <option value="verified">Confirmed</option>
              <option value="negative">Denied</option>
              <option value="conflicting">Conflicting</option>
              <option value="unverified">Unverified</option>
              <option value="missing">Missing</option>
            </select>
          </label>
          {draft[k] &&
            d.evidence
              .filter((x) => x.evidence_type === k)
              .map((x) => (
                <label className="check" key={x.evidence_id}>
                  <input
                    type="checkbox"
                    checked={replace.includes(x.evidence_id)}
                    onChange={(e) =>
                      setReplace(
                        e.target.checked
                          ? [...replace, x.evidence_id]
                          : replace.filter((id) => id !== x.evidence_id),
                      )
                    }
                  />
                  Supersede {x.source_name} · {x.observed_value}
                </label>
              ))}
        </div>
      ))}
      {draft.telephone && (
        <label>
          Observed business number
          <input type="tel" name="phone" required />
        </label>
      )}
      <label>
        Business notes
        <textarea
          name="notes"
          required
          minLength={4}
          maxLength={1600}
          placeholder="Evidence and any restrictions. No patient information."
        />
      </label>
      <ErrorLine error={send.error} />
      {preview ? (
        <div className="preview">
          <h3>Review impact</h3>
          <div className="rowline">
            <Status value={preview.before.readiness} /> →{" "}
            <Status value={preview.after.readiness} />
          </div>
          <p>
            Confidence {preview.before.confidence} → {preview.after.confidence}{" "}
            · Coverage {preview.before.coverage}% → {preview.after.coverage}%
          </p>
          <p>{preview.after.next_action}</p>
          <button
            type="button"
            disabled={send.isPending}
            className="primary"
            onClick={() => send.mutate({ save: true, payload: body })}
          >
            Save evidence
          </button>
        </div>
      ) : (
        <button
          type="submit"
          className="primary"
          disabled={send.isPending || !Object.values(draft).some(Boolean)}
        >
          Preview changes
        </button>
      )}
    </form>
  );
}

export function AccountDetail({
  research,
  site,
  open,
  close,
  save,
}: {
  site: Site;
  open: (s: Site) => void;
  close: () => void;
  save: () => void;
  research: () => void;
}) {
  const [editing, edit] = useState(false);
  const info = useQuery({
    queryKey: ["detail", site.id, site.specialty],
    queryFn: () =>
      api<Detail>("/accounts/" + site.id + "?specialty=" + site.specialty),
  });
  const d = info.data,
    r = d?.branches.find((b) => b.id === site.id) || site,
    h = d?.brief?.commercial_hypotheses;
  return (
    <Dialog title="Location details" close={close} drawer>
      {d ? (
        editing ? (
          <Verification r={r} d={d} done={() => edit(false)} />
        ) : (
          <div className="detail">
            <div className="minor">{labels[r.specialty]} · Houston, TX</div>
            <h1>{nice(r.name)}</h1>
            <p>
              {nice(r.address)} · {d.account.zip_code?.slice(0, 5)}
              <br />
              {telephone(r.phone)}
            </p>
            <div className="rowline flex-wrap">
              <button className="primary" onClick={() => edit(true)}>
                <ClipboardCheck />
                Record verification
              </button>
              <button className="outline" onClick={save}>
                <Bookmark />
                Save to list
              </button>
              <button className="outline" onClick={research}>
                Research account
              </button>
            </div>
            <div className="next">
              <Status value={r.readiness} />
              <p>{r.action}</p>
              {d.account.risks && (
                <small>
                  {d.account.risks.replaceAll("_", " ").replaceAll("|", " · ")}
                </small>
              )}
            </div>
            <History site={r.id} research={research} />
            <h3>Observed facts</h3>
            {d.account.review_guidance.length > 0 && (
              <section className="researchBox">
                <b>Branch checks</b>
                {d.account.reported_phones && (
                  <p>
                    CMS ·{" "}
                    {d.account.reported_phones
                      .split(" | ")
                      .map(telephone)
                      .join(" · ")}
                  </p>
                )}
                {d.account.review_guidance.map((v) => (
                  <p key={v}>{v}</p>
                ))}
              </section>
            )}
            <p>
              {r.target_count} of {r.observed} clinicians · {r.branches} Houston
              sites · {d.account.num_org_mem || "Unknown"} group members
            </p>
            <p>{d.account.specialty_mix}</p>
            <small>
              CMS group {r.org} · {d.account.adrs_id}
            </small>
            <p>
              {r.status === "MATCHED" ? (
                <>
                  Census street match · {d.geo.match_type}
                  <br />
                  {d.geo.matched}
                </>
              ) : (
                "Unmapped · " + r.status.toLowerCase()
              )}
            </p>
            {["balanced", "confidence"].map((k) => (
              <section key={k}>
                <h3>
                  {k === "balanced" ? "Commercial fit" : "Data confidence"}{" "}
                  <strong>
                    {number(k === "balanced" ? r.fit : r.confidence)} / 100
                  </strong>
                </h3>
                {Object.entries(d.components[k]).map(([key, x]) => (
                  <div className="component" key={key}>
                    <div>
                      <b>{nice(key.replace("_", " "))}</b>
                      <small>
                        {x.explanation} · {x.status}
                      </small>
                    </div>
                    <span>
                      {number(x.points)} / {x.weight}
                    </span>
                  </div>
                ))}
                <small>
                  {k === "balanced"
                    ? "Prioritization heuristic. No conversion estimate."
                    : "Evidence coverage " +
                      r.coverage +
                      "% · Observed quality " +
                      d.account.observed_quality +
                      "%"}
                </small>
              </section>
            ))}
            <section>
              <h3>Evidence and sources</h3>
              <a
                href="https://data.cms.gov/provider-data/dataset/mj5m-pzi6"
                target="_blank"
                rel="noreferrer"
              >
                CMS · {d.source.release}
                <ExternalLink />
              </a>
              {!d.evidence.length && <p>No external evidence recorded.</p>}
              {d.evidence.map((x) => (
                <div className="evidence" key={x.evidence_id}>
                  <b>
                    {checks[x.evidence_type]} · {x.verification_status}
                  </b>
                  <p>
                    {x.observed_value} · {x.notes}
                  </p>
                  <a href={x.source_url} target="_blank" rel="noreferrer">
                    {x.source_name} · {x.checked_at}
                    <ExternalLink />
                  </a>
                </div>
              ))}
            </section>
            {h && (
              <section className="hypotheses">
                <h3>Workflow hypotheses</h3>
                <p>Suggested role · {h.suggested_buyer_persona}</p>
                {Object.entries(h.workflows_to_explore).map(([k, v]) => (
                  <p key={k}>
                    <b>{k}</b> — {v}
                  </p>
                ))}
                <h3>Discovery questions</h3>
                <ol>
                  {h.discovery_questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ol>
              </section>
            )}
            <section>
              <h3>Associated locations · {d.branches.length - 1}</h3>
              {d.branches
                .filter((x) => x.id !== r.id)
                .map((x) => (
                  <button className="branch" key={x.id} onClick={() => open(x)}>
                    {nice(x.address)}
                    <ChevronRight />
                  </button>
                ))}
            </section>
            <section>
              <h3>Verification history</h3>
              {!d.history.length && <p>No local reviews yet.</p>}
              {d.history.map((x) => (
                <div className="evidence" key={x.seq}>
                  <b>{new Date(x.created_at).toLocaleString()}</b>
                  <p>
                    {JSON.parse(x.previous_scores)[r.specialty].readiness} →{" "}
                    {JSON.parse(x.new_scores)[r.specialty].readiness}
                  </p>
                  {(JSON.parse(x.payload) as Evidence[]).map((e) => (
                    <p key={e.evidence_id}>
                      {checks[e.evidence_type]} · {e.verification_status} ·{" "}
                      {e.notes}
                    </p>
                  ))}
                </div>
              ))}
            </section>
          </div>
        )
      ) : (
        <div className="dialogbody">
          {info.error ? <ErrorLine error={info.error} /> : "Loading…"}
        </div>
      )}
    </Dialog>
  );
}
