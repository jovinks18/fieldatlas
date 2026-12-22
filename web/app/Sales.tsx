import { useState } from "react";
import { Site, Query, SetQuery, Status, statuses } from "./core";
import { ArrowRight, Ban, ClipboardCheck, Phone, MapPin } from "lucide-react";

export type SalesView = "recommended" | "all";
export type Hint = {
  field: string;
  scope: string;
  approved: boolean;
  ref: string;
};
type Topic = {
  product: string;
  topic: string;
  buyer: string;
  angle: string;
  question: string;
  manager: string;
  owner: string;
};
const calls: Topic = {
  product: "Patient Calls",
  topic: "appointment requests",
  buyer: "Scheduling manager",
  angle: "Ask how appointment requests reach the right person.",
  question: "What happens if nobody can pick up a call?",
  manager: "How do you know a callback is complete?",
  owner: "How do you assess access to appointments?",
};
const benefits: Topic = {
  product: "Benefits",
  topic: "benefit checks",
  buyer: "Practice manager",
  angle: "Explore when coverage is checked before a visit.",
  question: "Where do you send a coverage question?",
  manager: "How do you track an unanswered coverage question?",
  owner: "When should a coverage question reach a clinician?",
};
const topics: Record<string, Topic> = {
  appointment: calls,
  insurance: benefits,
  benefits,
  referral: {
    product: "Referrals",
    topic: "incoming referrals",
    buyer: "Referral coordinator",
    angle: "Ask how a referral moves from receipt to booking.",
    question: "What do you do if a referral is incomplete?",
    manager: "How do you know which referrals are still open?",
    owner: "Which referrals need a clinician’s review before booking?",
  },
  authorization: {
    product: "Prior Authorizations",
    topic: "prior authorizations",
    buyer: "Authorization lead",
    angle: "Explore how the team follows a request through a decision.",
    question: "Who handles questions about authorization status?",
    manager: "How do you track requests awaiting a decision?",
    owner: "When do you get involved in authorization reviews?",
  },
  recall: {
    product: "Bringing Patients Back",
    topic: "follow-up visits",
    buyer: "Practice manager",
    angle: "Ask how the team identifies patients due for follow-up.",
    question: "How do you know when to offer a return visit?",
    manager: "How do you track follow-ups that are still unscheduled?",
    owner: "How do you decide when a return visit is due?",
  },
};
const general: Topic = {
  product: "General discovery",
  topic: "patient requests",
  buyer: "Practice manager",
  angle:
    "Start with how patients reach the office. Choose a product only after learning the process.",
  question: "What kinds of requests come in most often?",
  manager: "How do you know a request has been handled?",
  owner: "Which requests need a clinician’s input?",
};
export function topicFor(field?: string) {
  return field && Object.hasOwn(topics, field) ? topics[field] : general;
}
export function blocked(r: Site) {
  return r.readiness === "HOLD" || r.readiness === "EXCLUDED";
}
export function suggestion(r: Site, field?: string) {
  if (blocked(r)) return "Deferred";
  const topic = topicFor(field);
  if (topic !== general) return topic.product;
  return r.branches > 1 ? "Local or central intake?" : "Who handles intake?";
}
const actions: Record<string, [typeof Phone, string]> = {
  CALL_FIRST: [Phone, "Call to qualify"],
  VISIT_READY: [MapPin, "Plan a visit"],
  HOLD: [Ban, "Resolve conflict"],
  RESEARCH_REQUIRED: [ClipboardCheck, "Verify location"],
  EXCLUDED: [Ban, "No outreach"],
};
export function Next({ site }: { site: Site }) {
  const [Icon, text] = actions[site.readiness] || actions.EXCLUDED;
  return (
    <span className={"salesNext " + site.readiness}>
      <Icon />
      {text}
    </span>
  );
}
export function SalesSwitch({
  view,
  update,
}: {
  view: SalesView;
  update: SetQuery;
}) {
  return (
    <div className="perfSwitch" role="group" aria-label="Sales view">
      {(["recommended", "all"] as const).map((v) => (
        <button
          key={v}
          aria-pressed={view === v}
          onClick={() => update({ sales: v })}
        >
          {v === "recommended" ? "Recommended" : "All Accounts"}
        </button>
      ))}
    </div>
  );
}
export function SalesViews({
  update,
  counts,
  q,
}: {
  update: SetQuery;
  counts?: Record<string, number>;
  q: Query;
}) {
  const keys = [
    "VISIT_READY",
    "CALL_FIRST",
    "RESEARCH_REQUIRED",
    "HOLD",
    "EXCLUDED",
  ];
  return (
    <div
      className="readinessTotals tiles"
      role="group"
      aria-label="Filtered readiness counts"
    >
      {keys
        .filter(
          (k) => k !== "EXCLUDED" || q.scope === "all" || q.readiness === k,
        )
        .map((k) => (
          <button
            key={k}
            aria-pressed={q.readiness === k}
            title={
              q.readiness === k
                ? "Clear readiness filter"
                : "Filter by " + statuses[k]
            }
            onClick={() => update({ readiness: q.readiness === k ? "" : k })}
          >
            <Status value={k} />
            <b>{counts ? counts[k] || 0 : "–"}</b>
          </button>
        ))}
    </div>
  );
}
export function ReadinessGroup({
  state,
  count,
}: {
  state: string;
  count?: number;
}) {
  return (
    <div className="salesGroup">
      <Status value={state} />
      <span title={count && count > 1 ? "Highest fit first" : undefined}>
        {count}
      </span>
    </div>
  );
}

export function Playbook({ topic: t }: { topic: Topic }) {
  const [role, setRole] = useState(0);
  const scripts = [
    {
      name: "Front desk",
      opener:
        "Hi, I’m with Akomi. Could you help me find the right person to ask about " +
        t.topic +
        "?",
      questions: [
        "Does this office handle these locally?",
        t.question,
        "Who would be best to speak with next?",
      ],
      objection: "We’re busy right now.",
      response:
        "Of course. Is there a better time or a preferred way to reach the office?",
      next: "Ask permission to follow up through their preferred channel.",
    },
    {
      name: "Practice manager",
      opener:
        "Hi, I’m with Akomi. Could I ask how your team handles " +
        t.topic +
        " today?",
      questions: [
        "Who takes the first step?",
        t.manager,
        "What, if anything, would you change?",
      ],
      objection: "We already have a system.",
      response:
        "That makes sense. What does it cover well, and is there anything you handle separately?",
      next: "If there’s a gap, ask to walk through one example without patient details.",
    },
    {
      name: "Physician owner",
      opener:
        "Hi, I’m with Akomi. How do " +
        t.topic +
        " fit into the priorities for your practice?",
      questions: [
        t.owner,
        "What is working well for the team?",
        "How would you evaluate a change?",
      ],
      objection: "That’s up to our staff.",
      response:
        "Understood. Who could tell me how the process works day to day?",
      next: "Ask for an introduction if the topic matters to the practice.",
    },
  ];
  const current = scripts[role];
  return (
    <div className="playbook">
      <div
        className="perfSwitch"
        role="tablist"
        aria-label="Conversation playbook"
        onKeyDown={(e) => {
          if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key))
            return;
          e.preventDefault();
          const next =
            e.key === "Home"
              ? 0
              : e.key === "End"
                ? 2
                : (role + (e.key === "ArrowLeft" ? 2 : 1)) % 3;
          setRole(next);
          e.currentTarget.querySelectorAll("button")[next].focus();
        }}
      >
        {scripts.map((s, i) => (
          <button
            role="tab"
            aria-selected={i === role}
            tabIndex={i === role ? 0 : -1}
            id={"role-" + i}
            aria-controls="talk"
            key={s.name}
            onClick={() => setRole(i)}
          >
            {s.name}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="talk" aria-labelledby={"role-" + role}>
        <p className="opener">“{current.opener}”</p>
        <div className="talkGrid">
          <div>
            <h4>Discovery questions</h4>
            <ol>
              {current.questions.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ol>
          </div>
          <div>
            <h4>Possible objection</h4>
            <b>“{current.objection}”</b>
            <p>“{current.response}”</p>
          </div>
        </div>
        <div className="followUp">
          <ArrowRight />
          <b>Next step</b> {current.next}
        </div>
      </div>
    </div>
  );
}
