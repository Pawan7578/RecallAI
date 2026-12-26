import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { CheckCircle2, Clock, FileAudio, Upload } from "lucide-react";
import { api } from "../api";
import { useTranscripts } from "../hooks";
import { Empty, ErrorBox, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { fmtTime } from "../utils";

export default function Dashboard() {
  const { items, error } = useTranscripts();
  const [health, setHealth] = useState<string>("checking");
  useEffect(() => { api.health().then((h) => setHealth(h.status)).catch(() => setHealth("offline")); }, []);
  const ready = items?.filter((t) => t.status === "ready") ?? [];
  const total = ready.reduce((a, t) => a + (t.duration_seconds ?? 0), 0);
  const stats = [
    { label: "Recordings", value: items?.length ?? "–", icon: FileAudio },
    { label: "Ready to query", value: ready.length, icon: CheckCircle2 },
    { label: "Audio indexed", value: fmtTime(total), icon: Clock },
  ];
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Turn recordings into searchable knowledge." right={<div className="flex items-center gap-3"><span className="muted">API: <b className={health === "ok" ? "text-emerald-600" : "text-red-500"}>{health}</b></span><Link to="/upload" className="btn-primary"><Upload className="h-4 w-4" />Upload audio</Link></div>} />
      <ErrorBox message={error} />
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        {stats.map((s) => <div key={s.label} className="card flex items-center gap-4"><div className="grid h-11 w-11 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950"><s.icon className="h-5 w-5" /></div><div><p className="muted">{s.label}</p><p className="text-2xl font-semibold">{s.value}</p></div></div>)}
      </div>
      <h2 className="mb-3 font-semibold">Recent recordings</h2>
      {items === null ? <Spinner /> : items.length === 0 ? <Empty title="No recordings yet" hint="Upload an MP3, WAV or M4A to get a transcript you can search and question." action={<Link to="/upload" className="btn-primary mt-2">Upload your first recording</Link>} /> : (
        <div className="card divide-y divide-slate-100 !p-0 dark:divide-slate-800">
          {items.slice(0, 8).map((t) => (
            <Link key={t.id} to={`/transcripts/${t.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50 dark:hover:bg-slate-800/50">
              <div className="min-w-0"><p className="truncate font-medium">{t.filename}</p><p className="muted">{t.language ?? "—"} · {t.duration_seconds ? fmtTime(t.duration_seconds) : "—"} · {t.chunk_count} chunks</p></div>
              <StatusBadge status={t.status} />
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
