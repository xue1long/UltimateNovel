<script setup lang="ts">
import { ref, watch } from "vue";
import { renderTiptapChapter } from "../api/chapters";

// `doc` is a Tiptap JSON document. The backend endpoint /render-tiptap
// renders it as HTML so the preview is consistent with the canonical
// L6 editor-tiptap backend output.
const props = defineProps<{
  doc: any;
  chapterId: string;
  projectId: string;
}>();

const html = ref<string>("");
const usedFallback = ref<boolean>(false);
const error = ref<string | null>(null);
const loading = ref<boolean>(false);

async function refresh() {
  if (!props.doc) {
    html.value = "";
    usedFallback.value = false;
    error.value = null;
    return;
  }
  loading.value = true;
  error.value = null;
  try {
    const r = await renderTiptapChapter({
      project_id: props.projectId,
      chapter_id: props.chapterId,
      tiptap_json: props.doc,
    });
    html.value = r.html;
    usedFallback.value = r.used_fallback;
  } catch (e) {
    html.value = "";
    usedFallback.value = true;
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

watch(
  () => [props.doc, props.chapterId, props.projectId],
  refresh,
  { immediate: true, deep: true },
);
</script>

<template>
  <div class="card">
    <h3>Preview</h3>
    <div class="muted">
      <span v-if="loading">rendering…</span>
      <span v-else-if="usedFallback">server-rendered fallback</span>
      <span v-else>server-rendered via L6 editor-tiptap</span>
    </div>
    <div class="preview" v-html="html"></div>
    <div v-if="error" class="muted">server error: {{ error }}</div>
  </div>
</template>