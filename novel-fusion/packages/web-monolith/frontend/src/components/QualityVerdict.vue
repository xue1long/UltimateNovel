<script setup lang="ts">
import type { QualityVerdict } from "../api/client";

defineProps<{ verdict: QualityVerdict }>();
</script>

<template>
  <div class="card">
    <h3>Verdict: <span :class="verdict.verdict === 'clean' ? 'success' : 'error'">{{ verdict.verdict }}</span></h3>
    <div class="muted">Chapter: {{ verdict.chapter_id }} · Revisions: {{ verdict.revisions_used }}</div>
    <h4>Scores</h4>
    <div v-for="(score, dim) in verdict.per_dimension_scores" :key="dim" style="margin-bottom:8px">
      <div class="row">
        <span style="width:160px">{{ dim }}</span>
        <div class="score-bar" style="flex:1">
          <span :style="{ width: `${Math.round(Number(score) * 100)}%` }"></span>
        </div>
        <span style="width:60px;text-align:right">{{ Number(score).toFixed(2) }}</span>
      </div>
    </div>
    <h4>AI-tic violations</h4>
    <div v-if="verdict.ai_tic_violations.length === 0" class="muted">none</div>
    <ul>
      <li v-for="(v, i) in verdict.ai_tic_violations" :key="i">
        <code>{{ JSON.stringify(v) }}</code>
      </li>
    </ul>
  </div>
</template>