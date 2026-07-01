# R3b L4 Refactor — ChangePlan Manifest

- **task_id**: test_l3_a1b2c3
- **level**: L4 (core_logic_fix)
- **modify_path**: evolvable_section/
- **modify_action**: core_logic_fix
- **author**: analyzer
- **linked_failure**: task_l3_a1b2c3 rejected at l3_admission
- **patch SHA-256**: `sha256:d12754acdf6d2c5e68b035e3c77e8814877d4cedfcec8af5c147c8931ca2c36d`

## Files in this directory

| file | size (bytes) | lines | role |
|---|---|---|---|
| change-plan.json | - | - | L4 ChangePlan payload (per TASK-MESSAGE-SCHEMA.md §3 L4 fields) |
| payload.patch | 152 lines | 152 | Unified diff covering 4 changes |
| manifest.md | (this file) | - | File inventory + impact estimate |

## Rule list — 4 changes

### R-l4-fix-001 — pipelines.js 删除损坏 import

- **anchor**: `plugins/codex-storyboard/mcp/pipelines.js` line 4
- **source_ref**: Auditor report finding 4.2 (test_l3_a1b2c3)
- **change**: 删除 `import "./pipeline-parser.js"`（该文件不存在，模块加载即崩）
- **lines**: -1 / +1（注释行替换）
- **impact**: 修复 L4 加载失败，让 MCP server 可启动

### R-l4-fix-002 — pipelines.js 内联 8 章节解析

- **anchor**: `plugins/codex-storyboard/mcp/pipelines.js` inline (原 parseSkillMarkdown 调用点上方)
- **source_ref**: `ai-video-pipeline/SKILL.md#L54-67` (决策树) + §A-§H 锚点 L71/L109/L147/L215/L268/L348/L420/L483
- **change**: 内联 30 行最小可用解析器（regex 切 `^## §([A-H])` 锚点 + 8 slug 映射）
- **lines**: +30
- **impact**: 让 loadPipelines/getPipeline 在没有 ./pipeline-parser.js 时也能工作；保持 mcp server 公开 API 不变

### R-l4-add-003 — obs-live.md 模板补全

- **anchor**: `plugins/codex-storyboard/app/public/templates/obs-live.md` (header section)
- **source_ref**: `ai-video-pipeline/SKILL.md#L386-402` (OBS §F 开播 9 步 + 关播 2 步) + `L374-383` (OBS 关键参数表)
- **change**: prepend §F 内容（OBS 关键参数表 + 开播 9 步 + 关播 2 步）
- **lines**: +43 / -3（保留原"视觉规范"块，新增 §F 内容）
- **impact**: 让 index.json 的 obs-live slug 与 .md 内容自洽（数据完整性）
- **注**: 实际现场探测发现 app/templates 还缺 film-storyboard.md + motion-graphics.md —— 但本 ChangePlan 仅按 prompt 指明的 obs-live.md 范围交付

### R-l4-scaffold-004 — evolvable_section/ 4 个空骨架

- **anchor**: `plugins/codex-storyboard/evolvable_section/{pipelines.mjs, methodology-index.mjs, tool-lookup.mjs, model-matrix.mjs}`
- **source_ref**: L3 evolvable_section 落点预铺
- **change**: 新建 4 个文件（每个 8-13 行），骨架仅含 JSDoc + 占位实现
- **lines**: +41（净）
- **impact**: 为后续 L3 任务提供明确 modify_path 与文件级入口，零运行时副作用（空 Map / null 返回值不影响现有调用面）

## 总变更行数

| 类型 | 文件数 | 净行数 |
|---|---|---|
| 修改 | 2 (pipelines.js, obs-live.md) | +72 / -4 |
| 新建 | 5 (4 evolvable_section/*.mjs + payload.patch 自身) | +41 |
| **合计** | **2 modify + 5 new** | **+117** |

## Anchor 行号（最终 patch 落点）

| change | file | old_lines | new_lines |
|---|---|---|---|
| R-l4-fix-001 | pipelines.js | 4 (单行 import) | 4-6 (注释) |
| R-l4-fix-002 | pipelines.js | (新增 30 行) | 5-34 |
| R-l4-add-003 | obs-live.md | 1-3 (旧头) | 1-43 (新头) |
| R-l4-scaffold-004 | evolvable_section/pipelines.mjs | (新建) | 1-12 |
| R-l4-scaffold-004 | evolvable_section/methodology-index.mjs | (新建) | 1-13 |
| R-l4-scaffold-004 | evolvable_section/tool-lookup.mjs | (新建) | 1-8 |
| R-l4-scaffold-004 | evolvable_section/model-matrix.mjs | (新建) | 1-8 |

## 对未来 L3 任务的铺垫

1. **evolvable_section/pipelines.mjs** — L3 可直接接管 `loadPipeline(slug)` 函数体，从 SKILL.md §A-§H 解析完整方法论对象（覆盖 stages / generators / 阶段标签等字段），无需再走 mcp/pipelines.js
2. **evolvable_section/methodology-index.mjs** — L3 可在此扩展决策树（如增加条件分支：用户口播 → §A；带货 → §B），扩展为完整路由
3. **evolvable_section/tool-lookup.mjs** — L3 可填 11 类工具条目（花生 AI / Studio / 剪映 / Remotion / ComfyUI / OBS / Codex 等），用 Map key = tool name，value = {stage, skill}
4. **evolvable_section/model-matrix.mjs** — L3 可填 7+ 模型条目（即梦 / SD / Omini / NanoBanana / Pixverse / Vidu / 可灵 等），用 Map key = model name，value = {capability[]}
5. **mcp/pipelines.js 内联解析器** — L3 可整体替换为 `import { parseSkillMarkdown } from "../evolvable_section/pipelines.mjs"`，把核心逻辑迁出 mcp/

## 不在本 ChangePlan 范围的事项

- core_body/（L4 保护范围，不修改）
- film-storyboard.md / motion-graphics.md 模板补全（auditor 发现但未列入本 prompt 范围）
- 其他 audit finding（仅处理 finding 4.2 + obs-live 缺陷）