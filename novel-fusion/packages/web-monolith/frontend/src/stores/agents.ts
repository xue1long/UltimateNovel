import { defineStore } from "pinia";
import { ref } from "vue";
import * as agentsApi from "../api/agents";
import type { AgentInfo, AgentInvokeResponse } from "../api/client";

export const useAgentsStore = defineStore("agents", () => {
  const agents = ref<AgentInfo[]>([]);
  const lastResult = ref<AgentInvokeResponse | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function fetchAll() {
    loading.value = true;
    error.value = null;
    try {
      agents.value = await agentsApi.listAgents();
    } catch (e) {
      error.value = (e as Error).message;
    } finally {
      loading.value = false;
    }
  }

  async function invoke(name: string, text: string): Promise<AgentInvokeResponse | null> {
    try {
      lastResult.value = await agentsApi.invokeAgent(name, { text });
      return lastResult.value;
    } catch (e) {
      error.value = (e as Error).message;
      return null;
    }
  }

  return { agents, lastResult, loading, error, fetchAll, invoke };
});