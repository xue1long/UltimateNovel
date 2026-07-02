# Runbook: V1.1 Factory 子系统启用步骤

> **适用版本**:V1.1.0(factory-mounting 实施后)
> **触发场景**:首次部署 Factory 子系统,或 V1.0 升级到 V1.1 后启用 Factory
> **响应时效**:30 min 内完成
> **关联 ADR**:ADR-009 / ADR-010 / ADR-011 / ADR-012 + `docs/FACTORY-CONVENTION.md`

## 1. 现象

- 现有 V1.0 仓库已运行,用户希望启用 Factory 7 角色能力
- `python scripts/check_all.py` 显示 7/7 PASS(V1.0 状态)
- `bash scripts/deploy-claude-code.sh` 未启用 Factory

## 2. 前置检查(5 min)

```bash
# 1. 确认分支
git branch --show-current
# 期望:feat/v1.1-factory-mounting(若不在,先切换)

# 2. 确认 V1.0 7/7 PASS
python scripts/check_all.py --root .
# 期望:通过: 7 / 7

# 3. 确认 9 个 subagent prompt 存在
ls .claude/agents/skill-evolution-*.md
# 期望:9 个(monitor/analyzer/judge/executor/auditor/orchestrator + refine/fusion/workflow)

# 4. 确认 V1.0 快照已备份
ls .workspaces/skill-evolution/proactivity/v10_snapshots/
# 期望:state_machine.py.v10 + task_update.py.v10
```

## 3. 启用步骤(15 min)

### 3.1 创建 Factory 目录

```bash
python scripts/factory_paths.py ensure-dirs
```

预期输出:
```
OK: Factory 目录已就绪 (13 个)
```

会创建:
- `skill_repo/{raw,iterations,fused}/`(三级目录)
- `sandbox/` / `workflow_config/` / `evolution_log/`
- `knowledge/{skill_registry,vector_index,fulltext_index,fusion_candidates,workflow_patterns}/`

### 3.2 写集中路径配置

```bash
python scripts/factory_paths.py write-json
```

生成 `.workspaces/skill-evolution/factory_paths.json`(所有路径常量)。

### 3.3 (可选)初始化 Skill baseline

```bash
# 把已有 Skill 复制到 raw/
mkdir -p .workspaces/skill-evolution/skill_repo/raw/<skill_id>
cp <skill_source>.md .workspaces/skill-evolution/skill_repo/raw/<skill_id>/1.0.0.md
sha256sum .workspaces/skill-evolution/skill_repo/raw/<skill_id>/1.0.0.md \
  > .workspaces/skill-evolution/skill_repo/raw/<skill_id>/1.0.0.sha256
```

注意:**只有 warehouse Agent(orchestrator 兼)能写 raw/**,其他 Agent 写 raw/ 会被 `pre_write_hook.py` 阻断。

### 3.4 跑自检(必须 15/15 PASS)

```bash
python scripts/check_all.py --root .
```

预期:
```
通过: 15 / 15
✓ 全部通过
```

### 3.5 (可选)跑 V1.0 五个回归 case

```bash
# 5 个 V1.0 e2e case 必须仍 5/5 PASS
for case in test-runs/l1-smoke-test test-runs/l3-cross-skill-absorb \
            test-runs/pipelines-bug-fix test-runs/r3b-l4-refactor \
            test-runs/r3b-apply-sandbox; do
  echo "Running $case ..."
  (cd "$case" && python run.py 2>&1) || echo "FAIL: $case"
done
```

## 4. 回滚路径(若启用失败)

按 `docs/FACTORY-CONVENTION.md §11` 执行:

```bash
# 1. 恢复 V1.0 state_machine.py + task_update.py
cp .workspaces/skill-evolution/proactivity/v10_snapshots/state_machine.py.v10 scripts/state_machine.py
cp .workspaces/skill-evolution/proactivity/v10_snapshots/task_update.py.v10 scripts/task_update.py

# 2. 删除 V1.1 新增 subagent
rm -f .claude/agents/skill-evolution-refine.md
rm -f .claude/agents/skill-evolution-fusion.md
rm -f .claude/agents/skill-evolution-workflow.md

# 3. 还原 3 个扩写的 subagent(从 git 历史)
git checkout HEAD~1 -- .claude/agents/skill-evolution-orchestrator.md
git checkout HEAD~1 -- .claude/agents/skill-evolution-judge.md
git checkout HEAD~1 -- .claude/agents/skill-evolution-monitor.md

# 4. 还原 check_agents_consistency.py
git checkout HEAD~1 -- scripts/check_agents_consistency.py

# 5. 还原 check_all.py
git checkout HEAD~1 -- scripts/check_all.py

# 6. 删除 V1.1 新增 checker
rm -f scripts/check_refine_metadata.py scripts/check_fusion_metadata.py
rm -f scripts/check_workflow_json.py scripts/check_skill_repo_layout.py
rm -f scripts/check_evolution_log.py scripts/check_factory_paths.py
rm -f scripts/check_knowledge_base.py scripts/check_embedding_backend.py

# 7. 还原 pre_write_hook.py + 删除 factory_paths.py
git checkout HEAD~1 -- scripts/pre_write_hook.py
rm -f scripts/factory_paths.py

# 8. 验证 V1.0 7/7 PASS
python scripts/check_all.py --root .
```

## 5. 预防措施

- **V1.0 快照必备份**:任何修改 `state_machine.py` 前先 cp 到 `proactivity/v10_snapshots/`
- **增量灰度**:M1 完成后先跑 V1.0 5/5 回归,再进 M2
- **分阶段 commit**:每个 Milestone 一个 commit,方便回滚单 Milestone

## 6. 关联

- `docs/FACTORY-CONVENTION.md` · 全局约定
- `docs/architecture/adr/009-evolution-factory-mounting.md` · 挂载策略
- `docs/architecture/adr/010-factory-6-module-reuse.md` · 6 模块扩展
- `docs/architecture/adr/011-skill-repo-three-tier-layout.md` · 三级目录
- `docs/architecture/adr/012-knowledge-base-architecture.md` · 知识库