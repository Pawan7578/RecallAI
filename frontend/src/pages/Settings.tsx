import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { api } from "../api";
import { useTheme } from "../components/Layout";
import { ErrorBox, PageHeader, Spinner } from "../components/ui";
import type { AppSettings } from "../types";

export default function SettingsPage() {
  const { dark, toggle } = useTheme();
  const [s, setS] = useState<AppSettings | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.settings().then(setS).catch((e) => setErr(e.message)); }, []);
  const rows = s ? [
    ["LLM model (Q&A / Summary)", s.gemini_model],
    ["Transcription model", s.transcription_model ?? s.gemini_model],
    ["Gemini API key", s.gemini_configured ? "configured" : "NOT configured (set GEMINI_API_KEY in .env)"],
    ["Embedding model", s.embedding_model], ["Chunk size (target / max tokens)", `${s.chunk_target_tokens} / ${s.chunk_max_tokens}`],
    ["Chunk overlap", `${Math.round(s.chunk_overlap_ratio * 100)}%`], ["Default top-k", s.retrieval_top_k], ["Relevance threshold", s.relevance_threshold],
    ["Max upload", `${s.max_upload_mb} MB`], ["Audio formats", s.allowed_extensions.join(" ")],
  ] : [];
  return (
    <>
      <PageHeader title="Settings" subtitle="Server configuration is read-only here; edit your .env file and restart." />
      <div className="card mb-4 flex items-center justify-between"><div><p className="font-medium">Appearance</p><p className="muted">Switch between light and dark mode.</p></div><button className="btn-ghost" onClick={toggle}>{dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}{dark ? "Light" : "Dark"}</button></div>
      <ErrorBox message={err} />{!s && !err && <Spinner />}
      {s && <div className="card divide-y divide-slate-100 !p-0 dark:divide-slate-800">{rows.map(([k, v]) => <div key={String(k)} className="flex justify-between gap-4 px-5 py-3 text-sm"><span className="text-slate-500">{k}</span><span className="text-right font-medium">{String(v)}</span></div>)}</div>}
    </>
  );
}
