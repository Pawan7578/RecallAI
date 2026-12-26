import { useState } from "react";
import { CheckCircle2, ListChecks, RefreshCw, XCircle } from "lucide-react";
import { api } from "../api";
import { useAction, useTranscripts } from "../hooks";
import { ErrorBox, PageHeader, Spinner, TranscriptSelect, TsLink } from "../components/ui";
import { parseTime } from "../utils";

export default function QuizPage() {
  const { items } = useTranscripts();
  const [id, setId] = useState("");
  const [n, setN] = useState(5);
  const [difficulty, setDifficulty] = useState("medium");
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [submitted, setSubmitted] = useState(false);
  const a = useAction(api.quiz);
  const quiz = a.data;
  const score = quiz ? quiz.questions.filter((q, i) => answers[i] === q.correct_index).length : 0;

  const generate = async (refresh = false) => { setAnswers({}); setSubmitted(false); await a.run(id, n, difficulty, refresh); };
  return (
    <>
      <PageHeader title="Interactive quiz" subtitle="Test your understanding of a recording." />
      <div className="card mb-6 grid gap-3 sm:grid-cols-[1fr_7rem_8rem_auto_auto]">
        <TranscriptSelect items={items ?? []} value={id} onChange={setId} />
        <input type="number" min={3} max={20} className="input" value={n} onChange={(e) => setN(Math.min(20, Math.max(3, Number(e.target.value) || 3)))} />
        <select className="input" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>{["easy", "medium", "hard"].map((d) => <option key={d}>{d}</option>)}</select>
        <button className="btn-primary" disabled={!id || a.loading} onClick={() => generate(false)}><ListChecks className="h-4 w-4" />Generate</button>
        {quiz && <button className="btn-ghost" disabled={a.loading} onClick={() => generate(true)}><RefreshCw className="h-4 w-4" />Regenerate</button>}
      </div>
      <ErrorBox message={a.error} />{a.loading && <Spinner label="Writing questions…" />}
      {quiz && !a.loading && (
        <div className="space-y-4 fade-in">
          {submitted && <div className="card text-center"><p className="text-3xl font-bold">{score} / {quiz.questions.length}</p><p className="muted">{Math.round((score / quiz.questions.length) * 100)}% correct</p></div>}
          {quiz.questions.map((q, i) => (
            <div key={i} className="card"><p className="mb-3 font-medium">{i + 1}. {q.question}</p>
              <div className="space-y-2">{q.options.map((o, j) => {
                const chosen = answers[i] === j, right = j === q.correct_index;
                const style = submitted ? (right ? "border-emerald-500 bg-emerald-50 dark:bg-emerald-950/40" : chosen ? "border-red-400 bg-red-50 dark:bg-red-950/40" : "") : chosen ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40" : "";
                return <button key={j} disabled={submitted} onClick={() => setAnswers({ ...answers, [i]: j })} className={`flex w-full items-center justify-between rounded-xl border border-slate-200 px-4 py-2.5 text-left text-sm transition hover:border-indigo-400 dark:border-slate-700 ${style}`}>{o}{submitted && right && <CheckCircle2 className="h-4 w-4 text-emerald-600" />}{submitted && chosen && !right && <XCircle className="h-4 w-4 text-red-500" />}</button>;
              })}</div>
              {submitted && <div className="mt-3 text-sm"><p className="muted">{q.explanation}</p>{q.timestamp && <p className="mt-1">Discussed at <TsLink id={quiz.transcript_id} seconds={parseTime(q.timestamp)} label={q.timestamp} /></p>}</div>}
            </div>
          ))}
          {!submitted && <button className="btn-primary" disabled={Object.keys(answers).length < quiz.questions.length} onClick={() => setSubmitted(true)}>Submit answers</button>}
        </div>
      )}
    </>
  );
}
