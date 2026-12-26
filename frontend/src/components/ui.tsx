import { Loader2, AlertCircle, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import type { TranscriptSummary } from "../types";
import { fmtTime } from "../utils";

export const Spinner = ({ label }: { label?: string }) => (
  <div className="flex items-center gap-2 py-6 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{label ?? "Loading…"}</div>
);
export const ErrorBox = ({ message }: { message: string | null }) =>
  message ? <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{message}</div> : null;
export const Empty = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) => (
  <div className="card flex flex-col items-center gap-2 py-12 text-center"><Inbox className="h-8 w-8 text-slate-400" /><p className="font-medium">{title}</p>{hint && <p className="muted max-w-sm">{hint}</p>}{action}</div>
);
export const PageHeader = ({ title, subtitle, right }: { title: string; subtitle?: string; right?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{subtitle && <p className="muted mt-1">{subtitle}</p>}</div>{right}</div>
);
const colors: Record<string, string> = {
  ready: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
  failed: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
};
export const StatusBadge = ({ status }: { status: string }) => (
  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${colors[status] ?? "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300"}`}>
    {!["ready", "failed"].includes(status) && <Loader2 className="mr-1 inline h-3 w-3 animate-spin" />}{status}
  </span>
);
export const TsLink = ({ id, seconds, label }: { id: string; seconds: number; label?: string }) => (
  <Link to={`/transcripts/${id}?t=${Math.floor(seconds)}`} className="inline-flex items-center rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 dark:bg-indigo-950 dark:text-indigo-300">
    {label ?? fmtTime(seconds)}
  </Link>
);
/** Transcript dropdown; only ready transcripts can be chosen. */
export function TranscriptSelect({ items, value, onChange, allowAll }: { items: TranscriptSummary[]; value: string; onChange: (v: string) => void; allowAll?: boolean }) {
  const ready = items.filter((t) => t.status === "ready");
  return (
    <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
      {allowAll ? <option value="">All recordings</option> : <option value="">Select a recording…</option>}
      {ready.map((t) => <option key={t.id} value={t.id}>{t.filename}{t.language ? ` · ${t.language}` : ""}</option>)}
    </select>
  );
}
