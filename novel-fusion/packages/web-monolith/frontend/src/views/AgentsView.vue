<script setup lang="ts">
import { onMounted, ref } from "vue";
import AgentCard from "../components/AgentCard.vue";
import { useAgentsStore } from "../stores/agents";

const store = useAgentsStore();
const text = ref("It was a dark and stormy night. The AI hummed softly in the corner.");
const perAgent = ref<Record<string, unknown>>({});

onMounted(() => store.fetchAll());

async function run(name: string) {
  const r = await store.invoke(name, text.value);
  if (r) perAgent.value = { ...perAgent.value, [name]: r };
}
</script>

<template>
  <div>
    <h2>L4 Agents</h2>
    <div class="card">
      <h3>Input</h3>
      <textarea v-model="text" rows="4" style="width: 100%"></textarea>
    </div>
    <div v-for="a in store.agents" :key="a.name" style="margin-bottom: 12px">
      <AgentCard :agent="a" :loading="store.loading" :result="perAgent[a.name]"
                 @invoke="run(a.name)" />
    </div>
  </div>
</template>