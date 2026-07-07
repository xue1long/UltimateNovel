<script setup lang="ts">
/**
 * WritingSystemPicker.vue — V1.4 Task 7.3.2
 *
 * Two-column popover picker for writing system / style direction.
 * Left column: searchable listbox. Right column: live iframe srcDoc preview.
 *
 * Hover on a list item → preview updates immediately (no click needed).
 * Search filters by name (supports Chinese and English).
 * Preview panel renders a sample paragraph using the selected writing style.
 *
 * Anchor positioning: opens upward when near viewport bottom.
 * "不指定风格" option is a real listbox row.
 * Emits `select(writingSystemId)` on confirm.
 */
import { computed, createApp, h, onBeforeUnmount, onMounted, provide, ref, watch } from "vue";

// ─── Types ────────────────────────────────────────────────────────────────────

export interface WritingSystemSummary {
  id: string;
  name: string;        // English name
  nameZh: string;      // Chinese name
  summary: string;     // English description
  summaryZh: string;   // Chinese description
  mood?: string;       // e.g. "冷峻", "诗意"
  sampleText?: string; // sample prose in this style
  // Voice rules derived from WRITING.md
  voiceRules?: {
    sentenceLength?: "short" | "medium" | "long";
    punctuation?: "minimal" | "moderate" | "rich";
    rhythm?: "staccato" | "flowing" | "varied";
  };
}

export interface WritingSystemPickerProps {
  writingSystems: WritingSystemSummary[];
  selectedId: string | null;
  loading?: boolean;
}

// ─── Mock data (when no real writing-systems directory exists) ─────────────────

const MOCK_SYSTEMS: WritingSystemSummary[] = [
  {
    id: "no-spec",
    name: "No Specification",
    nameZh: "不指定风格",
    summary: "No specific writing style selected. Free writing without constraints.",
    summaryZh: "不指定具体文风，自由写作。",
    mood: "自由",
    sampleText: "这是一个没有任何风格约束的段落。你可以自由地使用任何句式、任何词汇、任何节奏来表达你的想法。文字像水一样流淌，没有既定的方向，也没有必须遵循的规则。",
  },
  {
    id: "cormac-mccarthy",
    name: "Cormac McCarthy",
    nameZh: "科马克·麦卡锡",
    summary: "Sparse, brutal prose with minimal punctuation. Long sentences that breathe. Desert existentialism.",
    summaryZh: "稀疏、残酷的散文，极简标点。长句如呼吸。沙漠存在主义。",
    mood: "冷峻",
    voiceRules: { sentenceLength: "long", punctuation: "minimal", rhythm: "flowing" },
    sampleText: "The road stretched out across the desert, a thin dark line against the pale sand. The sun hung in the sky like a white eye and the heat rose from the earth in waves. He walked on, his boots crunching on the dry ground, and the world was silent as a held breath.",
  },
  {
    id: "hemingway",
    name: "Ernest Hemingway",
    nameZh: "海明威",
    summary: "Clean, direct prose. Short sentences. Iceberg theory — what is left out is as important as what remains.",
    summaryZh: "简洁直接的散文。短句。冰山理论——省略的部分与保留的部分同样重要。",
    mood: "硬朗",
    voiceRules: { sentenceLength: "short", punctuation: "moderate", rhythm: "staccato" },
    sampleText: "The water was cold. It was always cold. He stood at the edge and looked out at the sea. The waves came in, slow and steady, and broke on the shore. He lit a cigarette and watched the smoke rise into the still air.",
  },
  {
    id: "default",
    name: "Default Novel",
    nameZh: "默认小说风格",
    summary: "Balanced narrative prose with moderate sentence length and standard punctuation. Suitable for most fiction.",
    summaryZh: "均衡的叙事散文，中等句长，标准标点。适合大多数小说。",
    mood: "均衡",
    voiceRules: { sentenceLength: "medium", punctuation: "moderate", rhythm: "varied" },
    sampleText: "她走进房间的时候，阳光正好从窗帘的缝隙里透进来，在地板上投下一道细长的光带。空气中漂浮着淡淡的咖啡香气，混合着旧书页的味道。她在窗边坐下，打开那本看了一半的小说，发现自己已经完全忘记了前面的情节。于是她翻回第一页，重新开始读。",
  },
];

// ─── Props / Emits ────────────────────────────────────────────────────────────

const props = defineProps<WritingSystemPickerProps>();
const emit = defineEmits<{
  (e: "select", id: string | null): void;
}>();

// ─── Local state ──────────────────────────────────────────────────────────────

const open = ref(false);
const query = ref("");
const hovered = ref<WritingSystemSummary | null>(null);
const hoveredNone = ref(false);
const triggerRef = ref<HTMLButtonElement | null>(null);
const popoverRef = ref<HTMLDivElement | null>(null);
const inputRef = ref<HTMLInputElement | null>(null);

interface Anchor {
  left: number;
  width: number;
  maxHeight: number;
  top?: number;
  bottom?: number;
}
const anchor = ref<Anchor | null>(null);

// Which writing system is the right-pane previewing?
let previewSystem: WritingSystemSummary | null = null;
let previewNone = false;

const allSystems = computed(() =>
  props.writingSystems.length > 0 ? props.writingSystems : MOCK_SYSTEMS,
);

const selected = computed(() =>
  allSystems.value.find((d) => d.id === props.selectedId) ?? null,
);

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase();
  if (q.length === 0) return allSystems.value;
  return allSystems.value.filter((d) => {
    const haystack = `${d.name} ${d.nameZh} ${d.summary} ${d.summaryZh} ${d.mood ?? ""}`.toLowerCase();
    return haystack.includes(q);
  });
});

// ─── Preview resolution ───────────────────────────────────────────────────────

const previewContent = computed<{ system: WritingSystemSummary | null; none: boolean }>(() => {
  if (!open.value) return { system: null, none: false };
  if (hovered.value) return { system: hovered.value, none: false };
  if (hoveredNone.value) return { system: null, none: true };
  if (props.selectedId != null) {
    const s = allSystems.value.find((d) => d.id === props.selectedId);
    return { system: s ?? null, none: false };
  }
  return { system: null, none: true };
});

// Build the HTML that goes into the preview iframe srcDoc
const previewHtml = computed<string>(() => {
  const { system, none } = previewContent.value;
  if (none) {
    return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      body { font-family: Georgia, serif; padding: 20px; font-size: 15px; line-height: 1.8; color: #555; }
    </style></head><body>
      <p style="color:#888;font-style:italic">不指定具体文风，自由写作</p>
    </body></html>`;
  }
  if (!system) {
    return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      body { font-family: Georgia, serif; padding: 20px; font-size: 15px; line-height: 1.8; color: #ccc; }
    </style></head><body>
      <p style="color:#aaa;font-style:italic">悬停一个风格以预览效果</p>
    </body></html>`;
  }

  // Render sample text with style-influenced CSS
  const sampleText = system.sampleText ?? system.summaryZh;
  const rules = system.voiceRules;
  const fontSize = rules?.sentenceLength === "short" ? "16px" : rules?.sentenceLength === "long" ? "14px" : "15px";
  const lineHeight = rules?.rhythm === "staccato" ? "1.5" : rules?.rhythm === "flowing" ? "2.0" : "1.8";
  const letterSpacing = rules?.punctuation === "rich" ? "0.02em" : "0";
  const fontFamily =
    system.id === "cormac-mccarthy"
      ? "Georgia, 'Times New Roman', serif"
      : system.id === "hemingway"
        ? "'Courier New', Courier, monospace"
        : "'Georgia', 'Noto Serif SC', serif";

  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
      font-family: ${fontFamily};
      font-size: ${fontSize};
      line-height: ${lineHeight};
      letter-spacing: ${letterSpacing};
      padding: 20px;
      color: #222;
      background: #fafaf8;
    }
    .mood-tag {
      display: inline-block;
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 10px;
      background: #e8e4df;
      color: #666;
      margin-bottom: 12px;
      font-family: system-ui, sans-serif;
    }
    .sample {
      font-size: ${fontSize};
      line-height: ${lineHeight};
      letter-spacing: ${letterSpacing};
      color: #1a1a1a;
    }
    .name-row {
      font-size: 12px;
      color: #888;
      margin-bottom: 10px;
      font-family: system-ui, sans-serif;
    }
  </style></head><body>
    <div class="name-row">${system.nameZh} · ${system.name}</div>
    ${system.mood ? `<span class="mood-tag">${system.mood}</span>` : ""}
    <p class="sample">${sampleText}</p>
  </body></html>`;
});

// ─── Popover positioning ──────────────────────────────────────────────────────

function updateAnchor() {
  const trigger = triggerRef.value;
  if (!trigger) return;
  const rect = trigger.getBoundingClientRect();
  const viewport = window.innerWidth;
  const popoverWidth = Math.min(440, Math.max(280, viewport - 24));
  const left = Math.max(8, Math.min(viewport - popoverWidth - 8, rect.left));
  const gap = 6;
  const margin = 12;
  const spaceBelow = window.innerHeight - rect.bottom - gap - margin;
  const spaceAbove = rect.top - gap - margin;
  const openUp = spaceBelow < 320 && spaceAbove > spaceBelow;
  if (openUp) {
    anchor.value = {
      bottom: window.innerHeight - rect.top + gap,
      left,
      width: popoverWidth,
      maxHeight: Math.max(220, Math.min(420, spaceAbove)),
    };
  } else {
    anchor.value = {
      top: rect.bottom + gap,
      left,
      width: popoverWidth,
      maxHeight: Math.max(220, Math.min(420, spaceBelow)),
    };
  }
}

// ─── Event handlers ───────────────────────────────────────────────────────────

function openPopover() {
  open.value = true;
  updateAnchor();
  setTimeout(() => inputRef.value?.focus(), 0);
}

function closePopover() {
  open.value = false;
  query.value = "";
  hovered.value = null;
  hoveredNone.value = false;
}

function selectSystem(id: string | null) {
  emit("select", id);
  closePopover();
}

function onInputChange(e: Event) {
  query.value = (e.target as HTMLInputElement).value;
}

function onGlobalMouseDown(e: MouseEvent) {
  if (!open.value) return;
  const target = e.target as Node;
  if (triggerRef.value?.contains(target)) return;
  if (popoverRef.value?.contains(target)) return;
  closePopover();
}

function onGlobalKeyDown(e: KeyboardEvent) {
  if (!open.value) return;
  if (e.key === "Escape") closePopover();
}

// ─── Lifecycle ────────────────────────────────────────────────────────────────

onMounted(() => {
  document.addEventListener("mousedown", onGlobalMouseDown);
  document.addEventListener("keydown", onGlobalKeyDown);
  window.addEventListener("resize", updateAnchor);
  window.addEventListener("scroll", updateAnchor, true);
});

onBeforeUnmount(() => {
  document.removeEventListener("mousedown", onGlobalMouseDown);
  document.removeEventListener("keydown", onGlobalKeyDown);
  window.removeEventListener("resize", updateAnchor);
  window.removeEventListener("scroll", updateAnchor, true);
});
</script>

<template>
  <div class="writing-system-picker" :class="{ open }">
    <!-- Trigger button -->
    <button
      ref="triggerRef"
      type="button"
      class="writing-system-picker-trigger"
      :class="{ picked: selected }"
      :disabled="loading"
      :aria-haspopup="true"
      :aria-expanded="open"
      @click="open ? closePopover() : openPopover()"
    >
      <span class="writing-system-picker-label">
        {{ loading ? "加载中…" : selected ? selected.nameZh : "选择文风" }}
      </span>
      <svg width="11" height="11" viewBox="0 0 11 11" fill="none" aria-hidden="true">
        <path d="M2 4L5.5 7.5L9 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
    </button>

    <!-- Popover portal -->
    <Teleport to="body">
      <div
        v-if="open && anchor"
        ref="popoverRef"
        class="writing-system-picker-popover"
        :data-placement="anchor.bottom !== undefined ? 'up' : 'down'"
        :style="{
          top: anchor.top,
          bottom: anchor.bottom,
          left: anchor.left,
          width: anchor.width,
          maxHeight: anchor.maxHeight + 'px',
        }"
      >
        <!-- Search -->
        <div class="writing-system-picker-search">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
            <circle cx="5" cy="5" r="4" stroke="currentColor" stroke-width="1.5"/>
            <path d="M8 8L11 11" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
          </svg>
          <input
            ref="inputRef"
            type="text"
            :value="query"
            @input="onInputChange"
            placeholder="搜索文风名称…"
            class="writing-system-picker-search-input"
          />
        </div>

        <!-- Two-column body -->
        <div class="writing-system-picker-body">
          <!-- Left: listbox -->
          <div class="writing-system-picker-list" role="listbox">
            <!-- "No specification" row -->
            <button
              type="button"
              class="writing-system-picker-option"
              :class="{ active: selectedId == null }"
              role="option"
              :aria-selected="selectedId == null"
              @mouseenter="hovered = null; hoveredNone = true"
              @mouseleave="hoveredNone = false"
              @mousedown.prevent="selectSystem(null)"
              @keydown.enter.prevent="selectSystem(null)"
              @keydown.space.prevent="selectSystem(null)"
            >
              <span class="writing-system-picker-option-title">不指定风格</span>
              <span
                v-if="selectedId == null"
                class="writing-system-picker-option-check"
              >
                <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
                  <path d="M2 7L5 10L11 3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
              </span>
            </button>

            <!-- System rows -->
            <button
              v-for="d in filtered"
              :key="d.id"
              type="button"
              class="writing-system-picker-option"
              :class="{ active: d.id === selectedId }"
              role="option"
              :aria-selected="d.id === selectedId"
              @mouseenter="hovered = d; hoveredNone = false"
              @mouseleave="hovered = null"
              @mousedown.prevent="selectSystem(d.id)"
              @keydown.enter.prevent="selectSystem(d.id)"
              @keydown.space.prevent="selectSystem(d.id)"
            >
              <div class="writing-system-picker-option-head">
                <span class="writing-system-picker-option-title">{{ d.nameZh }}</span>
                <span class="writing-system-picker-option-sub">{{ d.name }}</span>
              </div>
              <span
                v-if="d.id === selectedId"
                class="writing-system-picker-option-check"
              >
                <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
                  <path d="M2 7L5 10L11 3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
              </span>
            </button>

            <!-- Empty state -->
            <div v-if="filtered.length === 0" class="writing-system-picker-empty">
              没有找到匹配的文风
            </div>
          </div>

          <!-- Right: preview pane -->
          <div class="writing-system-picker-preview">
            <div v-if="previewContent.none" class="writing-system-picker-preview-none">
              <div class="writing-system-picker-preview-head">
                <strong>不指定风格</strong>
              </div>
              <p class="writing-system-picker-preview-summary">
                不指定具体文风，自由写作
              </p>
            </div>
            <template v-else-if="previewContent.system">
              <div class="writing-system-picker-preview-head">
                <strong>{{ previewContent.system.nameZh }}</strong>
                <span class="writing-system-picker-preview-subtitle">
                  {{ previewContent.system.name }}
                </span>
              </div>
              <p class="writing-system-picker-preview-summary">
                {{ previewContent.system.summaryZh }}
              </p>
              <div class="writing-system-picker-preview-stage">
                <iframe
                  class="writing-system-picker-preview-frame"
                  :srcDoc="previewHtml"
                  sandbox="allow-scripts"
                  scrolling="no"
                  title="风格预览"
                />
              </div>
            </template>
            <div v-else class="writing-system-picker-preview-stage">
              <div class="writing-system-picker-preview-hint">
                悬停左侧列表查看预览
              </div>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.writing-system-picker {
  position: relative;
  display: inline-block;
}

.writing-system-picker-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid #d0d0d0;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 13px;
  color: #333;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.writing-system-picker-trigger:hover {
  border-color: #b0b0b0;
  box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}
.writing-system-picker-trigger.picked {
  border-color: #6b8afd;
  color: #3d5afe;
}

.writing-system-picker-popover {
  position: fixed;
  z-index: 9999;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 10px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.15);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.writing-system-picker-search {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid #f0f0f0;
  color: #888;
}
.writing-system-picker-search-input {
  flex: 1;
  border: none;
  outline: none;
  font-size: 13px;
  color: #333;
  background: transparent;
}
.writing-system-picker-search-input::placeholder {
  color: #bbb;
}

.writing-system-picker-body {
  display: flex;
  flex: 1;
  overflow: hidden;
  min-height: 280px;
}

.writing-system-picker-list {
  width: 45%;
  border-right: 1px solid #f0f0f0;
  overflow-y: auto;
  padding: 6px 0;
}

.writing-system-picker-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 8px 12px;
  border: none;
  background: transparent;
  cursor: pointer;
  text-align: left;
  transition: background 0.1s;
}
.writing-system-picker-option:hover,
.writing-system-picker-option:focus {
  background: #f5f5ff;
  outline: none;
}
.writing-system-picker-option.active {
  background: #eef0ff;
}
.writing-system-picker-option-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.writing-system-picker-option-title {
  font-size: 13px;
  color: #222;
}
.writing-system-picker-option-sub {
  font-size: 11px;
  color: #aaa;
}
.writing-system-picker-option-check {
  color: #6b8afd;
  flex-shrink: 0;
}

.writing-system-picker-empty {
  padding: 16px 12px;
  color: #bbb;
  font-size: 13px;
  text-align: center;
}

.writing-system-picker-preview {
  width: 55%;
  overflow-y: auto;
  padding: 14px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.writing-system-picker-preview-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.writing-system-picker-preview-head strong {
  font-size: 14px;
  color: #1a1a1a;
}
.writing-system-picker-preview-subtitle {
  font-size: 11px;
  color: #aaa;
}
.writing-system-picker-preview-summary {
  font-size: 12px;
  color: #666;
  line-height: 1.5;
}

.writing-system-picker-preview-stage {
  flex: 1;
  margin-top: 4px;
}

.writing-system-picker-preview-frame {
  width: 100%;
  height: 200px;
  border: 1px solid #e8e8e8;
  border-radius: 6px;
  background: #fafaf8;
}

.writing-system-picker-preview-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: #ccc;
  font-size: 13px;
  font-style: italic;
}
</style>