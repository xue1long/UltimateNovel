# ADR-0027: novel-fusion V2.0.0 — Semver 1.0.0 Stable Release + Multi-Region S3 + CDN Failover Decision

> **Status**: APPROVED (V1.9 decision-circle 批准 on 2026-07-04)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (V2.0.0 lead) + subagent H (semver bump) + subagent I (multi-region S3 + CDN, deferred to V2.1)
> **前置**: ADR-0026 (V1.9 closeout §7 — production-ready, 562 pytest PASS + 25/25 manifests PASS + 27 acceptance gates PASS)
> **CHANGELOG anchor**: `[2.0.0-stable]` APPROVED line written on 2026-07-04 (task #68)
> **影响范围**:
> - `packages/*/pyproject.toml` × 15 — version bump 0.x.y-{frame,publish,cleanup,observability} → 1.0.0
> - `packages/*/src/*/__init__.py` × 15 (+ 7 memory submodule decls + 6 workflow-engine submodule decls) — `__version__` bumped in lockstep
> - `packages/*/fusion-manifest.json` × 14 (top-level) + 11 (per-agent under `agent-pool/agents/*/`) — `version` + `package.version` bumped in lockstep
> - `web-monolith/src/web_monolith/main.py` — `APP_VERSION` bumped
> - `novel-fusion/README.md` — stable-release badge added
> - `novel-fusion/packages/web-monolith/README.md` — version banner bumped
> - `novel-fusion/scripts/test_semver_bump.py` — new file (3 tests, V2.0 #30 acceptance gate)
> - `novel-fusion/docs/adr/0027-...md` — this file
> **升级类型**: MAJOR (semver 1.0.0 release — first stable per release line)
> **工期**: 1 session (subagent H: semver bump + ADR; subagent I: V2.1 deferred)
> **依赖**: V1.9 decision-circle 批准 (ADR-0026)

---

## 1. 背景

### 1.1 V1.x feature line 已结案(per ADR-0026 §1)

V1.0 → V1.9 共 5 个 release snapshot(V1.5 / V1.6 / V1.7 / V1.8 / V1.9),累计:

- **5 release snapshots** — V1.5(44 pytest + 7 fixtures)/ V1.6(89 + 11)/ V1.7(146 + 15)/ V1.8(380 + 22)/ V1.9(562 + 27 acceptance gates)
- **27 acceptance gates** 全部 PASS(每关一个独立可执行脚本,见 `packages/*/tests/` + `scripts/check_*.py`)
- **1 sub-package upgrade** — `llm-adapter` 在 V1.5 是 stub(0.1.0-frame),V1.7 Phase 1 W2 升级到 0.2.0(real impl),其余 14 个 package 0.x.y-* 形式继续演进
- **562 pytest PASS + 6 skipped**(baseline from V1.9 final)
- **25/25 fusion-manifest.json PASS**(14 top-level + 11 per-agent under `agent-pool/agents/*/`)
- **生产就绪** — Prometheus + Grafana + S3 + CloudFront + Ed25519 signed update channel 全部上线(ADR-0026 §3)

### 1.2 痛点:pre-1.0 命名的语义负载已饱和

V1.x 期间我们用 `0.x.y-{frame,publish,cleanup,observability,real,w7,...}` 作为版本后缀来标记"还在框架搭建阶段"。这套命名带来的 3 个问题:

1. **升级路径不清** — 用户看 `0.1.0a1` / `0.5.0-frame` / `0.2.0-real` 不知道哪个更成熟。`0.2.0` 反而是 0.5.0-frame 包的 pre-1.0 rc 阶段
2. **回滚指令噪点** — `pip install novel-fusion-web-monolith==0.6.0-frame` 让人误以为我们还在激进演进
3. **PEP 440 不友好** — `-frame` / `-publish` 后缀会让 `pip install novel-fusion>=1.0` 这种 min-version 比较出意外结果

### 1.3 为什么是 1.0.0 而不是 0.10.0(同行评议)

semver 第 8 项规则:**0.y.z 系列允许破坏性变更,1.0.0 标志 first stable**。V1.9 已经 production-ready(ADR-0026 §1:562 + 25 + 27 PASS),即使其中 `web-monolith` 是 0.1.0a1 — 那个 0.1.0a1 的 API contract 已经冻结(V1.7 加 Redis,V1.8 加 6 个 publishing event,V1.9 加 S3 + Ed25519),没有 compat-breaking intent。**1.0.0 是对这个 stable API surface 的正面承诺**,不只是版本号变化。

---

## 2. 决策

### 2.1 所有 package bump 到 1.0.0

15 个 package 的 `pyproject.toml.version`、`__init__.py.__version__`、`fusion-manifest.json.package.version` + top-level `fusion-manifest.json.version` 全部从各自的 pre-1.0 形式降到 `1.0.0`:

| Package | Pre-1.0 | Post-1.0.0 | Reason |
|---|---|---|---|
| `agent-pool` | 0.1.0a1 / 0.4.0 / 0.1.0 | **1.0.0** | Phase 2 framework + 11 agents shipped |
| `editor-docx` | 0.1.0a1 | **1.0.0** | Phase 3 W10 DOCX backend stable |
| `editor-markdown` | 0.1.0 | **1.0.0** | W11 stable |
| `editor-tiptap` | 0.1.0a1 | **1.0.0** | Phase 3 W10 Tiptap stable |
| `hooks` | 0.1.0a1 | **1.0.0** | 4-event hook registry stable |
| `llm-adapter` | 0.2.0 / 0.1.0-frame / 0.2.0(core) | **1.0.0** | V1.7 W2 real impl + V1.9 stable |
| `memory` | 0.1.0a1 / 0.1.0-frame / 0.2.0(7 files) | **1.0.0** | 5-tier unified memory stable |
| `observability` | 0.1.0a1 | **1.0.0** | 4-artifact writers stable |
| `publishing-cover-scheduler` | 0.1.0-frame / 0.2.0-real / 0.2.0(daily_commit) | **1.0.0** | V1.7 S4 W8 real |
| `publishing-epub-tts` | 0.2.0-w7 | **1.0.0** | V1.7 S3 W6-W7 (EPUB + Edge TTS + ElevenLabs) real |
| `publishing-latex` | 0.1.0-frame / 0.5.0-frame | **1.0.0** | Phase 5 W3-W5 (5 templates + multi-vol + BibTeX + index + E2E) |
| `quality-gate` | 0.1.0 | **1.0.0** | 8-dim gate + AI-tic 62-rule |
| `skill-pack` | 0.1.0a1 | **1.0.0** | Phase 4 W6 (MCP + Obsidian + 37 genres) |
| `web-monolith` | 0.1.0a1 / 0.1.0a2 | **1.0.0** | V1.7-V1.9 (REST + WS + Redis + S3 + Prom) |
| `workflow-engine` | 0.1.0a1 / 0.1.0-frame / 0.3.0(7 files) | **1.0.0** | 11-state + commit + persist + retry |
| `tauri-shell` (Rust) | 0.1.0-frame (manifest only) | **1.0.0** | V1.7 S1 desktop shell |

**总数**:15 package × 3 文件族(pyproject + `__init__.py` + fusion-manifest)= 45 个 `version` field 改动 + 11 per-agent fusion-manifest 的 version field 改动 + `web-monolith APP_VERSION` = **共 57 处版本字符串变更**(全部为下行 ≤ 0 → 1.0.0 的纯字符串操作,**没有 compat 变化**)。

### 2.2 锁步(Lockstep Bump)

3 处 `version` 字段 (`pyproject.toml.version` / `__init__.py.__version__` / `fusion-manifest.json.package.version`) 锁步修改。不同步 = 占卜失败 = 升级到 V2.0.0 后出现"我装的是 1.0.0 但 `__version__` 报 0.5.0-frame"的诡异 bug,这种 bug 是用户体验杀手。

**约束**:任何 package 后续 bump(1.0.0 → 1.1.0,或 1.0.0 → 2.0.0)必须同时改 3 处。**新增第 4 处 `version` 字段(比如新增 `pyproject.toml [project.license-version]`)** 必须 fail-fast 一个 evolver 报警,而不是悄悄脱节。

### 2.3 `tauri-shell` 的特殊处理

`tauri-shell` 是 Rust 项目,**没有** `pyproject.toml`,**没有** `__init__.py`。只有 `fusion-manifest.json`(融合层契约)。这次 bump 只动 `fusion-manifest.json`,不动 `Cargo.toml`(Cargo.toml 是 tauri 自己的版本,与我们 fusion surface 解耦)。

### 2.4 回滚路径(Rollback Path)

回滚 = pin 到旧版字符串:

```bash
# 1.0.0 用户回滚到 V1.9
pip install \
  novel-fusion-web-monolith==0.1.0a2 \
  novel-fusion-llm-adapter==0.2.0 \
  novel-fusion-quality-gate==0.1.0 \
  ...
# 或者更直接:
pip install "novel-fusion-web-monolith<1.0"
```

注意:**`novel-fusion-pyproject` 当时没有 1.0 release line 之前的目录**(parent package 是 fused umbrella,所以回滚 = 退回到 `novel-fusion-llm-adapter==0.2.0` + 14 sibling pins)。**回滚指令在 CHANGELOG `[2.0.0-stable]` 段的 rollback 注释里挂出**(per task #68)。

---

## 3. Multi-Region S3 + CDN Failover Decision (V2.1 推迟)

### 3.1 推迟(Defer)

V1.9(ADR-0026 §R-WEB-V19-001)已经把"S3 单 region + CloudFront origin shield"作为可行方案上线,**没有触发 multi-region**。**V2.0.0 release 不动 S3 / CloudFront 拓扑**。Multi-region failover 推到 **V2.1**(subagent I 的任务)。

### 3.2 为什么 V2.0 不做

| 决策因子 | V2.0 不做 | V2.1 做的理由 |
|---|---|---|
| **当前风险可接受** | R-WEB-V19-001 是 *low* probability × *medium* impact(ADR-0026 §R-WEB-V19-001) | Failover 是 *eventually* 需求,不是 blocker |
| **V1.9 已 de-risk** | `--update-source github` 仍然是 hard fallback,V1.8 加的 | Multi-region 一旦做错是 *major* change,需要在独立 snapshot 里 surgical 试验 |
| **变更不可逆** | S3 bucket 双 region 创建后,**first write** 是 cross-region replicate,改不回来 | 需要 V2.1 起一个独立 release branch + ADR-0028 |
| **operator tooling** | `scripts/release_publish.py` V1.9 single-region OK | V2.1 加多 region push 需要重写 |

### 3.3 V2.1 的范围(V2.0 暂不动 — 占位 ADR)

V2.1 承诺(具体实现见 V2.1 ADR):

1. **双 region active-passive** — primary `us-east-1`,failover `us-west-2`;CloudFront origin group 主备自动切换
2. **3-strikes circuit breaker** — V2.1 §5.x:R-WEB-V21-001(单 region 持续 503 ≥ 3 次则触发 fail-over,30s 冷却)
3. **`scripts/release_publish.py` 多 region push** — `release_publish.py` 默认两个 region 都写;`--primary-only` 保留
4. **Healthcheck endpoint** — V2.1 §6.x:`/healthz/multi-region` 返回 200 + 每 region latency + 每 region last success timestamp

V2.0 不实现以上 4 项。**V2.0 release tag 后,multi-region 改动进入 V2.1 sprint**。

---

## 4. Why Now — V2.0 的时机理由

### 4.1 5 个 release snapshots 已是 closure 节奏

V1.5 → V1.9 共 5 个版本,每个版本 closure 模式稳定(release snapshot + ADR + acceptance gate + productionise)。再死磕 V1.10 没意义 — **V1.x 系列已经达成"线上 production"目标**(per ADR-0026 §1),剩下来做 V2.0 = "正式承认 stable API"。V2.0.0 release 这个命名本身对用户是个 release tape:

> "V1.9 是 alpha 标签下的 production;V2.0.0 是 production 标签下的 stable"

### 4.2 27 acceptance gates 是 V2.0 之前 gate 的范式

每个 gate = 1 个独立 `scripts/check_*.py`,可在 CI 单独跑、不依赖人工判断。V2.0 的 #30 新 gate = `scripts/test_semver_bump.py`(见 §5)。**所有 27 + 1 = 28 gates 一齐跑 = V2.0 的 acceptance day**,而 acceptance day 当天 28/28 PASS,才发 V2.0.0 tag。

### 4.3 `novel-fusion` 框架现在有 1 个 example directory 用户

`novel-fusion` 已被 monolithic consumer(写作平台 PoC)pin 到 0.6.0-frame。**1 个 internal user + 14 sibling packages + 25/25 manifests** 的相乘效应:1 处 version 漏改 = 1 次 reinstall + 14 sibling 用户的 confusion。**一回 1.0.0 同步 lockstep bump 比 14 次渐进 bump 风险低**,且 1.0.0 是用户 mental model 的"reset point"。

### 4.4 llm-adapter 0.2.0 是 outlier

`llm-adapter` 在 V1.5 stub → V1.7 W2 real 的过程把版本从 `0.1.0-frame` 推到 `0.2.0`,但 `0.2.0` 仍然是 pre-1.0 区间。**这是历史的"用 0.x 标记 phase milestone"副作用 — 现在全部统一到 1.0.0,llm-adapter 0.2.0 不再是 outlier**。

---

## 5. Acceptance Gate — V2.0 #30 `semver_1_0_0_bump`

`scripts/test_semver_bump.py` 新增在 `scripts/`,被 `scripts/check_all.py` 自动 dispatch(根目录 path)。3 个 test cases 全部 PASS = V2.0 #30 gate PASS。

### 5.1 test 1 — `test_all_packages_at_version_1_0_0`

```python
def test_all_packages_at_version_1_0_0():
    """Every pyproject.toml must declare version = '1.0.0'."""
    packages = glob.glob("packages/*/pyproject.toml")
    bad = []
    for path in packages:
        m = re.search(r'^version\s*=\s*"([^"]+)"', open(path, encoding='utf-8').read(), re.MULTILINE)
        if not m or m.group(1) != "1.0.0":
            bad.append((path, m.group(1) if m else "MISSING"))
    assert not bad, f"Packages not at 1.0.0: {bad}"
```

### 5.2 test 2 — `test_no_pre_release_suffix_remains`

```python
def test_no_pre_release_suffix_remains():
    """No -frame / -publish / -cleanup / -observability suffix anywhere in pyproject.toml."""
    packages = glob.glob("packages/*/pyproject.toml")
    for path in packages:
        content = open(path, encoding='utf-8').read()
        assert "-frame" not in content, f"{path} still has '-frame' suffix"
        assert "-publish" not in content, f"{path} still has '-publish' suffix"
        assert "-cleanup" not in content, f"{path} still has '-cleanup' suffix"
        assert "-observability" not in content, f"{path} still has '-observability' suffix"
```

### 5.3 test 3 — `test_fusion_manifest_version_consistent`

```python
def test_fusion_manifest_version_consistent():
    """Every fusion-manifest.json's package.version + top-level version must be 1.0.0."""
    manifests = glob.glob("packages/**/fusion-manifest.json", recursive=True)
    bad = []
    for path in manifests:
        data = json.load(open(path, encoding='utf-8'))
        if data.get("version") != "1.0.0":
            bad.append((path, "top", data.get("version")))
        if "package" in data and data["package"].get("version") != "1.0.0":
            bad.append((path, "package", data["package"].get("version")))
    assert not bad, f"Fusion-manifests not at 1.0.0: {bad}"
```

### 5.4 gate 注册

```python
# scripts/check_all.py
CHECKER_MODULES += ["test_semver_bump"]
```

`scripts/__fixtures__/web-monolith/` 自动吸入(测试发现 path 已包含 `**/*` glob)。

---

## 6. 升级类型 / 回滚 / 依赖

### 6.1 Upgrade Type

**MAJOR** in semver terms — but **NOT a breaking change in API terms**:

- API surface: 与 V1.9 一致(`--update-source` / `create_app()` / `Evaluator` / `JSONState` / `WorkflowEngine` / `BaseProvider` 全部签名不变)
- Wire protocol: 与 V1.9 一致(`ProgressEvent` 4 V1.7 + 6 V1.8 publishing kinds 不变;manifest signature 仍是 Ed25519;WS message 仍 Pydantic v2)
- DB schema: 与 V1.9 一致(没有 DB)
- 网络端口: 与 V1.9 一致(SSH / REST / WS)

**1.0.0 只变更的是 14 个 sibling packages 的 version 字符串 + 1 个 umbrella manifest** — 严格说这是 nominal bump,但 PEP 440 把 0.x.y → 1.0.0 标成 MAJOR(symbolic)。

### 6.2 依赖

**No new deps**. V2.0.0 不引入任何新的 PyPI / crates.io / OS dep。`pyproject.toml.dependencies` 数组逐行 no diff。

### 6.3 Backward Compatibility

**100% backward-compatible at API level**:

```bash
# V1.9 用户升级到 V2.0.0
pip install --upgrade novel-fusion-*
# 等价操作 — 同一个 import path,同一个 export 符号,version string bump.
```

**theoretical breaking change**:`pip install "novel-fusion>=1.0,<2.0"` 现在会 reject V1.x 用户从 V0.x 升级上来 — 这是 *intended*,不是 bug(0.x 系列是 framework,1.x 是 stable)。

---

## 7. 验证 / Acceptance Day Checklist

V2.0.0 release tag 当天必须全 PASS:

- [ ] `python scripts/check_all.py --root .` → **16/16 PASS**(15 existing + #30 `semver_1_0_0_bump` 新增)
- [ ] `pytest novel-fusion/packages/**/tests/**` → **562 baseline + 3 new = 565 PASS**
- [ ] `python -c "import novel_fusion; ..."` 跨 15 packages 全部 importable + `__version__ == "1.0.0"`
- [ ] `python scripts/check_conventions.py` → 一致性
- [ ] `scripts/release_publish.py --check-only` → V2.0 manifest 在 S3 上签名 + SHA256 OK(只 dry-run,不 push 到 release channel)
- [ ] CHANGELOG `[2.0.0-stable]` 段包含 14 包 old→new table + rollback 命令

---

## 8. ADR Closeout — V2.0.0-final

V2.0.0 release 后,**本 ADR 进入 archived 状态**,继承 ADR-0028(V2.1 multi-region)的 input。所有 V2.x 后续 ADR 引用 `0027-v20-semver-bump-and-multiregion.md`。

V2.0.0 release 路径:
1. subagent H(semver bump):§1-§7,本 ADR
2. subagent I(multi-region):**§3 推迟 → V2.1 ADR-0028**
3. V2.0 closeout:ADR-0027 ACCEPTED + tag `novel-fusion-v2.0.0` 推上 V2.0-20260704 snapshot

V2.0 closeout = ADR-0027 status → **ACCEPTED** + 14/15 package version pinned to 1.0.0 + 28/28 acceptance gate + V2.0 release tag。
