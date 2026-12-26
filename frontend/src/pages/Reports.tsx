import { useState } from "react";
import { Download, FileBarChart } from "lucide-react";
import { api } from "../api";
import { useAction, useTranscripts } from "../hooks";
import { ErrorBox, PageHeader, Spinner, TranscriptSelect, TsLink } from "../components/ui";
import type { Report, TimedItem } from "../types";
import { parseTime } from "../utils";

function toMarkdown(r: Report): string {
  const items = (xs: TimedItem[]) => xs.map((x) => `- ${x.timestamp ? `[${x.timestamp}] ` : ""}${x.text}`).join("\n") || "_None_";
  const actions = r.action_items.map((x) => `- [ ] ${x.task}${x.owner ? ` — ${x.owner}` : ""}${x.due ? ` (due ${x.due})` : ""}${x.timestamp ? ` [${x.timestamp}]` : ""}`).join("\n") || "_None_";
  return `# ${r.title}\n\n${r.overview}\n\n## Main discussion points\n${items(r.main_points)}\n\n## Decisions\n${items(r.decisions)}\n\n## Action items\n${actions}\n\n## Important timestamps\n${items(r.important_timestamps)}\n`;
}

export default function Reports() {
  const { items } = useTranscripts();
  const [id, setId] = useState("");
  const [type, setType] = useState("meeting");
  const a = useAction(api.report);
  const r = a.data && a.data.transcript_id === id ? a.data : null;
  const download = () => { if (!r) return; const url = URL.createObjectURL(new Blob([toMarkdown(r)], { type: "text/markdown" })); const l = document.createElement("a"); l.href = url; l.download = `${r.title.replace(/\W+/g, "_")}.md`; l.click(); URL.revokeObjectURL(url); };
  const Section = ({ title, list }: { title: string; list: TimedItem[] }) => (
    <div className="card"><h2 className="mb-2 font-semibold">{title}</h2>{list.length === 0 ? <p className="muted">Nothing recorded.</p> : <ul className="space-y-2">{list.map((x, i) => <li key={i} className="flex gap-2">{x.timestamp && <TsLink id={id} seconds={parseTime(x.timestamp)} label={x.timestamp} />}<span>{x.text}</span></li>)}</ul>}</div>
  );
  return (
    <>
      <PageHeader title="Reports" subtitle="Meeting or lecture reports with decisions, action items and key timestamps." />
      <div className="card mb-6 flex flex-wrap gap-3"><div className="min-w-60 flex-1"><TranscriptSelect items={items ?? []} value={id} onChange={setId} /></div>
        <select className="input !w-40" value={type} onChange={(e) => setType(e.target.value)}><option value="meeting">Meeting</option><option value="lecture">Lecture</option></select>
        <button className="btn-primary" disabled={!id || a.loading} onClick={() => a.run(id, type)}><FileBarChart className="h-4 w-4" />Generate</button>
        {r && <button className="btn-ghost" onClick={download}><Download className="h-4 w-4" />Markdown</button>}</div>
      <ErrorBox message={a.error} />{a.loading && <Spinner label="Building report…" />}
      {r && !a.loading && (
        <div className="space-y-4 fade-in">
          <div className="card"><h2 className="text-xl font-semibold">{r.title}</h2><p className="mt-2 leading-relaxed">{r.overview}</p></div>
          <Section title="Main discussion points" list={r.main_points} /><Section title="Decisions" list={r.decisions} />
          <div className="card"><h2 className="mb-2 font-semibold">Action items</h2>{r.action_items.length === 0 ? <p className="muted">Nothing recorded.</p> : <ul className="space-y-2">{r.action_items.map((x, i) => <li key={i} className="flex flex-wrap items-center gap-2">{x.timestamp && <TsLink id={id} seconds={parseTime(x.timestamp)} label={x.timestamp} />}<span>{x.task}</span>{x.owner && <span className="rounded bg-slate-100 px-2 text-xs dark:bg-slate-800">{x.owner}</span>}{x.due && <span className="muted">due {x.due}</span>}</li>)}</ul>}</div>
          <Section title="Important timestamps" list={r.important_timestamps} />
        </div>
      )}
    </>
  );
}
