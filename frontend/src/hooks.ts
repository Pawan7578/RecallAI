import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { TranscriptSummary } from "./types";

/** Loads transcripts and polls every 3s while any are still processing. */
export function useTranscripts() {
  const [items, setItems] = useState<TranscriptSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setItems(await api.list()); setError(null); } catch (e) { setError((e as Error).message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!items?.some((t) => !["ready", "failed"].includes(t.status))) return;
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, [items, load]);
  return { items, error, reload: load };
}

/** Run an async action with loading/error state. */
export function useAction<A extends unknown[], R>(fn: (...a: A) => Promise<R>) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<R | null>(null);
  const run = async (...a: A) => {
    setLoading(true); setError(null);
    try { const r = await fn(...a); setData(r); return r; }
    catch (e) { setError((e as Error).message); return null; }
    finally { setLoading(false); }
  };
  return { run, loading, error, data, setData };
}
