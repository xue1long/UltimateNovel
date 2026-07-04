import { api, type QualityVerdict } from "./client";

export async function reviewChapter(input: {
  chapter_id: string;
  body_md: string;
  dimension_weights?: Record<string, number> | null;
}): Promise<QualityVerdict> {
  const r = await api.post<QualityVerdict>("/quality/review", input);
  return r.data;
}

export async function getVerdict(chapterId: string): Promise<QualityVerdict> {
  const r = await api.get<QualityVerdict>(`/quality/verdict/${chapterId}`);
  return r.data;
}