import { useRef } from "react";
import { Playbook, blocked, topicFor } from "./Sales";
import { Intelligence, useBrief, Brief } from "./Intelligence";
import { History } from "./Discovery";
import { useState, FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  Phone,
  MapPin,
  TriangleAlert,
  CalendarDays,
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
  specialties,
  number,
  Info,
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
    readiness: string;
    telephone_status: string;
    outpatient_status: string;
    vendor_access_status: string;
    group_count: number;
    reported_phones: string;
    review_guidance: string[];
    zip_code: string;
    num_org_mem: string;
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
        Record only what the source shows. A published address does not confirm
        vendor access.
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

function warning(r: Site, d: Detail, brief?: Brief) {
  const a = d.account;
  const notes: string[] = [];
  const has = (key: string) => a.risks.split("|").includes(key);
  if (r.readiness === "EXCLUDED")
    notes.push("Outside the eligible segment. Do not contact or visit.");
  if (r.readiness === "HOLD") notes.push("Do not call or visit.");
  if (r.readiness === "RESEARCH_REQUIRED")
    notes.push(
      "Verify the branch and business line before calling. No visit yet.",
    );
  if (r.readiness === "CALL_FIRST")
    notes.push(
      "Call only. Confirm outpatient status and vendor access before a visit.",
    );
  if (r.readiness === "VISIT_READY")
    notes.push("Follow the documented vendor access policy.");
  const conflict = d.evidence.find(
    (e) =>
      e.evidence_type === "telephone" &&
      e.verification_status === "conflicting",
  );
  if (has("multiple_phones"))
    notes.push("Multiple numbers are listed. Confirm the line for this suite.");
  else if (conflict || a.telephone_status === "conflicting")
    notes.push(
      (conflict?.source_name || "Public records") +
        " and CMS disagree on the phone number.",
    );
  if (has("roster_collision"))
    notes.push(
      "Another street number lists the same clinicians. Confirm the correct address.",
    );
  else if (a.group_count > 1 || has("suite_suppressed"))
    notes.push("Confirm the suite and entrance.");
  if (has("ambiguous_location")) notes.push("The address is ambiguous.");
  if (has("inconsistent_name")) notes.push("The practice name is disputed.");
  if (r.readiness === "HOLD" && a.outpatient_status === "unverified")
    notes.push("Outpatient office unconfirmed.");
  if (a.vendor_access_status === "negative")
    notes.push("Vendor access was denied.");
  if (a.vendor_access_status === "conflicting")
    notes.push("Vendor access is disputed.");
  if (a.telephone_status === "negative")
    notes.push("Do not use the listed phone number.");
  const issues = d.evidence
    .filter(
      (e) =>
        ["negative", "conflicting"].includes(e.verification_status) &&
        !["telephone", "vendor_access"].includes(e.evidence_type),
    )
    .map((e) => checks[e.evidence_type])
    .filter(Boolean);
  if (issues.length)
    notes.push(
      "Resolve disputed checks for " +
        [...new Set(issues)].join(", ").toLowerCase() +
        ".",
    );
  if (r.readiness === "HOLD" && notes.length === 1)
    notes.push("Resolve the disputed office details before outreach.");
  const disputed = new Set(
    brief?.items.filter((i) => i.conflicts.length).map((i) => i.field),
  );
  if (!blocked(r) && disputed.size) {
    const fields = [...disputed].map((k) =>
      k === "telephone" ? "phone" : k.replaceAll("_", " "),
    );
    notes.push(
      "Research differs on " +
        fields.slice(0, 2).join(" and ") +
        ". Check the branch.",
    );
  }
  return notes.join(" ");
}

function SalesBrief({
  r,
  d,
  brief,
  plan,
  save,
  review,
}: {
  r: Site;
  d: Detail;
  brief: ReturnType<typeof useBrief>;
  plan: (r: Site) => void;
  save: () => void;
  review: () => void;
}) {
  const b = brief.query.data;
  const hold = blocked(r);
  const allowed = r.readiness === "CALL_FIRST" || r.readiness === "VISIT_READY";
  const callable =
    r.readiness === "CALL_FIRST" &&
    d.account.telephone_status === "verified" &&
    r.phone &&
    /^\d{10}$/.test(r.phone);
  const hint = hold ? null : b?.sales_angle;
  const topic = topicFor(hint?.field);
  const angle =
    !hint && r.branches > 1
      ? "Ask whether patient requests go to this office or a central team."
      : topic.angle;
  const why =
    "CMS lists " +
    r.target_count +
    " of " +
    r.observed +
    " clinicians here in " +
    specialties[r.specialty].toLowerCase() +
    ".";
  const context = hint
    ? (hint.scope === "Branch" ? "Branch" : "Organization") +
      " research mentions " +
      topic.topic +
      "."
    : r.branches > 1
      ? "CMS lists " + r.branches + " group locations in " + nice(r.city) + "."
      : "";
  const action =
    r.readiness === "HOLD"
      ? "Review conflict"
      : r.readiness === "EXCLUDED"
        ? "Review eligibility"
        : "Review evidence";
  const phoneLabel =
    d.account.telephone_status === "verified"
      ? "Verified business line"
      : d.account.telephone_status === "conflicting"
        ? "Disputed listing"
        : "Unverified listing";
  const play = <Playbook topic={topic} />;
  return (
    <div className="salesBrief">
      <div className="briefTop">
        <div>
          <div className="briefMeta">
            <Status value={r.readiness} />
            <span>{specialties[r.specialty]}</span>
            <span>
              {r.observed} observed{" "}
              {r.observed === 1 ? "clinician" : "clinicians"}
            </span>
          </div>
          <h1>{nice(r.name)}</h1>
        </div>
        <div className="briefActions">
          {callable ? (
            <a className="primary" href={"tel:+1" + r.phone}>
              <Phone />
              Call practice
            </a>
          ) : r.readiness === "VISIT_READY" ? (
            <button className="primary" onClick={() => plan(r)}>
              <CalendarDays />
              Add to My Day
            </button>
          ) : (
            <button className="primary" onClick={review}>
              <ClipboardCheck />
              {action}
            </button>
          )}
          <button
            className="outline"
            title="Save to list"
            aria-label="Save to list"
            onClick={save}
          >
            <Bookmark />
          </button>
        </div>
      </div>
      <div className="businessLine">
        <span>
          <MapPin />
          {nice(r.address)}, {nice(r.city)}, {r.state}{" "}
          {d.account.zip_code?.slice(0, 5)}
        </span>
        <span>
          <Phone />
          {telephone(r.phone)} {r.phone && <em>· {phoneLabel}</em>}
        </span>
      </div>
      <div className={"guard " + r.readiness}>
        <TriangleAlert />
        <div>{warning(r, d, b)}</div>
      </div>
      <div className="briefAngle">
        <div className="perfBox why">
          <h4>Why this practice</h4>
          <p>
            {why} {context}
          </p>
        </div>
        <div className="perfBox">
          <h4>
            {hold
              ? "Sales angle"
              : hint
                ? "Akomi angle to test"
                : "Discovery focus"}
          </h4>
          <b>{hold ? "Defer outreach" : topic.product}</b>
          <p>
            {hold ? "Resolve eligibility and branch identity first." : angle}
          </p>
        </div>
        <div className="perfBox">
          <h4>Suggested buyer</h4>
          <b>{hold ? "Unknown" : topic.buyer}</b>
          <p>{hold ? "Verify the office first." : "Confirm who owns this."}</p>
        </div>
      </div>
      {hint && (
        <div className="provisional">
          {hint.scope === "Organization" ? "Organization-wide" : "Branch"}{" "}
          finding · {hint.approved ? "Reviewed" : "Pending review"} · Confirm at
          this office.
          <button
            type="button"
            className="textLink"
            onClick={() => {
              review();
              brief.reveal(hint.ref);
            }}
          >
            View evidence
          </button>
        </div>
      )}
      {brief.query.isError && (
        <p>Research unavailable. Use general questions only.</p>
      )}
      {allowed ? (
        <section className="perfBox">
          <h3>Conversation playbook</h3>
          {play}
        </section>
      ) : (
        <details className="perfBox prepOnly">
          <summary>Conversation playbook · For preparation only</summary>
          <p>Wait for clearance before using these questions.</p>
          {play}
        </details>
      )}
    </div>
  );
}

export function AccountDetail({
  plan,
  research,
  site,
  open,
  close,
  save,
}: {
  site: Site;
  plan: (r: Site) => void;
  open: (s: Site) => void;
  close: () => void;
  save: () => void;
  research: () => void;
}) {
  const [editing, edit] = useState(false);
  const deep = useRef<HTMLDetailsElement>(null);
  const brief = useBrief(site);
  const info = useQuery({
    staleTime: 0,
    queryKey: ["detail", site.id, site.specialty],
    queryFn: () =>
      api<Detail>("/accounts/" + site.id + "?specialty=" + site.specialty),
  });
  const d = info.data,
    r = d?.branches.find((b) => b.id === site.id);
  function review() {
    if (!deep.current) return;
    deep.current.open = true;
    deep.current.scrollIntoView({ block: "start" });
    deep.current.querySelector("summary")?.focus({ preventScroll: true });
  }
  return (
    <Dialog title="Account brief" close={close} drawer>
      {d && r && !info.isError && !info.isFetching ? (
        editing ? (
          <Verification r={r} d={d} done={() => edit(false)} />
        ) : (
          <div className="detail">
            <SalesBrief
              r={r}
              d={d}
              brief={brief}
              save={save}
              plan={plan}
              review={review}
            />
            <details ref={deep} className="deepDive">
              <summary>
                Deep dive <span>Scores, research and evidence</span>
              </summary>
              <div className="rowline flex-wrap">
                <button className="outline" onClick={() => edit(true)}>
                  <ClipboardCheck />
                  Record verification
                </button>
                <button className="outline" onClick={research}>
                  Research account
                </button>
              </div>
              <p>{r.action}</p>
              <Intelligence brief={brief} key={r.id + r.specialty} />
              <History site={r.id} research={research} />
              {d.account.review_guidance.length > 0 && (
                <section>
                  <h3>Branch checks</h3>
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
              <section>
                <h3>Observed facts</h3>
                <p>
                  {r.target_count} of {r.observed} clinicians · {r.branches}{" "}
                  postal city sites · {d.account.num_org_mem || "Unknown"} group
                  members
                </p>
                <p>{d.account.specialty_mix}</p>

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
              </section>
              {["balanced", "confidence"].map((k) => (
                <section key={k}>
                  <h3>
                    <span>
                      {k === "balanced" ? "Commercial fit" : "Data confidence"}
                      <Info
                        about={
                          k === "balanced" ? "this fit" : "this confidence"
                        }
                      >
                        {k === "balanced"
                          ? "A way to order accounts. It does not estimate conversion."
                          : "Observed quality is " +
                            d.account.observed_quality +
                            "%."}
                      </Info>
                    </span>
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
                      <span className="perfRatio">
                        <i
                          style={{ width: (100 * x.points) / x.weight + "%" }}
                        />
                      </span>
                      <span>
                        {number(x.points)} / {x.weight}
                      </span>
                    </div>
                  ))}
                  {k !== "balanced" && (
                    <small>Evidence coverage {r.coverage}%</small>
                  )}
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
              <section>
                <h3>Associated locations · {d.branches.length - 1}</h3>
                {d.branches
                  .filter((x) => x.id !== r.id)
                  .map((x) => (
                    <button
                      className="branch"
                      key={x.id}
                      onClick={() => open(x)}
                    >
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
                      {JSON.parse(x.previous_scores)[r.specialty]?.readiness} →{" "}
                      {JSON.parse(x.new_scores)[r.specialty]?.readiness}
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
            </details>
          </div>
        )
      ) : (
        <div className="dialogbody">
          {info.error ? (
            <ErrorLine error={info.error} />
          ) : d && !r ? (
            "Branch unavailable. Reopen the account to check readiness."
          ) : (
            "Loading…"
          )}
        </div>
      )}
    </Dialog>
  );
}
