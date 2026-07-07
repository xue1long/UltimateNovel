<script setup lang="ts">
import { ref, computed } from "vue";
import { api, type ImportResult } from "../api/client";

const props = defineProps<{
  projectId: string;
  open: boolean;
}>();
const emit = defineEmits<{
  (e: "close"): void;
  (e: "imported", result: ImportResult): void;
}>();

const text = ref<string>("");
const title = ref<string>("");
const author = ref<string>("");
const defaultTargetWords = ref<number | null>(null);
const status = ref<"idle" | "running" | "ok" | "partial" | "err">("idle");
const progress = ref<string>("");
const error = ref<string | null>(null);
const result = ref<ImportResult | null>(null);

const wordCount = computed(() => text.value.trim().split(/\s+/).filter(Boolean).length);
const canStart = computed(
  () => status.value === "idle" || status.value === "err" || status.value === "ok" || status.value === "partial",
);

function reset() {
  text.value = "";
  title.value = "";
  author.value = "";
  defaultTargetWords.value = null;
  status.value = "idle";
  progress.value = "";
  error.value = null;
  result.value = null;
}

function close() {
  emit("close");
}

async function startImport() {
  if (!text.value.trim()) {
    error.value = "请粘贴要导入的小说正文";
    return;
  }
  status.value = "running";
  error.value = null;
  progress.value = "正在切分章节…";
  result.value = null;
  try {
    const resp = await api.post<ImportResult>(
      `/projects/${props.projectId}/import`,
      {
        text: text.value,
        title: title.value,
        author: author.value,
        default_target_words: defaultTargetWords.value,
      },
    );
    result.value = resp.data;
    status.value = resp.data.status === "ok" ? "ok" : "partial";
    progress.value = `导入完成：${resp.data.imported_chapter_ids.length} 章`;
    emit("imported", resp.data);
  } catch (e: any) {
    status.value = "err";
    error.value = e?.response?.data?.detail?.error ?? e?.message ?? "导入失败";
    // The endpoint returns a 422 with detail containing partial results —
    // surface whatever it gives us.
    const detail = e?.response?.data?.detail;
    if (detail && typeof detail === "object") {
      progress.value = `导入部分完成：${detail.imported_chapter_ids?.length ?? 0} 章`;
    } else {
      progress.value = "";
    }
  }
}
</script>

<template>
  <div v-if="open" class="modal-backdrop" @click.self="close">
    <div class="modal-card" role="dialog" aria-modal="true">
      <header class="modal-header">
        <h3>导入小说正文</h3>
        <button class="btn" @click="close">关闭</button>
      </header>

      <div class="modal-body">
        <div class="row" style="gap:12px;margin-bottom:8px">
          <label>
            <span class="muted">书名</span>
            <input v-model="title" placeholder="例如：青云志" style="width:240px" />
          </label>
          <label>
            <span class="muted">作者</span>
            <input v-model="author" placeholder="可选" style="width:180px" />
          </label>
          <label>
            <span class="muted">默认目标字数</span>
            <input
              v-model.number="defaultTargetWords"
              type="number"
              placeholder="3000"
              min="100"
              max="100000"
              style="width:120px"
            />
          </label>
        </div>

        <textarea
          v-model="text"
          rows="14"
          placeholder="把整本小说粘贴到这里。支持中文章节（第N章）、英文章节（Chapter N）和 Markdown 标题（# 标题）。Project Gutenberg 的 *** START/END OF *** 头尾会自动剥离。"
          style="
            width:100%;
            min-height:280px;
            font-family:ui-monospace,monospace;
            font-size:13px;
            padding:8px;
            border:1px solid #e5e7eb;
            border-radius:4px;
            box-sizing:border-box;
          "
        ></textarea>

        <div class="muted" style="margin-top:4px;font-size:12px">
          共 {{ wordCount }} 词 · 系统会自动拆章并运行 Observer / Reflector / Auditor
          三个 Agent 做逆向工程，最终把发现写入 7 个真相文件。
        </div>

        <div v-if="progress" class="muted" style="margin-top:8px">{{ progress }}</div>
        <div v-if="error" class="error" style="margin-top:8px">{{ error }}</div>

        <div v-if="result" class="card" style="margin-top:12px">
          <h4 style="margin-top:0">导入结果</h4>
          <div class="muted">
            状态：<strong>{{ result.status }}</strong>　章节：{{ result.total_chapters }}
            写入：{{ result.imported_chapter_ids.length }}
          </div>
          <div v-if="result.characters_found.length" style="margin-top:8px">
            <strong>角色（{{ result.characters_found.length }}）：</strong>
            <span class="muted">{{ result.characters_found.join("、") }}</span>
          </div>
          <div v-if="result.items_found.length" style="margin-top:4px">
            <strong>物品（{{ result.items_found.length }}）：</strong>
            <span class="muted">{{ result.items_found.join("、") }}</span>
          </div>
          <div v-if="result.foreshadows_found.length" style="margin-top:4px">
            <strong>伏笔候选（{{ result.foreshadows_found.length }}）：</strong>
            <span class="muted">{{ result.foreshadows_found.slice(0, 5).join("；") }}</span>
          </div>
        </div>
      </div>

      <footer class="modal-footer">
        <button class="btn" :disabled="status === 'running'" @click="reset">
          清空
        </button>
        <button
          class="btn btn-primary"
          :disabled="!canStart || status === 'running' || !text.trim()"
          @click="startImport"
        >
          {{ status === "running" ? "正在导入…" : "开始导入" }}
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}
.modal-card {
  background: #fff;
  border-radius: 8px;
  width: min(880px, 96vw);
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 24px 48px rgba(15, 23, 42, 0.18);
}
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid #e5e7eb;
}
.modal-header h3 {
  margin: 0;
  font-size: 16px;
}
.modal-body {
  padding: 16px;
  overflow-y: auto;
  flex: 1;
}
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid #e5e7eb;
}
.error {
  color: #b91c1c;
}
</style>