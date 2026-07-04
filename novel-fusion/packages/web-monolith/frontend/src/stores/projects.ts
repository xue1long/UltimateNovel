import { defineStore } from "pinia";
import { ref } from "vue";
import * as projectsApi from "../api/projects";
import type { Project } from "../api/client";

export const useProjectsStore = defineStore("projects", () => {
  const projects = ref<Project[]>([]);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function fetchAll() {
    loading.value = true;
    error.value = null;
    try {
      projects.value = await projectsApi.listProjects();
    } catch (e) {
      error.value = (e as Error).message;
    } finally {
      loading.value = false;
    }
  }

  async function create(name: string, description: string): Promise<Project | null> {
    try {
      const p = await projectsApi.createProject(name, description);
      projects.value.push(p);
      return p;
    } catch (e) {
      error.value = (e as Error).message;
      return null;
    }
  }

  return { projects, loading, error, fetchAll, create };
});