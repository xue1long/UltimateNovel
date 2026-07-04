import { api, type Project } from "./client";

export async function listProjects(): Promise<Project[]> {
  const r = await api.get<Project[]>("/projects");
  return r.data;
}

export async function getProject(id: string): Promise<Project> {
  const r = await api.get<Project>(`/projects/${id}`);
  return r.data;
}

export async function createProject(name: string, description: string): Promise<Project> {
  const r = await api.post<Project>("/projects", { name, description });
  return r.data;
}