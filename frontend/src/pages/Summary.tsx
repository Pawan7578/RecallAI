import { useState } from "react";
import { RefreshCw, Sparkles } from "lucide-react";
import { api } from "../api";
import { useAction, useTranscripts } from "../hooks";
import { ErrorBox, PageHeader, Spinner, TranscriptSelect } from "../components/ui";

export default function SummaryPage() {
  const { items } = useTranscripts();
  const [id, setId] = useState("");
  const a = useAction(api.summarize);
  const s = a.data && a.data.transcript_id === id ? a.data : null;
  return (
    <>
      <PageHeader title="Smart summary" subtitle="Short and detailed summaries, key takeaways and topics." />
      <div className="card mb-6 flex flex-wrap gap-3"><div className="min-w-60 flex-1"><TranscriptSelect items={items ?? []} value={id} onChange={setId} /></div>
        <button className="btn-primary" disabled={!id || a.loading} onClick={() => a.run(id)}><Sparkles className="h-4 w-4" />Generate</button>
        {s && <button className="btn-ghost" disabled={a.loading} onClick={() => a.run(id, true)}><RefreshCw className="h-4 w-4" />Regenerate</button>}</div>
      <ErrorBox message={a.error} />{a.loading && <Spinner label="Summarizing…" />}
      {s && !a.loading && (
        <div className="space-y-4 fade-in">
          <div className="card"><h2 className="mb-2 font-semibold">Short summary</h2><p className="leading-relaxed">{s.short_summary}</p></div>
          <div className="card"><h2 className="mb-2 font-semibold">Detailed summary</h2><p className="whitespace-pre-wrap leading-relaxed">{s.detailed_summary}</p></div>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="card"><h2 className="mb-2 font-semibold">Key takeaways</h2><ul className="list-disc space-y-1.5 pl-5">{s.key_takeaways.map((k, i) => <li key={i}>{k}</li>)}</ul></div>
            <div className="card"><h2 className="mb-2 font-semibold">Important topics</h2><ul className="space-y-2">{s.topics.map((t, i) => <li key={i}><b>{t.name}</b><p className="muted">{t.description}</p></li>)}</ul></div>
          </div>
        </div>
      )}
    </>
  );
}
