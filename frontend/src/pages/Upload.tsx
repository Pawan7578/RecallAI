import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { UploadCloud, Youtube, ArrowRight, Loader2, Languages } from "lucide-react";
import { api } from "../api";
import { useTranscripts } from "../hooks";
import { ErrorBox, PageHeader, StatusBadge } from "../components/ui";
import { fmtBytes } from "../utils";

interface Job { uid: string; name: string; pct: number; error?: string; id?: string; isUrl?: boolean }

const YT_RE = /^(https?:\/\/)?(www\.)?(youtube\.com\/(watch\?.*v=|shorts\/|live\/)|youtu\.be\/)[A-Za-z0-9_\-]{11}/;

const LANGUAGES = [
  { value: "auto", label: "Auto-detect" },
  { value: "English", label: "English" },
  { value: "Tamil", label: "Tamil (தமிழ்)" },
  { value: "Hindi", label: "Hindi (हिन्दी)" },
  { value: "Kannada", label: "Kannada (ಕನ್ನಡ)" },
  { value: "Telugu", label: "Telugu (తెలుగు)" },
  { value: "Malayalam", label: "Malayalam (മലയാളം)" },
  { value: "Marathi", label: "Marathi (मराठी)" },
  { value: "Bengali", label: "Bengali (বাংলা)" },
  { value: "Gujarati", label: "Gujarati (ગુજરાતી)" },
  { value: "Punjabi", label: "Punjabi (ਪੰਜਾਬੀ)" },
  { value: "Urdu", label: "Urdu (اردو)" },
  { value: "Spanish", label: "Spanish" },
  { value: "French", label: "French" },
  { value: "German", label: "German" },
  { value: "Japanese", label: "Japanese" },
  { value: "Korean", label: "Korean" },
  { value: "Arabic", label: "Arabic" },
];

export default function UploadPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [drag, setDrag] = useState(false);
  const [language, setLanguage] = useState("auto");
  const [ytUrl, setYtUrl] = useState("");
  const [ytLoading, setYtLoading] = useState(false);
  const [ytError, setYtError] = useState<string | null>(null);
  const [maxMb, setMaxMb] = useState<number | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const { items, reload } = useTranscripts();

  useEffect(() => {
    api.settings().then((s) => setMaxMb(s.max_upload_mb)).catch(() => undefined);
  }, []);

  async function handle(files: FileList | File[]) {
    for (const file of Array.from(files)) {
      const uid = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setJobs((j) => [...j, { uid, name: file.name, pct: 0 }]);
      const update = (patch: Partial<Job>) =>
        setJobs((j) => j.map((x) => (x.uid === uid ? { ...x, ...patch } : x)));
      try {
        const r = await api.upload(file, (pct) => update({ pct }), language);
        update({ pct: 100, id: r.id });
        reload();
      } catch (e) {
        update({ error: (e as Error).message });
      }
    }
  }

  async function handleYtSubmit(e: React.FormEvent) {
    e.preventDefault();
    setYtError(null);
    const url = ytUrl.trim();
    if (!url) return;
    if (!YT_RE.test(url)) {
      setYtError("Please enter a valid YouTube URL (youtube.com or youtu.be).");
      return;
    }
    setYtLoading(true);
    try {
      const r = await api.ingestUrl(url, language);
      const uid = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setJobs((j) => [...j, { uid, name: r.filename, pct: 100, id: r.id, isUrl: true }]);
      setYtUrl("");
      reload();
    } catch (e) {
      setYtError((e as Error).message);
    } finally {
      setYtLoading(false);
    }
  }

  const processing = items?.filter((t) => jobs.some((j) => j.id === t.id)) ?? [];

  return (
    <>
      <PageHeader
        title="Upload audio"
        subtitle="MP3, WAV, M4A, AAC, OGG, FLAC or AIFF. Indian languages and mixed-language speech are supported."
      />

      {/* Spoken language hint */}
      <div className="card mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Languages className="h-5 w-5 text-indigo-500" />
          <div>
            <p className="text-sm font-medium">Spoken language</p>
            <p className="muted text-xs">Selecting the audio language improves non-English script accuracy.</p>
          </div>
        </div>
        <select
          className="input !w-56"
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
        >
          {LANGUAGES.map((l) => (
            <option key={l.value} value={l.value}>{l.label}</option>
          ))}
        </select>
      </div>

      {/* File drop zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); handle(e.dataTransfer.files); }}
        onClick={() => input.current?.click()}
        className={`card flex cursor-pointer flex-col items-center gap-3 border-2 border-dashed py-16 text-center transition ${
          drag ? "border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30" : ""
        }`}
      >
        <UploadCloud className="h-10 w-10 text-indigo-500" />
        <p className="font-medium">Drag &amp; drop audio here, or click to browse</p>
        <p className="muted">Transcription starts automatically and may take a few minutes for long recordings.</p>
        <input
          ref={input}
          type="file"
          multiple
          accept=".mp3,.wav,.m4a,.aac,.ogg,.flac,.aiff,.aif,audio/*"
          hidden
          onChange={(e) => e.target.files && handle(e.target.files)}
        />
      </div>

      {/* YouTube URL section */}
      <div className="card mt-6">
        <div className="mb-4 flex items-center gap-2">
          <Youtube className="h-5 w-5 text-red-500" />
          <h2 className="text-base font-semibold">Import from YouTube</h2>
        </div>
        <p className="muted mb-4 text-sm">
          Paste a YouTube video URL to queue background audio extraction and transcription automatically.
          Supports regular videos, Shorts, and live recordings.
        </p>
        <form onSubmit={handleYtSubmit} className="flex gap-2">
          <input
            type="url"
            value={ytUrl}
            onChange={(e) => { setYtUrl(e.target.value); setYtError(null); }}
            placeholder="https://www.youtube.com/watch?v=..."
            disabled={ytLoading}
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:focus:ring-indigo-800"
          />
          <button
            type="submit"
            disabled={ytLoading || !ytUrl.trim()}
            className="flex items-center gap-1.5 rounded-lg bg-red-500 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-red-600 disabled:opacity-50"
          >
            {ytLoading ? (
              <><Loader2 className="h-4 w-4 animate-spin" /> Queuing…</>
            ) : (
              <><ArrowRight className="h-4 w-4" /> Import</>
            )}
          </button>
        </form>
        {ytError && <div className="mt-3"><ErrorBox message={ytError} /></div>}
        <p className="mt-3 text-xs text-slate-400">
          {maxMb ? `Max ${maxMb} MB · ` : ""}Downloads in the background · No playlist support
        </p>
      </div>

      {/* Job progress cards */}
      <div className="mt-6 space-y-3">
        {jobs.map((j) => {
          const live = items?.find((t) => t.id === j.id);
          return (
            <div key={j.uid} className="card">
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  {j.isUrl && <Youtube className="h-4 w-4 shrink-0 text-red-500" />}
                  <p className="truncate text-sm font-medium">{live?.filename ?? j.name}</p>
                </div>
                {j.id && (
                  <Link to={`/transcripts/${j.id}`} className="shrink-0 text-sm text-indigo-600 hover:underline">
                    Open
                  </Link>
                )}
              </div>
              {j.error ? (
                <div className="mt-2"><ErrorBox message={j.error} /></div>
              ) : (
                <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full bg-indigo-600 transition-all"
                    style={{ width: `${j.pct}%` }}
                  />
                </div>
              )}
            </div>
          );
        })}
        {processing.map((t) => (
          <div key={t.id} className="card flex items-center justify-between gap-3">
            <span className="truncate">
              {t.filename} {t.size_bytes > 0 && <span className="muted">({fmtBytes(t.size_bytes)})</span>}
            </span>
            <StatusBadge status={t.status} />
          </div>
        ))}
      </div>
    </>
  );
}
