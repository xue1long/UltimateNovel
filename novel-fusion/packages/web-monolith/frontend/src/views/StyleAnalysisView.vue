<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { marked } from "marked";
import {
  analyzeStyle,
  getStyleProfile,
  imitateStyle,
  type StyleProfile,
} from "../api/style";

const props = defineProps<{ id: string }>();

const profile = ref<StyleProfile | null>(null);
const error = ref<string | null>(null);
const busy = ref(false);
const imitateInput = ref("");
const imitateOutput = ref<string | null>(null);
const imitateBusy = ref(false);

// 指标描述 — 中文悬浮提示。
const METRIC_LABELS: Record<string, { label: string; desc: string; suffix?: string }> = {
  avg_sentence_length: { label: "平均句长", desc: "每句平均字符数（含标点）", suffix: "字/句" },
  sentence_length_stddev: { label: "句长标准差", desc: "句子长度的波动幅度，越大节奏越跳跃", suffix: "" },
  ttr: { label: "词汇多样性 (TTR)", desc: "Type-Token Ratio — unique / total", suffix: "" },
  dialogue_ratio: { label: "对话占比", desc: "引号内字符占总字符比例", suffix: "" },
  avg_paragraph_length: { label: "平均段落长", desc: "每段平均字符数", suffix: "字/段" },
  adjective_density: { label: "形容词密度", desc: "每 1000 字的形容词出现次数", suffix: "/千字" },
  voice_tags_per_1k: { label: "语音标签密度", desc: "每 1000 字的对话标签（说道 / asked 等）", suffix: "/千字" },
};

const llmGuideHtml = computed(() => {
  if (!profile.value?.llm_style_guide) return "";
  return marked.parse(profile.value.llm_style_guide, { async: false }) as string;
});

onMounted(async () => {
  await loadProfile();
});

async function loadProfile() {
  busy.value = true;
  error.value = null;
  try {
    profile.value = await getStyleProfile(props.id);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}

async function runAnalyze() {
  busy.value = true;
  error.value = null;
  try {
    profile.value = await analyzeStyle(props.id);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}

async function runImitate() {
  if (!profile.value) return;
  imitateBusy.value = true;
  error.value = null;
  try {
    const r = await imitateStyle(props.id, imitateInput.value);
    imitateOutput.value = r.wrapped;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    imitateBusy.value = false;
  }
}

function fmt(value: number): string {
  if (Number.isInteger(value)) return String(value);
  return value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
}
</script>

<template>
  <div>
    <h2>风格分析 · {{ id }}</h2>
    <div class="muted" style="margin-bottom:16px">
      基于最近 3 章正文提取统计指纹，并调用 LLM 生成 Markdown 风格指南。指南可用于 Writer Agent 的 prompt 注入。
    </div>

    <div v-if="error" class="error">{{ error }}</div>

    <div class="card">
      <div class="row" style="align-items:center;gap:12px">
        <button class="btn btn-primary" :disabled="busy" @click="runAnalyze">
          {{ busy ? "分析中…" : "开始分析" }}
        </button>
        <button class="btn" :disabled="busy" @click="loadProfile">刷新</button>
        <span v-if="profile" class="muted" style="font-size:13px">
          上次分析：{{ profile.analyzed_at }} · 采样章节：{{ profile.sample_chapter_ids.join(", ") || "（无）" }}
        </span>
      </div>
    </div>

    <template v-if="profile">
      <!-- 风格指纹 -->
      <div class="card">
        <h3>风格指纹</h3>
        <div class="grid-2">
          <div v-for="(meta, key) in METRIC_LABELS" :key="key" class="metric">
            <div class="metric-label">{{ meta.label }}</div>
            <div class="metric-value">
              {{ fmt(profile.fingerprint[key as keyof typeof profile.fingerprint] as number) }}
              <span v-if="meta.suffix" class="metric-suffix">{{ meta.suffix }}</span>
            </div>
            <div class="metric-desc">{{ meta.desc }}</div>
          </div>
        </div>

        <div v-if="profile.fingerprint.rhetorical_patterns.length" class="sub-section">
          <strong>修辞模式：</strong>
          <span v-for="p in profile.fingerprint.rhetorical_patterns" :key="p" class="tag">
            {{ p }}
          </span>
        </div>

        <div v-if="profile.fingerprint.chapter_opening_patterns.length" class="sub-section">
          <strong>章节开头样本：</strong>
          <ul>
            <li v-for="(s, i) in profile.fingerprint.chapter_opening_patterns" :key="i">
              {{ s }}
            </li>
          </ul>
        </div>

        <div v-if="profile.fingerprint.chapter_ending_patterns.length" class="sub-section">
          <strong>章节结尾样本：</strong>
          <ul>
            <li v-for="(s, i) in profile.fingerprint.chapter_ending_patterns" :key="i">
              {{ s }}
            </li>
          </ul>
        </div>
      </div>

      <!-- LLM 风格指南 -->
      <div class="card">
        <h3>LLM 风格指南</h3>
        <div v-if="!llmGuideHtml" class="muted">暂无风格指南</div>
        <div v-else class="markdown" v-html="llmGuideHtml"></div>
      </div>

      <!-- 风格注入测试 -->
      <div class="card">
        <h3>风格注入测试</h3>
        <div class="muted" style="font-size:13px;margin-bottom:8px">
          在下方输入待风格化的文本，系统会将其与风格指南 header 一起返回（用于 Writer Agent prompt 注入）。
        </div>
        <textarea
          v-model="imitateInput"
          rows="5"
          placeholder="例如：她站在窗前，望着远方的山。"
          style="width:100%"
        ></textarea>
        <div class="row" style="margin-top:8px;gap:8px">
          <button class="btn btn-primary" :disabled="imitateBusy" @click="runImitate">
            {{ imitateBusy ? "注入中…" : "注入风格" }}
          </button>
        </div>
        <div v-if="imitateOutput" class="imitate-output">
          <strong>注入结果：</strong>
          <pre>{{ imitateOutput }}</pre>
        </div>
      </div>
    </template>

    <div v-else-if="!busy" class="card muted">
      该项目尚未运行风格分析。点击「开始分析」生成指纹与风格指南。
    </div>

    <div v-if="busy" class="muted" style="padding:16px">加载中…</div>
  </div>
</template>

<style scoped>
.grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}
.metric {
  background: var(--bg-soft, #f5f6f8);
  border-radius: 6px;
  padding: 10px 12px;
}
.metric-label {
  font-size: 13px;
  color: #666;
}
.metric-value {
  font-size: 22px;
  font-weight: 600;
  margin: 4px 0;
}
.metric-suffix {
  font-size: 12px;
  color: #888;
  margin-left: 4px;
  font-weight: 400;
}
.metric-desc {
  font-size: 12px;
  color: #888;
}
.sub-section {
  margin-top: 12px;
  font-size: 14px;
}
.sub-section ul {
  margin: 4px 0 0 16px;
  padding: 0;
}
.tag {
  display: inline-block;
  background: #e3f2fd;
  color: #1976d2;
  padding: 2px 8px;
  margin: 0 4px;
  border-radius: 10px;
  font-size: 12px;
}
.markdown {
  line-height: 1.6;
}
.markdown :deep(h1),
.markdown :deep(h2),
.markdown :deep(h3) {
  margin-top: 12px;
}
.markdown :deep(pre) {
  background: #f5f5f5;
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
}
.imitate-output {
  margin-top: 12px;
}
.imitate-output pre {
  background: #fafafa;
  border: 1px solid #eee;
  padding: 10px;
  border-radius: 4px;
  white-space: pre-wrap;
  word-wrap: break-word;
  max-height: 400px;
  overflow-y: auto;
}
</style>