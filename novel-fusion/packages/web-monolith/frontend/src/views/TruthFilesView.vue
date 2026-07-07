<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import TruthFileEditor from "../components/TruthFileEditor.vue";

const props = defineProps<{ id: string }>();

interface TruthInfo {
  name: string;
  label: string;
  size_bytes: number;
  updated_at: string | null;
}

const files = ref<TruthInfo[]>([]);
const selectedFile = ref<string | null>(null);
const fileContent = ref<any>(null);
const viewMode = ref<"json" | "markdown">("json");
const error = ref<string | null>(null);
const loading = ref(false);

onMounted(async () => {
  try {
    const r = await api.get(`/projects/${props.id}/truth`);
    files.value = r.data.files || [];
  } catch (e) {
    error.value = (e as Error).message;
  }
});

async function loadFile(name: string) {
  loading.value = true;
  error.value = null;
  try {
    if (viewMode.value === "markdown") {
      const r = await api.get(`/projects/${props.id}/truth/${name}.md`, {
        responseType: "text",
      });
      fileContent.value = r.data;
    } else {
      const r = await api.get(`/projects/${props.id}/truth/${name}`);
      fileContent.value = r.data;
    }
    selectedFile.value = name;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

async function initAll() {
  try {
    await api.post(`/projects/${props.id}/truth/init`);
    const r = await api.get(`/projects/${props.id}/truth`);
    files.value = r.data.files || [];
    error.value = null;
  } catch (e) {
    error.value = (e as Error).message;
  }
}
</script>

<template>
  <div>
    <h2>真相文件 · {{ id }}</h2>
    <div class="muted" style="margin-bottom:16px">InkOS 风格 7 文件长期记忆 — JSON（机器读写）+ Markdown（人类阅读）</div>

    <div v-if="error" class="error">{{ error }}</div>

    <div class="card">
      <div class="row" style="align-items:center;gap:12px">
        <button class="btn btn-primary" @click="initAll">初始化全部</button>
        <span class="muted" style="font-size:13px">已存在的文件不会被覆盖</span>
      </div>
    </div>

    <div class="card">
      <h3>文件列表</h3>
      <div v-if="files.length === 0" class="muted">暂无真相文件，请先初始化</div>
      <div v-for="f in files" :key="f.name" class="list-row">
        <div>
          <strong>{{ f.label }}</strong>
          <span class="muted"> · {{ f.name }}.json</span>
          <span v-if="f.size_bytes" class="muted"> · {{ (f.size_bytes / 1024).toFixed(1) }}KB</span>
          <span v-if="f.updated_at" class="muted"> · {{ f.updated_at }}</span>
        </div>
        <div class="row" style="gap:6px">
          <button class="btn" @click="viewMode='json'; loadFile(f.name)">JSON</button>
          <button class="btn" @click="viewMode='markdown'; loadFile(f.name)">MD</button>
        </div>
      </div>
    </div>

    <TruthFileEditor
      v-if="selectedFile"
      :project-id="id"
      :file-name="selectedFile"
      :content="fileContent"
      :view-mode="viewMode"
      @saved="loadFile(selectedFile)"
    />

    <div v-if="loading" class="muted" style="padding:16px">加载中…</div>
  </div>
</template>
