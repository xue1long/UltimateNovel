# L4 Agent Pool — novel-fusion

L4 代理池：14 个 planned agents 的统一 registry + dispatch 框架。

## 拓扑（14 agents planned）

| Phase | Scope | Agents |
|---|---|---|
| **Phase 2** | Fusion-specific (3) | `SlopJudge`, `CanonGuard`, `ParallelProseCritic` |
| **Phase 4** | InkOS topology (10) | `Radar`, `Planner`, `Composer`, `Architect`, `Writer`, `Observer`, `Reflector`, `Normalizer`, `Auditor`, `Reviser` |
| **Phase 4** | Webnovel-specialized (1) | `ThemeAgent` (oh-story-claudecode 吸收) |

## Base framework（Phase 2 交付）

- `Agent` — abstract base class（`agent_id` + `async run(inputs) -> AgentResult`）
- `AgentResult` — frozen dataclass（`ok`, `output`, `elapsed_ms`, `error`, `metadata`）
- `agent_registry` — `dict[str, type[Agent]]`
- `register()` — decorator 注册
- `dispatch()` — 按 agent_id 分发 + 异常捕获

## 约定

- 所有 Agent 继承 `Agent`，禁止绕过 registry 直接调用
- 调度指令从 L3 workflow-engine 的 `orchestrator.AgentIntent` 发出
- 与父仓 skill-evolution-studio 的 MESSAGE-BUS 无直接依赖 — L4 层在 novel-fusion 内部闭环

## 快速开始

```bash
cd novel-fusion/packages/agent-pool
pip install -e ".[dev]"
PYTHONPATH=src python -m pytest tests/ -v
```
