# V1.1.3 task_create seeds

> **Status**: 准备就绪,待 orchestrator / 用户 / 工厂 dispatcher 按优先级分派。
> **Source**: BORROW-AUDIT.md §7 + V1.1.2 retro 候选
> **Schema**: 兼容 `scripts/task_create.py --skill-id <X> --context <seed.json>`

## 用法

```bash
# 单条创建
python scripts/task_create.py \
  --skill-id rules-json-v1.1.3 \
  --context seeds/v1.1.3/T01-rules-json-fields.json

# 批量创建(对每个 seed 跑一次)
for f in seeds/v1.1.3/T*.json; do
  python scripts/task_create.py --skill-id "$(basename "$f" .json)" \
                                --context "$f"
done
```

## 6 个候选任务 + 优先级

| ID | 任务 | 工厂类型 | 优先级 | 复杂度 | 预估耗时 |
|---|---|---|---|---|---|
| **T01** | rules.json 字段注入(verification.evidence_required 等) | special / rules_update | **P0**(security) | L2 | 2h |
| **T02** | SkillOpt trainer backend 与 borrowed-evals 平级并轨 | skillopt_train | P1 | L3 | 4h |
| **T03** | superpowers-evals 外部 tmux harness 集成 | integration | P1 | L3 | 8h |
| **T04** | V1.1.1 trainer backend benchmark(vs V1.1.2 借鉴后) | skillopt_train | P1 | L1 | 1h |
| **T05** | orchestrator 健康度表 + clarifier intake_state 平级状态总线 | refine / subagent_drift | P2 | L2 | 4h |
| **T06** | writing-plans 块大小约束(2-5 min)接入 task_create.py plan 字段 | refine / script | P2 | L1 | 1h |

## 选任务的原则(per superpowers PR template)

- **先 P0 一条**(T01):给 Tier A/C 加的纪律上 rules.json 锁,让证据门真正变成硬规则
- **再 P1 三条**(T02/T03/T04):让 trainer + evals 形成闭环,自我验证能跑
- **最后 P2 两条**(T05/T06):体验类 + shape-of-future 类,边际收益递减

## 创建前必跑

```bash
# 验证底层没回归
python scripts/check_all.py --root .                    # 期望 20/20
python test-runs/borrowed-discipline-evals/run.py       # 期望 19/19
git tag --list "v1.1*"                                  # 期望 v1.1.0 v1.1.2
```

## 创建后归档

每条任务完工后:

```bash
python scripts/task_archive.py --task-id evolve-YYYYMMDD-XXXXXX
```

## 注意

- 全部 seed 是 input,**不是** committed executions。orchestrator 决定是否真跑。
- Tier B skillsmith / clarifier 写新任务时,这些 seed 可直接喂进 `intake_clarify_pending` 状态做依据。
- pre_write_hook 对 subagent .md 锁定意味着 T05 的 subagent prompt 改动必须走 factory 通道(经 task_create.py 派 refine task)。
