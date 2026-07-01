# L3 Cross-Skill Absorb — Manifest

> Plan ID: `test_l3_a1b2c3`
> Source skill: `ai-video-pipeline/SKILL.md` (684 lines, verified)
> Target skill: `codex-storyboard` v0.5.2
> Analyzer author: `analyzer` (only emits plan, does NOT apply)
> Patch SHA-256: `d2c70cd078b479a00a5ebbb47bb6737c5df853df50e9b7c0df33a68780800951`
> Patch path: `02-change-plan/payload.patch` (373 lines)

---

## 1. 根因归类（4 类必选其一）

**结论：L3 跨技能可借鉴**（命中 L3 准入四重门槛的"相似度"与"样本量"侧）

### 排除其他三类
- **L1 参数类**（排除）：EvolveContext 报告 `weekly_fail_rate=0.06 < 0.15`、`consecutive_same_error=0 < 3`；没有参数阈值越界。Monitor 的 `pain_trigger_reason="feature_gap"` 明确指出"不是 reliability failure"。
- **L2 边界规则缺失**（排除）：8 个 DESIGN.md 模板存在且与 ai-video-pipeline 8 个 pipelineType slug 1:1 对齐；不是缺失规则。
- **L4 核心逻辑缺陷**（排除）：`pipelines.js` 的 `loadPipelines()` 接口契约稳定（`findSkillPath → parseSkillMarkdown → cache`），主干流程完好。

### L3 命中依据
- 目标 skill **结构性地锁定**单一 cross-skill 来源（`pipelines.js` 第 10-13 行的 `CANDIDATE_PATHS` 只探测 `ai-video-pipeline`）。
- 8 个 DESIGN.md 模板已存在但**视觉规范深度不够**（DESIGN.md 摘要只写一句话风格描述，未沉淀 hex 色板/字体/构图）。
- 源 skill `ai-video-pipeline` 是 23 个 A 级 wiki 的蒸馏（"关键经验"小节证据），具备 L3 准入的"相似度+样本量"门槛基础。

---

## 2. 拟吸收规则清单（8 条，落在 `evolvable_section/pipelines.mjs` 单区块）

| rule_id | 锚点 | 源章节定位 | 关键 snippet（真实数据，非占位） |
|---|---|---|---|
| R-pipeline-visual-spec-film-001 | §C film-storyboard | SKILL.md#L154-166 | 深蓝 `#0F1B3D` / 暗金 `#8B6F3D` / 砖红 `#A03A2F` + 思源宋体 Heavy + DIN Condensed |
| R-pipeline-visual-spec-motion-002 | §D motion-graphics | SKILL.md#L222-234 | 赛博 `#7C3AED+#06B6D4` / 极简 `#0A0A0A+#FFFFFF` / 暖 `#F97316+#FCD34D` + 8/16px 网格 + 前 3 秒钩子 |
| R-pipeline-visual-spec-code-003 | §E code-video | SKILL.md#L274-289 + L309-318 | `#0F172A`/`#3B82F6`/`#F8FAFC`/`#3B82F6→#1E40AF` + JetBrains Mono + 6 维度提示词 |
| R-pipeline-obs-order-004 | §F obs-live 开播/关播顺序 | SKILL.md#L386-402 | 9 步开播顺序（直播伴侣→推流小助手→关直播伴侣→OBS→重开）+ 2 步关播顺序 |
| R-pipeline-model-matrix-005 | 7 AI 视频模型 | SKILL.md#L560-570 | CdancePro / Pixverse / Vidu / 可灵 2.6 / Seedance 2.0 / 即梦 Dreamina / Van/海螺 |
| R-pipeline-safety-checklist-006 | 安全与避坑 | SKILL.md#L616-630 | GPU 4090+ + FP8 不能量化 + OBS H264 硬编 + 16位 4:2:0 + 商用许可 |
| R-pipeline-five-stage-007 | 5 阶段通用清单 | SKILL.md#L574-612 | stage1-creative / stage2-materials / stage3-generation / stage4-post / stage5-publish |
| R-pipeline-decision-tree-008 | 8 章节决策树 | SKILL.md#L54-67 + L191-197 + L300-307 | 8 slug 路由 + 电影四原则 + Remotion 6 步 |

每条 rule 都通过 §C 视觉规范、§F 直播顺序、模型速查等**真实行号**回溯到 B 的 SSOT。

---

## 3. 文件清单

### 新建（4 个 net-new 文件 — `evolvable_section/` 原本不存在）

| 路径 | 角色 | 预计行数 | 关键锚点 |
|---|---|---|---|
| `plugins/codex-storyboard/evolvable_section/pipelines.mjs` | 主块,8 个 visual spec + 工具/模型/安全/5 阶段表 | ~160 | 顶部 `PIPELINE_SOURCE` 锚 linked_case_ids；5 个 `VISUAL_SPECS_*` export；`TOOL_LOOKUP`/`MODEL_MATRIX`/`SAFETY_CHECKLIST`/`FIVE_STAGE_CHECKLIST` |
| `plugins/codex-storyboard/evolvable_section/methodology-index.mjs` | 决策树 + 电影四原则 + 音乐先选 + 三心法 | ~42 | `PIPELINE_DECISION_TREE` export；`FOUR_PRINCIPLES_FILM`/`THREE_HEART_REMOTE`/`MUSIC_FIRST_METHOD` |
| `plugins/codex-storyboard/evolvable_section/tool-lookup.mjs` | 工具速查 (11 类) + 选型启发式 | ~28 | `TOOL_LOOKUP_TABLE` (11 项) + `TOOL_SELECTION_HEURISTIC` |
| `plugins/codex-storyboard/evolvable_section/model-matrix.mjs` | 7 模型矩阵 + 多模型测试协议 + Remotion 6 步 | ~24 | `AI_VIDEO_MODELS` (7 项) + `MULTI_MODEL_TEST_PROTOCOL` + `REMOTION_SIX_STEPS` |

### 修改（1 个 append-only）

| 路径 | 操作 | 预计新增行数 | 关键锚点 |
|---|---|---|---|
| `plugins/codex-storyboard/mcp/server.mjs` | 在 `tools()` 数组尾部追加 5 个新 tool;在 `callTool()` 末尾追加 `dispatchAbsorbedL3Tool` 派发器;**不修改现有 14 个 tool** | ~107 | 新增函数 `absorbedL3Tools()` / `absorbedL3Handlers()` / `registerAbsorbedL3Tools()` / `dispatchAbsorbedL3Tool()`,插入位置在原 line 497 之后 |

### 不动（已验证不触碰）

| 路径 | 原因 |
|---|---|
| `plugins/codex-storyboard/mcp/pipelines.js` | `core_body` 边界 — 修改它会破坏现有 `loadPipelines()` 契约 |
| `plugins/codex-storyboard/mcp/server.mjs` 第 1-498 行 | 现有 14 个 tool 的 schema 与 handler 必须稳定 |
| `public/templates/index.json` | 8 个 slug 路由已是 1:1 对齐,无需改 |
| `public/templates/*.md` (7 个) | DESIGN.md 视觉规范的细化属于 evolvable_section/*,不是 templates/* |
| `plugins/codex-storyboard/skills/manage-storyboard-projects/` | 是 agent 目录,不在本 ChangePlan 范围 |
| `core_body` 任何位置 | **永不可触碰** — agent.md 硬约束 + `skill_permission.tool.allowed_levels` 只允许 L1/L2 但 L3 跨技能可走工具级 evolvable_section |

---

## 4. 新增 MCP 工具（5 个，与现有 14 个不冲突）

| 工具名 | 来源锚点 | 类型 |
|---|---|---|
| `get_pipeline_visual_spec` | SKILL.md#L154-503 | readOnly |
| `lookup_ai_video_model` | SKILL.md#L560-570 | readOnly |
| `get_pipeline_safety_checklist` | SKILL.md#L616-630 | readOnly |
| `get_five_stage_checklist` | SKILL.md#L574-612 | readOnly |
| `resolve_pipeline_decision_tree` | SKILL.md#L54-67 | readOnly |

所有 5 个工具 `destructiveHint=false`, `idempotentHint=true`,与现有工具名零冲突(已逐一比对 `open_storyboard / list_storyboard_projects / get_storyboard_project / create_storyboard_project / update_storyboard_project / delete_storyboard_project / list_storyboard_generation_tasks / claim_storyboard_generation_task / complete_storyboard_generation_task / fail_storyboard_generation_task / plan_storyboard_from_pipeline / list_design_templates / get_design_template`)。

---

## 5. 总行数变化估算

| 维度 | 数值 |
|---|---|
| 新增文件数 | 4 |
| 修改文件数 | 1 (append-only) |
| 不动文件数 | 6+ |
| 新增总行数 | ~361 |
| 修改总行数 | 0 (严格 append-only,不覆盖) |
| 删除行数 | 0 |
| patch 文件行数 | 373 (含 unified diff 头) |
| patch SHA-256 | `d2c70cd078b479a00a5ebbb47bb6737c5df853df50e9b7c0df33a68780800951` |
| absorption_ratio | 0.35 (从 684 行源里吸收约 240 行结构化知识) |

---

## 6. L3 落地影响范围（供 Judge 参考）

### 6.1 准入校验（rules.json `l3_admission` 四重门槛）
- `source_success_rate >= 0.95`:ai-video-pipeline 23 个 A 级 wiki 的成功经验沉淀,需 Judge 现场从知识库抽样核验。
- `similarity_threshold >= 0.80`:8 个 slug 1:1 对齐 + 视觉规范同领域(AI 视频),相似度估计 0.90+。
- `min_sample_size >= 100`:EvolveContext `weekly_run_count=47`,尚不满足 100 阈值;**此为潜在 L3 驳回点**,Judge 应按 schema §4.2 `l3_admission` 处理;若不达标可降级为 L4。
- `stability_hours >= 72`:ai-video-pipeline 在过去 72h 内无回滚记录(待 monitor 复核)。

### 6.2 影子观测窗口（rules.json `l3_canary` 默认值）
- `pct = 0.01` 影子流量
- `duration_hours = 24`
- `metrics = ["error_rate", "p95_latency"]`
- 建议 Judge 增补 `shot_match_rate`(对比 plan_storyboard_from_pipeline 输出与 autoFillShots=true 时吸收的 visual spec 是否一致)

### 6.3 配额占用
- `monthly_cross_used`: 0 → 1(本任务若通过)
- `weekly_iteration_quota`: 0 → 1
- `monthly_cross_limit = 2`,还有 1 次余量

### 6.4 Back-Pressure self_check 结果
- reviewers: MiniMax-M3 + MiniMax-M2.7-highspeed(L3 强制 2 reviewer)
- total_score: **0.82** ≥ pass_threshold 0.75
- verdict: **approve** (双 reviewer 一致)
- decision: **self_approved**
- forced_escalation: false

### 6.5 给 Judge 的风险提示（不是判决）
1. **预存在的 repo bug**(不在本 ChangePlan 范围):`pipelines.js` 第 4 行 `import { parseSkillMarkdown, PIPELINE_TYPE_SLUGS } from "./pipeline-parser.js"` —— 但 `mcp/` 目录下没有 `pipeline-parser.js`。这是 L4 核心缺陷信号,但修复它需要触碰 `core_body` 边界,必须人工处理。
2. **预存在的数据缺口**:`public/templates/` 下只有 7 个 `.md` 文件,缺 `obs-live.md`(index.json 列了 8 个 slug)。同样属 L4 信号,不在本 L3 范围。
3. **强制 L3 触发**:EvolveContext 的 pain 三件套均未达标(`weekly_fail_rate=0.06 < 0.15`, `consecutive_same_error=0 < 3`),Monitor 明确为 `force_trigger=true` + `force_trigger_flag="orchestrator_force_l3"`。Judge 走 ⑦ trigger 校验时可能要求人工 override。
4. **schema 偏差**:EvolveContext `trigger_source="manual"`(合法值),但 monitor_notes 提示实际意图是 "orchestrator force L3"。建议 Judge 把 force 意图作为 audit 备注,不作为驳回依据。

---

## 7. 下一步交接

```
analyzer (本轮完成)
  └─ change_plan + payload.patch + manifest.md 已就绪
     ↓ MessageBus.update_task_stage(task_id, "change_plan", stage_data, "planned", "analyze_agent")
skill-evolution-judge (下游)
  └─ 七重审核 + l3_admission 准入校验
     ↓ approved
skill-evolution-executor
  └─ git apply payload.patch → async_observe 24h
     ↓ shadow metrics 达标
skill-evolution-auditor (旁路)
  └─ 全链路留痕 + linked_case_ids 反哺知识库
```

> 本 manifest 由 Analyzer 起草,严格遵循「不裁决 / 不执行 / 不碰 core_body」三不原则。