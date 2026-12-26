import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { RotateCcw, Search, Trash2 } from "lucide-react";
import { api } from "../api";
import { useTranscripts } from "../hooks";
import { Empty, ErrorBox, PageHeader, Spinner, StatusBadge } from "../components/ui";
import type { TranscriptDetail } from "../types";
import { fmtTime } from "../utils";

function List() {
  const { items, error } = useTranscripts();
  return (
    <>
      <PageHeader title="Transcripts" subtitle="All uploaded recordings." />
      <ErrorBox message={error} />
      {items === null ? <Spinner /> : items.length === 0 ? <Empty title="Nothing here yet" hint="Upload a recording to see its transcript." action={<Link to="/upload" className="btn-primary mt-2">Upload audio</Link>} /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((t) => (
            <Link key={t.id} to={`/transcripts/${t.id}`} className="card transition hover:-translate-y-0.5 hover:shadow-md">
              <div className="mb-2 flex items-start justify-between gap-2"><p className="truncate font-medium">{t.filename}</p><StatusBadge status={t.status} /></div>
              <p className="muted">{t.language ?? "Language pending"} · {t.duration_seconds ? fmtTime(t.duration_seconds) : "—"}</p>
              {t.error && <p className="mt-2 line-clamp-2 text-xs text-red-500">{t.error}</p>}
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

function Viewer({ id }: { id: string }) {
  const [t, setT] = useState<TranscriptDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [now, setNow] = useState(0);
  const audio = useRef<HTMLAudioElement>(null);
  const [params] = useSearchParams();
  const nav = useNavigate();

  useEffect(() => {
    let timer: number | undefined;
    const load = () => api.get(id).then((d) => { setT(d); if (!["ready", "failed"].includes(d.status)) timer = window.setTimeout(load, 3000); }).catch((e) => setError(e.message));
    load();
    return () => window.clearTimeout(timer);
  }, [id]);

  const seek = (sec: number) => { const a = audio.current; if (a) { a.currentTime = sec; a.play().catch(() => undefined); } };
  const startAt = Number(params.get("t") ?? 0);
  useEffect(() => { const a = audio.current; if (a && startAt) { const go = () => { a.currentTime = startAt; }; a.readyState > 0 ? go() : a.addEventListener("loadedmetadata", go, { once: true }); } }, [t?.status, startAt]);

  const segs = useMemo(() => (t?.segments ?? []).filter((s) => !q || s.text.toLowerCase().includes(q.toLowerCase())), [t, q]);
  if (error) return <ErrorBox message={error} />;
  if (!t) return <Spinner />;
  return (
    <>
      <PageHeader title={t.filename} subtitle={`${t.language ?? "Detecting language…"} · ${t.duration_seconds ? fmtTime(t.duration_seconds) : "—"} · ${t.chunk_count} chunks`}
        right={<div className="flex gap-2"><StatusBadge status={t.status} />{t.status === "failed" && <button className="btn-ghost" onClick={() => api.retry(id).then(() => location.reload())}><RotateCcw className="h-4 w-4" />Retry</button>}
          <button className="btn-ghost text-red-600" onClick={async () => { if (confirm("Delete this recording and its index?")) { await api.del(id); nav("/transcripts"); } }}><Trash2 className="h-4 w-4" />Delete</button></div>} />
      {t.error && <ErrorBox message={t.error} />}
      {t.size_bytes > 0 && (
        <div className="card sticky top-2 z-10 mb-4"><audio ref={audio} controls className="w-full" src={api.audioUrl(id)} onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} /></div>
      )}
      {t.status !== "ready" && t.status !== "failed" && <Spinner label={`Processing: ${t.status}…`} />}
      {t.segments.length > 0 && (
        <>
          <div className="relative mb-3"><Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" /><input className="input !pl-9" placeholder="Filter transcript…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <div className="card divide-y divide-slate-100 !p-0 dark:divide-slate-800">
            {segs.map((s, i) => {
              const active = now >= s.start && now < s.end;
              return (
                <button key={i} onClick={() => seek(s.start)} className={`flex w-full gap-4 px-5 py-3 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/50 ${active ? "bg-indigo-50 dark:bg-indigo-950/40" : ""}`}>
                  <span className="w-14 shrink-0 pt-0.5 text-xs font-medium text-indigo-600">{fmtTime(s.start)}</span>
                  <span className="text-sm leading-relaxed">{s.speaker && <b className="mr-1">{s.speaker}:</b>}{s.text}</span>
                </button>
              );
            })}
            {segs.length === 0 && <p className="muted p-5">No matching lines.</p>}
          </div>
        </>
      )}
    </>
  );
}

export default function Transcripts() {
  const { id } = useParams();
  return id ? <Viewer id={id} /> : <List />;
}
