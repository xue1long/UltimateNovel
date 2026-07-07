<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  getBookAudit,
  getTokenUsage,
  type BookAudit,
  type TokenUsageStats,
} from "../api/analytics";

const props = defineProps<{ id: string }>();

const audit = ref<BookAudit | null>(null);
const tokens = ref<TokenUsageStats | null>(null);
const error = ref<string | null>(null);
const loading = ref(false);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const [a, t] = await Promise.all([
      getBookAudit(props.id),
      getTokenUsage(props.id),
    ]);
    audit.value = a;
    tokens.value = t;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

onMounted(load);

// -- pass-rate color helper ---------------------------------------------------
function passRateColor(rate: number): string {
  if (rate >= 0.7) return "#4caf50";
  if (rate >= 0.5) return "#ff9800";
  return "#f44336";
}

function verdictColor(v: string): string {
  if (v === "clean") return "#4caf50";
  if (v === "revise") return "#ff9800";
  return "#f44336";
}

// -- verdict count breakdown for the bar chart ------------------------------
const verdictBreakdown = computed(() => {
  if (!audit.value) return [] as { label: string; count: number; color: string }[];
  const rankings = audit.value.chapter_rankings;
  const counts = { clean: 0, revise: 0, block: 0 };
  for (const r of rankings) {
    if (r.verdict in counts) counts[r.verdict as keyof typeof counts] += 1;
  }
  return [
    { label: "通过", count: counts.clean, color: "#4caf50" },
    { label: "需修订", count: counts.revise, color: "#ff9800" },
    { label: "拦截", count: counts.block, color: "#f44336" },
  ];
});

// -- model-class totals for the pie/bar chart ------------------------------
const modelClassTotals = computed(() => {
  if (!tokens.value) return [] as { label: string; value: number }[];
  return Object.entries(tokens.value.per_model_class).map(([k, v]) => ({
    label: k,
    value: v,
  }));
});

// AIGC trend sparkline — text based, returns 6 rows of text chars.
const aigcSparkline = computed(() => {
  if (!audit.value || audit.value.aigc_trend.length === 0) return "";
  const points = audit.value.aigc_trend.map((p) => p.tic_count);
  const max = Math.max(1, ...points);
  const chars = ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█"];
  return points.map((v) => chars[Math.min(chars.length - 1, Math.floor((v / max) * (chars.length - 1)))]).join("");
});
</script>

<template>
  <div>
    <h2>分析仪表板 · {{ id }}
      <button class="btn" style="margin-left:8px" @click="load" :disabled="loading">
        {{ loading ? "加载中…" : "刷新" }}
      </button>
      <RouterLink :to="`/projects/${id}`" class="btn" style="margin-left:8px">返回项目</RouterLink>
    </h2>
    <div class="muted" style="margin-bottom:12px">书籍级审计 + Token 用量 — Task 5.5</div>

    <div v-if="error" class="error">{{ error }}</div>

    <!-- 合格率概览 -->
    <div v-if="audit" class="card">
      <h3>合格率概览</h3>
      <div class="row" style="gap:24px;align-items:flex-end;flex-wrap:wrap">
        <div>
          <div style="font-size:48px;font-weight:600;color:#111">
            {{ Math.round(audit.pass_rate * 100) }}<span style="font-size:24px;color:#666">%</span>
          </div>
          <div class="muted">合格率 = clean / 总章节 = {{ audit.pass_rate.toFixed(3) }}</div>
        </div>
        <div class="muted">
          章节总数 <strong>{{ audit.total_chapters }}</strong>
          · 已提交 <strong>{{ audit.committed_chapters }}</strong>
          · 平均修订 <strong>{{ audit.avg_revision_count.toFixed(2) }}</strong>
        </div>
      </div>

      <h4 style="margin-top:16px">裁定分布</h4>
      <div class="row" style="gap:12px;flex-wrap:wrap">
        <div
          v-for="v in verdictBreakdown"
          :key="v.label"
          style="flex:1;min-width:160px"
        >
          <div class="row" style="margin-bottom:4px;justify-content:space-between">
            <span>{{ v.label }}</span>
            <strong>{{ v.count }}</strong>
          </div>
          <div class="score-bar">
            <span
              :style="{
                width: audit.total_chapters
                  ? `${Math.round((v.count / audit.total_chapters) * 100)}%`
                  : '0%',
                background: v.color,
              }"
            ></span>
          </div>
        </div>
      </div>
    </div>

    <!-- 高频违规 Top 10 -->
    <div v-if="audit" class="card">
      <h3>高频违规 Top 10</h3>
      <div v-if="audit.top_violations.length === 0" class="muted">暂无违规记录</div>
      <div v-else>
        <div
          v-for="v in audit.top_violations"
          :key="v.rule_id"
          style="display:flex;align-items:center;gap:12px;margin-bottom:6px"
        >
          <span style="width:140px;font-size:13px">{{ v.rule_name }}</span>
          <div class="score-bar" style="flex:1">
            <span
              :style="{
                width: `${Math.min(100, Math.round((v.count / Math.max(...audit.top_violations.map(x => x.count))) * 100))}%`,
                background: v.severity === 'high' ? '#f44336' : v.severity === 'medium' ? '#ff9800' : '#4caf50',
              }"
            ></span>
          </div>
          <span style="width:80px;text-align:right;font-size:13px">{{ v.count }} 次</span>
          <span
            class="muted"
            style="width:60px;text-align:right;font-size:12px"
            :style="{ color: v.severity === 'high' ? '#f44336' : v.severity === 'medium' ? '#ff9800' : '#666' }"
          >
            {{ v.severity }}
          </span>
        </div>
      </div>

      <h4 style="margin-top:16px">出现率 &gt; 30% 的问题（高频问题）</h4>
      <div v-if="audit.high_frequency_issues.length === 0" class="muted">无高频问题</div>
      <ul v-else style="font-size:13px">
        <li v-for="h in audit.high_frequency_issues" :key="h.rule_id">
          <code>{{ h.rule_id }}</code>
          · {{ h.rule_name }}
          · 出现率 <strong>{{ Math.round(h.appearance_rate * 100) }}%</strong>
          · 命中 <strong>{{ h.count }}</strong> 次
        </li>
      </ul>
    </div>

    <!-- 章节质量排行 -->
    <div v-if="audit" class="card">
      <h3>章节质量排行（按综合分倒排）</h3>
      <div v-if="audit.chapter_rankings.length === 0" class="muted">暂无章节质量数据</div>
      <table v-else style="width:100%;border-collapse:collapse;font-size:13px">
        <thead>
          <tr style="border-bottom:1px solid #e5e7eb;text-align:left">
            <th style="padding:6px">章节</th>
            <th style="padding:6px">平均维度分</th>
            <th style="padding:6px">裁定</th>
            <th style="padding:6px">综合分</th>
            <th style="padding:6px">修订轮数</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in audit.chapter_rankings"
            :key="r.chapter_id"
            style="border-bottom:1px solid #f3f4f6"
          >
            <td style="padding:6px"><code>{{ r.chapter_id }}</code></td>
            <td style="padding:6px">
              <span :style="{ color: passRateColor(r.avg_score) }">{{ r.avg_score.toFixed(2) }}</span>
            </td>
            <td style="padding:6px">
              <span
                :style="{
                  display: 'inline-block',
                  padding: '2px 8px',
                  borderRadius: '4px',
                  color: '#fff',
                  background: verdictColor(r.verdict),
                  fontSize: '12px',
                }"
              >
                {{ r.verdict }}
              </span>
            </td>
            <td style="padding:6px">
              <div class="score-bar" style="width:100px">
                <span
                  :style="{
                    width: `${Math.round(r.score * 100)}%`,
                    background: verdictColor(r.verdict),
                  }"
                ></span>
              </div>
            </td>
            <td style="padding:6px">{{ r.revisions_used }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- AIGC 趋势 -->
    <div v-if="audit" class="card">
      <h3>AIGC 趋势（机械命中数）</h3>
      <div v-if="audit.aigc_trend.length === 0" class="muted">尚无 AIGC 检测历史</div>
      <div v-else>
        <div style="font-size:32px;letter-spacing:4px;font-family:monospace">{{ aigcSparkline }}</div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;margin-top:8px">
          <thead>
            <tr style="border-bottom:1px solid #e5e7eb;text-align:left">
              <th style="padding:6px">章节</th>
              <th style="padding:6px">机械命中</th>
              <th style="padding:6px">是否通过</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="p in audit.aigc_trend"
              :key="p.chapter_id"
              style="border-bottom:1px solid #f3f4f6"
            >
              <td style="padding:6px"><code>{{ p.chapter_id }}</code></td>
              <td style="padding:6px">{{ p.tic_count }}</td>
              <td style="padding:6px">
                <span
                  :style="{
                    color: p.pass ? '#4caf50' : '#f44336',
                    fontWeight: 600,
                  }"
                >
                  {{ p.pass ? "✓ 通过" : "✗ 未通过" }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Token 用量 -->
    <div v-if="tokens" class="card">
      <h3>Token 用量</h3>
      <div v-if="tokens.total_tokens_in === 0 && tokens.total_tokens_out === 0" class="muted">
        暂无 Token 用量记录（usage_log 未生成）
      </div>
      <div v-else>
        <div class="row" style="gap:24px;flex-wrap:wrap">
          <div>
            <div class="muted">总输入 Token</div>
            <div style="font-size:24px;font-weight:600">{{ tokens.total_tokens_in }}</div>
          </div>
          <div>
            <div class="muted">总输出 Token</div>
            <div style="font-size:24px;font-weight:600">{{ tokens.total_tokens_out }}</div>
          </div>
          <div>
            <div class="muted">总花费 (USD)</div>
            <div style="font-size:24px;font-weight:600;color:#2563eb">
              ${{ tokens.total_cost_usd.toFixed(4) }}
            </div>
          </div>
        </div>

        <h4 style="margin-top:16px">按模型分类</h4>
        <div v-if="modelClassTotals.length === 0" class="muted">无数据</div>
        <div v-else>
          <div
            v-for="m in modelClassTotals"
            :key="m.label"
            style="display:flex;align-items:center;gap:12px;margin-bottom:6px"
          >
            <span style="width:120px;font-size:13px">{{ m.label }}</span>
            <div class="score-bar" style="flex:1">
              <span
                :style="{
                  width: `${Math.min(100, Math.round((m.value / Math.max(...modelClassTotals.map(x => x.value))) * 100))}%`,
                  background: '#2563eb',
                }"
              ></span>
            </div>
            <span style="width:100px;text-align:right;font-size:13px">{{ m.value }} tokens</span>
          </div>
        </div>

        <h4 style="margin-top:16px">按提供商</h4>
        <div v-if="Object.keys(tokens.per_provider).length === 0" class="muted">无数据</div>
        <table v-else style="width:100%;border-collapse:collapse;font-size:13px">
          <thead>
            <tr style="border-bottom:1px solid #e5e7eb;text-align:left">
              <th style="padding:6px">提供商</th>
              <th style="padding:6px">输入</th>
              <th style="padding:6px">输出</th>
              <th style="padding:6px">花费</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(v, k) in tokens.per_provider"
              :key="k"
              style="border-bottom:1px solid #f3f4f6"
            >
              <td style="padding:6px"><code>{{ k }}</code></td>
              <td style="padding:6px">{{ v.in }}</td>
              <td style="padding:6px">{{ v.out }}</td>
              <td style="padding:6px">${{ Number(v.cost).toFixed(4) }}</td>
            </tr>
          </tbody>
        </table>

        <h4 style="margin-top:16px">按章节</h4>
        <div v-if="tokens.per_chapter.length === 0" class="muted">无数据</div>
        <table v-else style="width:100%;border-collapse:collapse;font-size:13px">
          <thead>
            <tr style="border-bottom:1px solid #e5e7eb;text-align:left">
              <th style="padding:6px">章节</th>
              <th style="padding:6px">输入 Token</th>
              <th style="padding:6px">输出 Token</th>
              <th style="padding:6px">花费</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="p in tokens.per_chapter"
              :key="p.chapter_id"
              style="border-bottom:1px solid #f3f4f6"
            >
              <td style="padding:6px"><code>{{ p.chapter_id }}</code></td>
              <td style="padding:6px">{{ p.tokens_in }}</td>
              <td style="padding:6px">{{ p.tokens_out }}</td>
              <td style="padding:6px">${{ Number(p.cost_usd).toFixed(4) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="!loading && !audit && !error" class="muted">暂无数据，请先创建章节并运行审查</div>
  </div>
</template>

<style scoped>
.card h4 {
  font-size: 14px;
  margin-bottom: 8px;
  color: #374151;
}
</style>