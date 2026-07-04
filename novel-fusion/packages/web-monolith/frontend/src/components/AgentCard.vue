<script setup lang="ts">
import type { AgentInfo, AgentInvokeResponse } from "../api/client";

defineProps<{
  agent: AgentInfo;
  loading?: boolean;
  result?: AgentInvokeResponse | Record<string, unknown>;
}>();
defineEmits<{ (e: "invoke"): void }>();
</script>

<template>
  <div class="card">
    <div class="row" style="justify-content: space-between">
      <div>
        <strong>{{ agent.name }}</strong>
        <div class="muted">{{ agent.description }}</div>
      </div>
      <button class="btn btn-primary" :disabled="loading" @click="$emit('invoke')">
        {{ loading ? "Running…" : "Invoke" }}
      </button>
    </div>
    <pre v-if="result" style="background:#f3f4f6;padding:8px;border-radius:4px;overflow-x:auto;font-size:12px">{{ JSON.stringify(result, null, 2) }}</pre>
  </div>
</template>