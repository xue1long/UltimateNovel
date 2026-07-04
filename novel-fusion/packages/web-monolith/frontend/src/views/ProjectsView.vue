<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { useProjectsStore } from "../stores/projects";

const store = useProjectsStore();
const router = useRouter();
const name = ref("");
const description = ref("");

onMounted(() => store.fetchAll());

async function submit() {
  if (!name.value.trim()) return;
  const p = await store.create(name.value, description.value);
  if (p) {
    name.value = "";
    description.value = "";
  }
}
</script>

<template>
  <div>
    <h2>Projects</h2>
    <div class="card">
      <h3>Create</h3>
      <div class="row">
        <input v-model="name" placeholder="Project name" />
        <input v-model="description" placeholder="Description" />
        <button class="btn btn-primary" @click="submit">Create</button>
      </div>
      <div v-if="store.error" class="error">{{ store.error }}</div>
    </div>
    <div class="card">
      <h3>All projects</h3>
      <div v-if="store.projects.length === 0" class="muted">No projects yet.</div>
      <div v-for="p in store.projects" :key="p.id" class="list-row">
        <div>
          <strong>{{ p.name }}</strong>
          <span class="muted"> · {{ p.id }}</span>
        </div>
        <button class="btn" @click="router.push(`/projects/${p.id}`)">Open</button>
      </div>
    </div>
  </div>
</template>