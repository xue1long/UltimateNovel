---
type: community
cohesion: 0.05
members: 50
---

# Factory Paths Checker

**Cohesion:** 0.05 - loosely connected
**Members:** 50 nodes

## Members
- [[Path_8]] - code
- [[Path_11]] - code
- [[_sha256_of()]] - code - scripts/check_skill_repo_layout.py
- [[check_factory_paths.py]] - code - scripts/check_factory_paths.py
- [[check_factory_paths.py — 校验 .workspacesfactory_paths.json 配置合法性。  V1.1 新增(详见 AD]] - rationale - scripts/check_factory_paths.py
- [[check_knowledge_base.py]] - code - scripts/check_knowledge_base.py
- [[check_knowledge_base.py — 校验知识库 4 层一致性(详见 ADR-012)。  校验   - knowledge{skill_re]] - rationale - scripts/check_knowledge_base.py
- [[check_skill_repo_layout.py]] - code - scripts/check_skill_repo_layout.py
- [[check_skill_repo_layout.py — 校验 skill_repo 三级目录布局。  V1.1 新增(详见 ADR-011)  校]] - rationale - scripts/check_skill_repo_layout.py
- [[ensure_factory_dirs()]] - code - scripts/factory_paths.py
- [[factory_paths.py]] - code - scripts/factory_paths.py
- [[factory_paths.py - Factory 子系统路径常量集中管理。  V1.1 引入(详见 ADR-011 skill_repo 三级目录 +]] - rationale - scripts/factory_paths.py
- [[get_evolution_log_path()]] - code - scripts/factory_paths.py
- [[get_evolution_log_path_for_track()]] - code - scripts/factory_paths.py
- [[get_sandbox_path()]] - code - scripts/factory_paths.py
- [[get_skill_registry_path()]] - code - scripts/factory_paths.py
- [[get_skill_repo_path()]] - code - scripts/factory_paths.py
- [[get_vector_index_path()]] - code - scripts/factory_paths.py
- [[get_workflow_path()]] - code - scripts/factory_paths.py
- [[main()_10]] - code - scripts/check_factory_paths.py
- [[main()_13]] - code - scripts/check_knowledge_base.py
- [[main()_16]] - code - scripts/check_skill_repo_layout.py
- [[main()_20]] - code - scripts/factory_paths.py
- [[main()_23]] - code - scripts/migrate_evolution_log_v11.py
- [[migrate_evolution_log_v11.py]] - code - scripts/migrate_evolution_log_v11.py
- [[migrate_evolution_log_v11.py — legacy .jsonl → .thought.jsonl 迁移  幂等;--dry-r]] - rationale - scripts/migrate_evolution_log_v11.py
- [[validate_deprecated_layer()]] - code - scripts/check_skill_repo_layout.py
- [[validate_factory_paths_json()]] - code - scripts/check_factory_paths.py
- [[validate_fulltext_index()]] - code - scripts/check_knowledge_base.py
- [[validate_fused_layer()]] - code - scripts/check_skill_repo_layout.py
- [[validate_graph_cache()]] - code - scripts/check_knowledge_base.py
- [[validate_iterations_layer()]] - code - scripts/check_skill_repo_layout.py
- [[validate_raw_layer()]] - code - scripts/check_skill_repo_layout.py
- [[validate_skill_registry()]] - code - scripts/check_knowledge_base.py
- [[validate_vector_index_consistency()]] - code - scripts/check_knowledge_base.py
- [[write_factory_paths_json()]] - code - scripts/factory_paths.py
- [[创建所有 Factory 目录(含 gitignored 的 V1.1 新增目录)。      幂等已存在的目录不会抛异常。     部署脚本与 smo]] - rationale - scripts/factory_paths.py
- [[把 FACTORY_PATHS 序列化为 JSON,方便外部读取(部署脚本文档生成)。      默认写到 .workspacesskill-evolu]] - rationale - scripts/factory_paths.py
- [[新助手按 track 生成 evolution_log 路径。track ∈ {fault, thought}]] - rationale - scripts/factory_paths.py
- [[校验 _deprecatediddate_seq 完整性(OPT-7)。]] - rationale - scripts/check_skill_repo_layout.py
- [[校验 fulltext_indexinverted.json 合法性。]] - rationale - scripts/check_knowledge_base.py
- [[校验 graph-cachegraph.json 合法性。]] - rationale - scripts/check_knowledge_base.py
- [[校验 skill_registry.json 字段完整性。]] - rationale - scripts/check_knowledge_base.py
- [[校验 vector_indexid.vec 与 skill_registry 一致。]] - rationale - scripts/check_knowledge_base.py
- [[生成 evolution_logYYYY-MM-DD.jsonl 路径(V1.0 单轨,已 deprecate)。      date_str 不传则]] - rationale - scripts/factory_paths.py
- [[生成 knowledgeskill_registryskill_id.json 路径。]] - rationale - scripts/factory_paths.py
- [[生成 knowledgevector_indexskill_id.vec 路径。]] - rationale - scripts/factory_paths.py
- [[生成 sandboxtask_id 路径。]] - rationale - scripts/factory_paths.py
- [[生成 skill_repolevelskill_id... 路径(不创建,只返回)。      Args         skill_id]] - rationale - scripts/factory_paths.py
- [[生成 workflow_configworkflow_id 路径。]] - rationale - scripts/factory_paths.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Factory_Paths_Checker
SORT file.name ASC
```

## Connections to other communities
- 3 edges to [[_COMMUNITY_Auto Archive Subsystem]]
- 1 edge to [[_COMMUNITY_Evolution Log Integrity]]
- 1 edge to [[_COMMUNITY_Message Bus CLI]]
- 1 edge to [[_COMMUNITY_Quota & Concurrency Limits]]

## Top bridge nodes
- [[factory_paths.py]] - degree 21, connects to 4 communities