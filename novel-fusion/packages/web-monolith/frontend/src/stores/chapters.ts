import { defineStore } from "pinia";
import { ref } from "vue";
import * as chaptersApi from "../api/chapters";
import type { Chapter } from "../api/client";

export const useChaptersStore = defineStore("chapters", () => {
  const chapters = ref<Chapter[]>([]);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function fetchForProject(projectId: string) {
    loading.value = true;
    error.value = null;
    try {
      chapters.value = await chaptersApi.listChapters(projectId);
    } catch (e) {
      error.value = (e as Error).message;
    } finally {
      loading.value = false;
    }
  }

  async function getOne(projectId: string, chapterId: string): Promise<Chapter | null> {
    try {
      return await chaptersApi.getChapter(projectId, chapterId);
    } catch (e) {
      error.value = (e as Error).message;
      return null;
    }
  }

  async function create(input: {
    project_id: string;
    chapter_id: string;
    title: string;
    body_md: string;
  }): Promise<Chapter | null> {
    try {
      const c = await chaptersApi.createChapter(input);
      chapters.value.push(c);
      return c;
    } catch (e) {
      error.value = (e as Error).message;
      return null;
    }
  }

  return { chapters, loading, error, fetchForProject, getOne, create };
});