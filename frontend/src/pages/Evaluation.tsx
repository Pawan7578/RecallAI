import { useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBox, PageHeader, Spinner } from "../components/ui";
import type { EvalState } from "../types";

const LABELS: Record<string, string> = { faithfulness: "Faithfulness", answer_relevancy: "Answer relevancy", context_precision: "Context precision", context_recall: "Context recall" };
const f = (v?: number | null) => (v == null ? "n/a" : v.toFixed(3));

export default function Evaluation() {
  const [s, setS] = useState<EvalState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.evaluation().then(setS).catch((e) => setErr(e.message)); }, []);
  if (err) return <ErrorBox message={err} />;
  if (!s) return <Spinner />;
  return (
    <>
      <PageHeader title="RAG evaluation" subtitle="RAGAS metrics measured on questions drafted from your own transcripts." />
      {s.status === "pending" || !s.baseline || !s.modified || !s.comparison ? (
        <div className="card border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30">
          <p className="font-semibold">Results pending — nothing has been measured yet.</p>
          <p className="muted mt-1">{s.reason}</p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{`python -m evaluation.build_dataset --samples 30\npython -m evaluation.run_eval --baseline-chunk 400 --modified-chunk 200`}</pre>
          {s.dataset && <p className="muted mt-3">Dataset ready: {s.dataset.samples} samples.</p>}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="card overflow-x-auto"><p className="muted mb-3">Single changed variable: <b>{s.comparison.changed_variable}</b> ({s.comparison.baseline_value} → {s.comparison.modified_value}). {s.baseline.n_samples} samples. Fallback answers: baseline {s.baseline.fallback_count}, modified {s.modified.fallback_count}.</p>
            <table className="w-full text-sm"><thead><tr className="text-left text-slate-500"><th className="py-2">Metric</th><th>Baseline</th><th>Modified</th><th>Δ</th></tr></thead><tbody>
              {Object.keys(LABELS).map((k) => { const d = s.comparison!.delta[k]; return <tr key={k} className="border-t border-slate-100 dark:border-slate-800"><td className="py-2 font-medium">{LABELS[k]}</td><td>{f(s.baseline!.metrics[k])}</td><td>{f(s.modified!.metrics[k])}</td><td className={d == null ? "" : d >= 0 ? "text-emerald-600" : "text-red-500"}>{d == null ? "n/a" : (d >= 0 ? "+" : "") + d.toFixed(3)}</td></tr>; })}
            </tbody></table></div>
          <p className="muted">{s.comparison.note}</p>
        </div>
      )}
    </>
  );
}
