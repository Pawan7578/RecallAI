import type { AppSettings, AskResponse, Citation, EvalState, Quiz, Report, Summary, TranscriptDetail, TranscriptSummary } from "./types";

const API_ORIGIN = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
const BASE = `${API_ORIGIN}/api/v1`;

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { const j = await res.json(); msg = j?.error?.message || j?.detail || msg; } catch { /* non-JSON error */ }
    throw new Error(msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
const post = <T,>(path: string, body: unknown) =>
  req<T>(`${BASE}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => req<{ status: string; database: string; gemini_configured: boolean }>(`${API_ORIGIN}/health`),
  settings: () => req<AppSettings>(`${BASE}/settings`),
  list: () => req<TranscriptSummary[]>(`${BASE}/transcripts`),
  get: (id: string) => req<TranscriptDetail>(`${BASE}/transcripts/${id}`),
  del: (id: string) => req<void>(`${BASE}/transcripts/${id}`, { method: "DELETE" }),
  retry: (id: string) => req<unknown>(`${BASE}/transcripts/${id}/retry`, { method: "POST" }),
  audioUrl: (id: string) => `${BASE}/transcripts/${id}/audio`,
  ask: (question: string, transcript_ids: string[] | null, top_k: number, threshold?: number) =>
    post<AskResponse>("/ask", { question, transcript_ids, top_k, ...(threshold !== undefined ? { threshold } : {}) }),
  async askStream(
    question: string,
    transcript_ids: string[] | null,
    top_k: number,
    onDelta: (text: string) => void,
    threshold?: number,
  ): Promise<AskResponse> {
    const res = await fetch(`${BASE}/ask/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, transcript_ids, top_k, ...(threshold !== undefined ? { threshold } : {}) }),
    });
    if (!res.ok) {
      let msg = `${res.status} ${res.statusText}`;
      try { const j = await res.json(); msg = j?.error?.message || j?.detail || msg; } catch { /* ignore */ }
      throw new Error(msg);
    }
    const reader = res.body?.getReader();
    if (!reader) return post<AskResponse>("/ask", { question, transcript_ids, top_k, ...(threshold !== undefined ? { threshold } : {}) });
    const dec = new TextDecoder();
    let buf = "";
    let final: AskResponse | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const ev = JSON.parse(line);
        if (ev.type === "delta") onDelta(ev.text);
        else if (ev.type === "error") throw new Error(ev.message || "Streaming error");
        else if (ev.type === "done") final = { answer: ev.answer, grounded: ev.grounded, citations: ev.citations };
      }
    }
    if (!final) throw new Error("Stream ended without a final response");
    return final;
  },
  search: (query: string, transcript_ids: string[] | null, top_k: number, threshold?: number) =>
    post<{ results: Citation[] }>("/search", { query, transcript_ids, top_k, ...(threshold !== undefined ? { threshold } : {}) }),
  summarize: (transcript_id: string, refresh = false) => post<Summary>("/summarize", { transcript_id, refresh }),
  quiz: (transcript_id: string, num_questions: number, difficulty: string, refresh = false) => post<Quiz>("/quiz", { transcript_id, num_questions, difficulty, refresh }),
  report: (transcript_id: string, report_type: string, refresh = false) => post<Report>("/report", { transcript_id, report_type, refresh }),
  evaluation: () => req<EvalState>(`${BASE}/evaluation`),
  ingestUrl: (url: string, language = "auto") =>
    post<{ id: string; status: string; filename: string }>("/ingest_url", { url, language }),
  upload(file: File, onProgress: (pct: number) => void, language = "auto"): Promise<{ id: string; status: string }> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${BASE}/ingest`);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
      xhr.onload = () => {
        let body: any = null;
        try { body = JSON.parse(xhr.responseText); } catch { /* ignore */ }
        xhr.status < 300 ? resolve(body) : reject(new Error(body?.error?.message || `Upload failed (${xhr.status})`));
      };
      xhr.onerror = () => reject(new Error("Network error: is the backend running?"));
      const fd = new FormData();
      fd.append("file", file);
      fd.append("language", language);
      xhr.send(fd);
    });
  },
};
