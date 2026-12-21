import { useEffect, useRef, ReactNode } from "react";
import { X } from "lucide-react";

export type Site = {
  id: string;
  specialty: string;
  org: string;
  name: string | null;
  address: string;
  city: string;
  state: string;
  zip: string;
  phone: string | null;
  observed: number;
  target_count: number;
  concentration: number;
  branches: number;
  fit: number;
  confidence: number;
  coverage: number;
  readiness: string;
  action: string;
  eligible: boolean;
  status: string;
  lat: number | null;
  lon: number | null;
  baseline: number | null;
  focused: number;
  expansion: number;
};
export type Page = {
  items: Site[];
  total: number;
  mapped: number;
  readiness_counts: Record<string, number>;
  angles: Record<string, string>;
};
export type List = { name: string; id: string; size: number };
export type Query = Record<string, string>;
export type SetQuery = (v: Query, replace?: boolean) => void;
export const labels: Query = {
  orthopedic: "Orthopedics",
  gastroenterology: "Gastroenterology",
  cardiology: "Cardiology",
  all: "All specialties",
};
export const statuses: Query = {
  RESEARCH_REQUIRED: "Research required",
  HOLD: "On hold",
  CALL_FIRST: "Call first",
  VISIT_READY: "Visit ready",
  EXCLUDED: "Excluded",
};
export const checks: Query = {
  public_address: "Address",
  telephone: "Telephone",
  identity: "Organization identity",
  outpatient: "Outpatient office",
  vendor_access: "Vendor access",
  unit: "Suite or entrance",
};
export const base = "/api/v1";
export const nice = (s: string | null) =>
  s
    ?.toLowerCase()
    .replace(/\b[a-z]/g, (c) => c.toUpperCase())
    .replace(
      /\b(llp|pll[c]|llc|md|pa|ut|bhs|tmh|cls|usa|pc|tx|nw|sw|se|ne|lp|ii|iii|iv)\b/gi,
      (c) => c.toUpperCase(),
    ) || "Not reported";
export const number = (n: number) => Number(n.toFixed(2)).toString();
export const telephone = (s: string | null) =>
  s?.replace(/^(\d{3})(\d{3})(\d{4})$/, "($1) $2-$3") || "No unique number";
export async function api<T>(
  route: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const res = await fetch(base + route, {
    method,
    headers: { "Content-Type": "application/json" },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!res.ok) {
    const x = await res.json().catch(() => ({}));
    throw new Error(
      typeof x.detail === "string"
        ? x.detail
        : x.detail?.[0]?.msg || "Workspace unavailable. Check the local API.",
    );
  }
  return res.json();
}
export function Status({ value }: { value: string }) {
  return (
    <span className={"status " + value}>
      <i />
      {statuses[value]}
    </span>
  );
}
export function Fit({ value }: { value: number }) {
  return (
    <span className="fit" title="Commercial fit out of 100">
      <b>{number(value)}</b>
      <span>
        <i style={{ width: value + "%" }} />
      </span>
    </span>
  );
}
export function Dialog({
  title,
  close,
  children,
  drawer = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  drawer?: boolean;
}) {
  const el = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = el.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={el}
      className={drawer ? "drawer" : "modal"}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === el.current) close();
      }}
    >
      <article>
        <header>
          <h2>{title}</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </article>
    </dialog>
  );
}
export function Empty({ message }: { message: string }) {
  return <div className="empty">{message}</div>;
}
export function ErrorLine({ error }: { error: unknown }) {
  return error ? (
    <p role="alert" className="error">
      {String(error)}
    </p>
  ) : null;
}
