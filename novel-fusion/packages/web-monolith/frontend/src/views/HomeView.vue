<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import { useProjectsStore } from "../stores/projects";
import { useAgentsStore } from "../stores/agents";

const health = ref<string>("checking...");
const projects = useProjectsStore();
const agents = useAgentsStore();

onMounted(async () => {
  await Promise.all([projects.fetchAll(), agents.fetchAll()]);
  try {
    const r = await api.get<{ status: string; version: string }>("/healthz");
    health.value = `${r.data.status} (${r.data.version})`;
  } catch {
    health.value = "down";
  }
});
</script>

<template>
  <div>
    <h2>Dashboard</h2>
    <div class="card">
      <strong>Backend:</strong>
      <span :class="health.startsWith('ok') ? 'success' : 'error'">{{ health }}</span>
    </div>
    <div class="card">
      <strong>Projects:</strong> {{ projects.projects.length }}
      <RouterLink to="/projects" class="btn">Manage</RouterLink>
    </div>
    <div class="card">
      <strong>Agents:</strong> {{ agents.agents.length }}
      <RouterLink to="/agents" class="btn">Invoke</RouterLink>
    </div>
  </div>
</template>