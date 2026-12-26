export interface TranscriptSummary {
  id: string; filename: string; status: string; error?: string | null; language?: string | null;
  language_code?: string | null; duration_seconds?: number | null; size_bytes: number; chunk_count: number; created_at: string;
}
export interface Segment { start: number; end: number; text: string; speaker?: string | null }
export interface TranscriptDetail extends TranscriptSummary { segments: Segment[]; full_text?: string | null; transcription_model?: string | null; embedding_model?: string | null }
export interface Citation { index: number; transcript_id: string; filename: string; start: number; end: number; text: string; score: number; language?: string | null }
export interface AskResponse { answer: string; grounded: boolean; citations: Citation[] }
export interface Summary { transcript_id: string; filename: string; short_summary: string; detailed_summary: string; key_takeaways: string[]; topics: { name: string; description: string }[] }
export interface QuizQuestion { question: string; options: string[]; correct_index: number; explanation: string; timestamp?: string | null }
export interface Quiz { transcript_id: string; filename: string; questions: QuizQuestion[] }
export interface TimedItem { text: string; timestamp?: string | null }
export interface Report {
  transcript_id: string; filename: string; report_type: string; title: string; overview: string;
  main_points: TimedItem[]; decisions: TimedItem[]; action_items: { task: string; owner?: string | null; due?: string | null; timestamp?: string | null }[];
  important_timestamps: TimedItem[];
}
export interface RunResult { name: string; n_samples: number; n_chunks: number; fallback_count: number; timestamp: string; metrics: Record<string, number | null>; config: Record<string, string | number> }
export interface EvalState {
  status: "pending" | "measured"; reason?: string | null; dataset: { samples: number; created_at?: string; source?: string } | null;
  baseline: RunResult | null; modified: RunResult | null;
  comparison: { changed_variable: string; baseline_value: number; modified_value: number; delta: Record<string, number | null>; note: string } | null;
}
export interface AppSettings {
  gemini_model: string; transcription_model?: string; gemini_configured: boolean; embedding_model: string; max_upload_mb: number; chunk_target_tokens: number;
  chunk_max_tokens: number; chunk_overlap_ratio: number; retrieval_top_k: number; relevance_threshold: number; allowed_extensions: string[];
}
