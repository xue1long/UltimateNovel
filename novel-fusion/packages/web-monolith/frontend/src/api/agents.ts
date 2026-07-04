import { api, type AgentInfo, type AgentInvokeResponse } from "./client";

export async function listAgents(): Promise<AgentInfo[]> {
  const r = await api.get<AgentInfo[]>("/agents");
  return r.data;
}

export async function invokeAgent(
  name: string,
  inputs: Record<string, unknown> = {},
  metadata: Record<string, unknown> = {},
): Promise<AgentInvokeResponse> {
  const r = await api.post<AgentInvokeResponse>(`/agents/${name}/invoke`, { inputs, metadata });
  return r.data;
}

export async function getAgentResult(name: string, taskId: string): Promise<AgentInvokeResponse> {
  const r = await api.get<AgentInvokeResponse>(`/agents/${name}/result/${taskId}`);
  return r.data;
}