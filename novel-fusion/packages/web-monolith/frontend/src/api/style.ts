import { api } from "./client";

// -- 类型定义 ------------------------------------------------------------

export type StyleFingerprint = {
  avg_sentence_length: number;
  sentence_length_stddev: number;
  ttr: number;
  dialogue_ratio: number;
  avg_paragraph_length: number;
  rhetorical_patterns: string[];
  chapter_opening_patterns: string[];
  chapter_ending_patterns: string[];
  adjective_density: number;
  voice_tags_per_1k: number;
};

export type StyleProfile = {
  project_id: string;
  fingerprint: StyleFingerprint;
  llm_style_guide: string;
  sample_chapter_ids: string[];
  analyzed_at: string;
};

// -- 客户端 --------------------------------------------------------------

/**
 * 运行风格分析：读取最近 3 章 → 抽指纹 → 调用 LLM 生成指南 → 持久化。
 */
export async function analyzeStyle(projectId: string): Promise<StyleProfile> {
  const r = await api.post<StyleProfile>(`/projects/${projectId}/style/analyze`);
  return r.data;
}

/**
 * 查询已持久化的风格档案。返回 null 表示尚未运行分析 (404)。
 */
export async function getStyleProfile(projectId: string): Promise<StyleProfile | null> {
  try {
    const r = await api.get<StyleProfile>(`/projects/${projectId}/style/profile`);
    return r.data;
  } catch (err) {
    if ((err as { response?: { status?: number } }).response?.status === 404) {
      return null;
    }
    throw err;
  }
}

/**
 * 风格注入 — 将风格指南作为 Markdown header 注入到 text 之前。
 */
export async function imitateStyle(
  projectId: string,
  text: string,
): Promise<{ wrapped: string; style_guide_chars: number }> {
  const r = await api.post<{ wrapped: string; style_guide_chars: number }>(
    `/projects/${projectId}/style/imitate`,
    { text },
  );
  return r.data;
}