import axios from "axios";

// Vite proxies /api/* → http://localhost:8765/* during `npm run dev`.
// In prod (built into FastAPI's static mount), the backend serves at the
// same origin so a relative /api prefix works without any extra config.
export const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
  timeout: 30_000,
});

export type Project = {
  id: string;
  name: string;
  description: string;
  created_at: string;
};

export type Chapter = {
  project_id: string;
  chapter_id: string;
  title: string;
  body_md: string;
  state: string;
  word_count: number;
  created_at: string;
  updated_at: string;
};

export type CommitResponse = {
  commit_id: string;
  state: string;
  persisted_to: string[];
  foreshadow_transitions: Array<Record<string, string>>;
};

export type RenderResponse = {
  chapter_id: string;
  html: string;
  protocol: string;
  used_fallback: boolean;
};

export type AgentInfo = { name: string; description: string };

export type AgentInvokeResponse = {
  task_id: string;
  status: "pending" | "running" | "clean" | "revise" | "block";
  result: Record<string, unknown> | null;
  error: string | null;
};

export type QualityVerdict = {
  chapter_id: string;
  verdict: "clean" | "revise" | "block";
  per_dimension_scores: Record<string, number>;
  ai_tic_violations: Array<Record<string, unknown>>;
  revisions_used: number;
};