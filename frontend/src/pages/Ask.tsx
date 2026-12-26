import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search, Send } from "lucide-react";
import { api } from "../api";
import { useAction, useTranscripts } from "../hooks";
import { Empty, ErrorBox, PageHeader, Spinner, TranscriptSelect, TsLink } from "../components/ui";
import type { AskResponse } from "../types";
import { fmtTime } from "../utils";

export default function Ask() {
  const { items } = useTranscripts();
  const [mode, setMode] = useState<"ask" | "search">("ask");
  const [text, setText] = useState("");
  const [scope, setScope] = useState("");
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.68);
  const [streamed, setStreamed] = useState("");

  useEffect(() => {
    api.settings().then((s) => setThreshold(s.relevance_threshold)).catch(() => undefined);
  }, []);

  const ask = useAction(async (q: string, tIds: string[] | null, k: number, thr: number): Promise<AskResponse> => {
    setStreamed("");
    return api.askStream(q, tIds, k, (delta) => setStreamed((prev) => prev + delta), thr);
  });
  const search = useAction(api.search);
  const active = mode === "ask" ? ask : search;
  const ids = scope ? [scope] : null;
  const runQuery = (thr = threshold) => {
    if (!text.trim()) return;
    mode === "ask" ? ask.run(text, ids, topK, thr) : search.run(text, ids, topK, thr);
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); runQuery(); };
  const hasReady = items?.some((t) => t.status === "ready");

  if (items && !hasReady) return (<><PageHeader title="Ask RecallAI" /><Empty title="No searchable recordings yet" hint="Upload a recording and wait until it is ready." action={<Link to="/upload" className="btn-primary mt-2">Upload audio</Link>} /></>);
  return (
    <>
      <PageHeader title="Ask RecallAI" subtitle="Answers are grounded in your transcripts with clickable timestamp citations." right={
        <div className="flex rounded-xl border border-slate-200 p-1 dark:border-slate-700">{(["ask", "search"] as const).map((m) => <button key={m} onClick={() => setMode(m)} className={`rounded-lg px-4 py-1.5 text-sm font-medium ${mode === m ? "bg-indigo-600 text-white" : ""}`}>{m === "ask" ? "Ask" : "Search"}</button>)}</div>} />
      <form onSubmit={submit} className="card mb-6 space-y-3">
        <div className="grid gap-3 sm:grid-cols-[1fr_8rem_13rem]">
          <TranscriptSelect items={items ?? []} value={scope} onChange={setScope} allowAll />
          <label className="flex items-center gap-2 text-sm">Top-k<input type="number" min={1} max={20} className="input" value={topK} onChange={(e) => setTopK(Math.min(20, Math.max(1, Number(e.target.value) || 1)))} /></label>
          <label className="flex items-center gap-2 text-sm">
            <span className="shrink-0">Match</span>
            <select className="input" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))}>
              <option value={0.5}>Broad (0.50)</option>
              <option value={0.62}>Flexible (0.62)</option>
              <option value={0.68}>Balanced (0.68)</option>
              <option value={0.75}>Strict (0.75)</option>
            </select>
          </label>
        </div>
        <div className="flex gap-2"><input className="input" placeholder={mode === "ask" ? "Ask anything about your recordings…" : "Search transcripts semantically…"} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="btn-primary" disabled={active.loading || !text.trim()}>{mode === "ask" ? <Send className="h-4 w-4" /> : <Search className="h-4 w-4" />}{mode === "ask" ? "Ask" : "Search"}</button></div>
      </form>
      <ErrorBox message={active.error} />
      {active.loading && !(mode === "ask" && streamed) && <Spinner label={mode === "ask" ? "Retrieving context and generating answer…" : "Searching…"} />}
      {mode === "ask" && ask.loading && streamed && (
        <div className="card fade-in"><p className="whitespace-pre-wrap leading-relaxed">{streamed}<span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-indigo-500 align-middle" /></p></div>
      )}
      {mode === "ask" && ask.data && !ask.loading && (
        <div className="space-y-4 fade-in">
          <div className={`card ${ask.data.grounded ? "" : "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30"}`}>
            <p className="whitespace-pre-wrap leading-relaxed">{ask.data.answer}</p>
            {!ask.data.grounded && threshold > 0.5 && (
              <button
                type="button"
                onClick={() => { setThreshold(0.5); runQuery(0.5); }}
                className="btn-ghost mt-3 border border-amber-300 text-xs dark:border-amber-700"
              >
                Try broader match (0.50)
              </button>
            )}
          </div>
          {ask.data.citations.length > 0 && <h2 className="font-semibold">Sources</h2>}
          {ask.data.citations.map((c) => (
            <div key={c.index} className="card"><div className="mb-2 flex flex-wrap items-center gap-2"><span className="rounded bg-slate-100 px-1.5 text-xs font-semibold dark:bg-slate-800">[{c.index}]</span><span className="text-sm font-medium">{c.filename}</span><TsLink id={c.transcript_id} seconds={c.start} label={`${fmtTime(c.start)} – ${fmtTime(c.end)}`} /><span className="muted ml-auto">relevance {c.score.toFixed(2)}</span></div><p className="muted line-clamp-4">{c.text}</p></div>
          ))}
        </div>
      )}
      {mode === "search" && search.data && !search.loading && (
        <div className="space-y-3 fade-in">
          {search.data.results.length === 0 && (
            <Empty
              title="No matches above the relevance threshold"
              action={threshold > 0.5 ? (
                <button type="button" onClick={() => { setThreshold(0.5); runQuery(0.5); }} className="btn-ghost mt-2">
                  Try broader match (0.50)
                </button>
              ) : undefined}
            />
          )}
          {search.data.results.map((c) => <div key={c.index} className="card"><div className="mb-2 flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{c.filename}</span><TsLink id={c.transcript_id} seconds={c.start} /><span className="muted ml-auto">{c.score.toFixed(2)}</span></div><p className="text-sm">{c.text}</p></div>)}
        </div>
      )}
    </>
  );
}
