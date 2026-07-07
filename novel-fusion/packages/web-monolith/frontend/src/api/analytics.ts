import { api } from "./client";

// -- Task 5.5 — 分析仪表板 (Analytics Dashboard) API 客户端 -----------------

export interface BookViolation {
  rule_id: string;
  rule_name: string;
  count: number;
  severity: "low" | "medium" | "high";
}

export interface BookChapterRank {
  chapter_id: string;
  avg_score: number;
  verdict: "clean" | "revise" | "block";
  score: number;
  revisions_used: number;
}

export interface BookAigcPoint {
  chapter_id: string;
  tic_count: number;
  pass: boolean;
}

export interface BookAudit {
  project_id: string;
  total_chapters: number;
  committed_chapters: number;
  pass_rate: number;
  avg_revision_count: number;
  top_violations: BookViolation[];
  high_frequency_issues: Array<{
    rule_id: string;
    rule_name: string;
    appearance_rate: number;
    count: number;
  }>;
  chapter_rankings: BookChapterRank[];
  aigc_trend: BookAigcPoint[];
  generated_at: string;
}

export interface TokenUsageStats {
  total_tokens_in: number;
  total_tokens_out: number;
  total_cost_usd: number;
  per_chapter: Array<{
    chapter_id: string;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
  }>;
  per_model_class: Record<string, number>;
  per_provider: Record<
    string,
    { in: number; out: number; cost: number }
  >;
  generated_at: string;
}

export function getBookAudit(projectId: string): Promise<BookAudit> {
  return api.get(`/analytics/audit/${projectId}`).then((r) => r.data);
}

export function getTokenUsage(projectId: string): Promise<TokenUsageStats> {
  return api.get(`/analytics/tokens/${projectId}`).then((r) => r.data);
}