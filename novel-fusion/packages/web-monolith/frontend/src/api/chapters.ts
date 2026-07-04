import { api, type Chapter, type CommitResponse, type RenderResponse } from "./client";

export async function listChapters(projectId: string): Promise<Chapter[]> {
  const r = await api.get<Chapter[]>("/chapters", { params: { project_id: projectId } });
  return r.data;
}

export async function getChapter(projectId: string, chapterId: string): Promise<Chapter> {
  const r = await api.get<Chapter>(`/chapters/${chapterId}`, { params: { project_id: projectId } });
  return r.data;
}

export async function createChapter(input: {
  project_id: string;
  chapter_id: string;
  title: string;
  body_md: string;
}): Promise<Chapter> {
  const r = await api.post<Chapter>("/chapters", input);
  return r.data;
}

export async function commitChapter(input: {
  project_id: string;
  chapter_id: string;
  body_md: string;
  frontmatter?: Record<string, unknown>;
  active_foreshadows?: string[];
}): Promise<CommitResponse> {
  const r = await api.post<CommitResponse>(`/chapters/${input.chapter_id}/commit`, input);
  return r.data;
}

export async function renderChapter(input: {
  project_id: string;
  chapter_id: string;
  body_md: string;
  protocol?: "markdown-block" | "tiptap" | "docx";
}): Promise<RenderResponse> {
  const r = await api.post<RenderResponse>(`/chapters/${input.chapter_id}/render`, input);
  return r.data;
}

export async function renderTiptapChapter(input: {
  project_id: string;
  chapter_id: string;
  tiptap_json: Record<string, unknown>;
}): Promise<RenderResponse> {
  const r = await api.post<RenderResponse>(
    `/chapters/${input.chapter_id}/render-tiptap`,
    { project_id: input.project_id, tiptap_json: input.tiptap_json },
  );
  return r.data;
}