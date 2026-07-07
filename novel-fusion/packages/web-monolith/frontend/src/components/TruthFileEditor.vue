<script setup lang="ts">
import { ref, watch } from "vue";
import { api } from "../api/client";

const props = defineProps<{
  projectId: string;
  fileName: string;
  content: any;
  viewMode: "json" | "markdown";
}>();
const emit = defineEmits<{ (e: "saved"): void }>();

const editing = ref<string>("");
const error = ref<string | null>(null);
const saving = ref(false);

watch(
  () => props.content,
  (val) => {
    if (props.viewMode === "json") {
      editing.value = typeof val === "string" ? val : JSON.stringify(val, null, 2);
    } else {
      editing.value = typeof val === "string" ? val : "";
    }
  },
  { immediate: true },
);

async function save() {
  if (props.viewMode !== "json") return; // markdown is read-only projection
  saving.value = true;
  error.value = null;
  try {
    const parsed = JSON.parse(editing.value);
    await api.put(`/projects/${props.projectId}/truth/${props.fileName}`, parsed);
    emit("saved");
  } catch (e) {
    error.value = `保存失败: ${(e as Error).message}`;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="card">
    <h3>
      {{ viewMode === "json" ? "编辑" : "预览" }}：{{ fileName }}
      <span v-if="viewMode === 'json'" class="muted" style="font-size:13px;margin-left:8px">（可编辑 JSON）</span>
      <span v-else class="muted" style="font-size:13px;margin-left:8px">（Markdown 只读投影）</span>
    </h3>
    <textarea
      v-if="viewMode === 'json'"
      v-model="editing"
      style="width:100%;min-height:300px;font-family:ui-monospace,monospace;font-size:13px;padding:8px;border:1px solid #e5e7eb;border-radius:4px"
    ></textarea>
    <pre
      v-else
      style="background:#fafafa;padding:16px;border-radius:4px;overflow-x:auto;font-size:14px;line-height:1.6;white-space:pre-wrap"
    >{{ editing }}</pre>
    <div v-if="viewMode === 'json'" class="row" style="margin-top:8px;gap:8px">
      <button class="btn btn-primary" :disabled="saving" @click="save">
        {{ saving ? "保存中…" : "保存" }}
      </button>
    </div>
    <div v-if="error" class="error" style="margin-top:8px">{{ error }}</div>
  </div>
</template>
