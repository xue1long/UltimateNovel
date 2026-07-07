<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  exportProject,
  downloadBlob,
  type ExportFormat,
} from "../api/export";
import type { Chapter } from "../api/client";

/**
 * Task 2.1 — Export Dialog
 *
 * Modal that lets the user pick an export format (epub / txt / md),
 * multi-select which chapters to include (all selected by default),
 * and set the book title / author.  Submitting fires
 * ``POST /projects/{id}/export`` and triggers a browser download.
 *
 * Visibility is controlled by the parent via ``v-model:open`` (a
 * boolean).  When the dialog is closed the form is reset so the next
 * open starts from a clean state.
 */

const props = defineProps<{
  /** Whether the dialog is visible. */
  open: boolean;
  /** Project ID whose chapters are being exported. */
  projectId: string;
  /** Project name (used as default title). */
  projectName?: string;
  /** Chapters available for selection. */
  chapters: Chapter[];
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
}>();

const format = ref<ExportFormat>("epub");
const title = ref(props.projectName ?? "");
const author = ref("");
/** Selected chapter IDs — seeded with every chapter on mount. */
const selectedIds = ref<string[]>([]);
const status = ref<"idle" | "running" | "ok" | "err">("idle");
const message = ref("");

// Keep title in sync if projectName changes after the dialog opens.
watch(
  () => props.projectName,
  (name) => {
    if (!title.value && name) title.value = name;
  },
);

// Reset form state every time the dialog opens.
watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      format.value = "epub";
      title.value = props.projectName ?? "";
      author.value = "";
      selectedIds.value = props.chapters.map((c) => c.chapter_id);
      status.value = "idle";
      message.value = "";
    }
  },
  { immediate: true },
);

const allSelected = computed({
  get: () =>
    selectedIds.value.length === props.chapters.length &&
    props.chapters.length > 0,
  set: (val: boolean) => {
    selectedIds.value = val ? props.chapters.map((c) => c.chapter_id) : [];
  },
});

function toggleChapter(chapterId: string) {
  const i = selectedIds.value.indexOf(chapterId);
  if (i >= 0) selectedIds.value.splice(i, 1);
  else selectedIds.value.push(chapterId);
}

function close() {
  emit("update:open", false);
}

async function submit() {
  if (status.value === "running") return;
  if (selectedIds.value.length === 0) {
    status.value = "err";
    message.value = "请至少选择一个章节";
    return;
  }
  status.value = "running";
  message.value = "";
  try {
    // Preserve the order the server already returns chapters in —
    // selectedIds is built from props.chapters in order, so this is
    // already book order.
    const response = await exportProject(props.projectId, {
      format: format.value,
      chapters: selectedIds.value,
      title: title.value || props.projectName || "Untitled",
      author: author.value,
    });
    // Axios Blob responses don't expose headers reliably across
    // environments — instead of re-issuing, derive the filename from
    // the user-provided title (sanitised) so the download is
    // predictable and we don't double the network round-trip.
    const filename = `${_safeFilename(title.value || props.projectName || "export")}.${
      format.value === "epub" ? "epub" : format.value === "txt" ? "txt" : "md"
    }`;
    downloadBlob(response, filename);
    status.value = "ok";
    message.value = `已下载 ${filename}`;
    // Auto-close after a short pause so the user sees the success
    // message.
    setTimeout(() => {
      if (status.value === "ok") close();
    }, 1200);
  } catch (e) {
    status.value = "err";
    message.value = (e as Error).message || "导出失败";
  }
}

/** Strip path separators / control chars for a safe local filename. */
function _safeFilename(s: string): string {
  return s.replace(/[\\/:*?"<>|\x00-\x1f]/g, "-").trim() || "export";
}
</script>

<template>
  <div v-if="open" class="export-overlay" @click.self="close">
    <div class="export-dialog card" role="dialog" aria-modal="true">
      <header class="row" style="justify-content:space-between;align-items:center">
        <h3 style="margin:0">导出项目章节</h3>
        <button class="btn" @click="close" aria-label="关闭">×</button>
      </header>

      <section>
        <label class="row" style="gap:12px;align-items:center">
          <span style="min-width:80px">书名</span>
          <input v-model="title" placeholder="默认使用项目名" style="flex:1" />
        </label>
        <label class="row" style="gap:12px;align-items:center;margin-top:8px">
          <span style="min-width:80px">作者</span>
          <input v-model="author" placeholder="可留空（EPUB 默认填 Unknown）" style="flex:1" />
        </label>
      </section>

      <section style="margin-top:12px">
        <strong>导出格式</strong>
        <div class="row" style="gap:16px;margin-top:6px">
          <label class="row" style="gap:6px;cursor:pointer">
            <input type="radio" name="export-fmt" value="epub" v-model="format" />
            EPUB（电子书）
          </label>
          <label class="row" style="gap:6px;cursor:pointer">
            <input type="radio" name="export-fmt" value="txt" v-model="format" />
            TXT（纯文本）
          </label>
          <label class="row" style="gap:6px;cursor:pointer">
            <input type="radio" name="export-fmt" value="md" v-model="format" />
            Markdown（原文）
          </label>
        </div>
      </section>

      <section style="margin-top:12px">
        <div class="row" style="justify-content:space-between;align-items:center">
          <strong>选择章节（{{ selectedIds.length }} / {{ chapters.length }}）</strong>
          <label class="row" style="gap:6px;cursor:pointer">
            <input type="checkbox" v-model="allSelected" />
            全选
          </label>
        </div>
        <div v-if="chapters.length === 0" class="muted" style="margin-top:8px">
          项目还没有章节
        </div>
        <ul v-else class="export-chapter-list">
          <li v-for="c in chapters" :key="c.chapter_id">
            <label class="row" style="gap:6px;cursor:pointer">
              <input
                type="checkbox"
                :checked="selectedIds.includes(c.chapter_id)"
                @change="toggleChapter(c.chapter_id)"
              />
              <span>{{ c.title }}</span>
              <span class="muted">· {{ c.chapter_id }}</span>
            </label>
          </li>
        </ul>
      </section>

      <footer class="row" style="justify-content:flex-end;gap:8px;margin-top:12px">
        <span v-if="status === 'ok'" class="success">{{ message }}</span>
        <span v-if="status === 'err'" class="error">{{ message }}</span>
        <button class="btn" @click="close">取消</button>
        <button class="btn btn-primary" :disabled="status === 'running'" @click="submit">
          {{ status === "running" ? "导出中…" : "下载" }}
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.export-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}

.export-dialog {
  width: min(560px, 92vw);
  max-height: 80vh;
  overflow-y: auto;
  padding: 16px;
}

.export-chapter-list {
  list-style: none;
  padding: 0;
  margin: 8px 0 0 0;
  max-height: 240px;
  overflow-y: auto;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
}
.export-chapter-list li {
  padding: 6px 8px;
  border-bottom: 1px solid #f0f0f0;
}
.export-chapter-list li:last-child {
  border-bottom: none;
}
</style>