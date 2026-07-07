"""Centralised system prompts + user templates for the 14 L4 agents.

Task 4.1 — every agent's ``_run_with_llm`` path references a system
prompt and a user-prompt builder defined here.  The file is pure data
(no side-effects) so it can be imported from anywhere in the agent
pool without creating circular references.

Conventions:
* System prompts are in Chinese; they explicitly require JSON-only output
  (no markdown fences, no commentary).
* User-template builders live as functions so they can truncate the
  upstream ``inputs`` payload to a safe size before the LLM sees it
  (LLM context is precious).
* All builders accept ``dict`` and return ``str`` — never raise; bad
  inputs yield an empty string so the agent's ``_run_with_llm`` can
  fall back to the stub via the JSONDecodeError guard.
"""

from __future__ import annotations

import json
from typing import Any

# ---------------------------------------------------------------------------
# 1. Radar — 章节目录摘要
# ---------------------------------------------------------------------------

RADAR_SYSTEM_PROMPT = (
    "你是一位小说编辑，正在快速读懂一个新章节并向作者回报要点。\n"
    "你的输入是一段章节全文（可能含 Markdown 标题）。请严格按以下 JSON 输出：\n"
    "{\n"
    '  "summary": "≤200 字的一句话摘要",\n'
    '  "key_points": ["要点1", "要点2", "要点3"],\n'
    '  "word_count": 整数（按字符估算即可）\n'
    "}\n"
    "要求：\n"
    "1. 只输出上述 JSON，不要 markdown 围栏、不要解释。\n"
    "2. key_points 至多 5 条，按出现顺序排列。\n"
    "3. summary 不要重复 key_points 的字面表述。"
)


def radar_user_template(body: str, max_chars: int) -> str:
    snippet = (body or "")[:4000]
    return (
        f"## 章节全文（最多 4000 字，已截断）\n{snippet}\n\n"
        f"## 摘要字数上限\n{max_chars}\n\n"
        "请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 2. Planner — 大纲 → 章内场景节拍
# ---------------------------------------------------------------------------

PLANNER_SYSTEM_PROMPT = (
    "你是资深小说结构分析师，擅长把作者大纲拆解为逐幕场景计划。\n"
    "你将收到「作者意图」「当前焦点」和「7 个真相文件」三组输入；"
    "请把意图和焦点综合分析，输出一份 JSON，字段严格遵循以下 schema：\n"
    "{\n"
    '  "goal": "本章一句话目标",\n'
    '  "beats": [\n'
    "    {\n"
    '      "scene": "scene_XX",\n'
    '      "action": "本幕动作（具体事件）",\n'
    '      "character": "焦点角色名",\n'
    '      "est_words": 数字（50-20000 之间）,\n'
    '      "goal": "本幕叙事目标",\n'
    '      "conflict": "本幕冲突"\n'
    "    }\n"
    "  ],\n"
    '  "required_characters": ["角色A", "角色B"],\n'
    '  "required_items": ["物品A"],\n'
    '  "foreshadow_actions": ["open"/"advance"/"pay"/"defer"],\n'
    '  "tone": "warm"/"tense"/"somber"/"comedic"/"epic"/"introspective",\n'
    '  "pov_character": "POV 角色名（可空字符串）",\n'
    '  "constraints": ["约束1"]\n'
    "}\n"
    "要求：\n"
    "1. 只输出上述 JSON，不要 markdown 围栏、不要解释、不要多余字段。\n"
    "2. beats 至少 1 个，至多 6 个；每幕 est_words 总和尽量贴近 3000。\n"
    "3. required_characters / required_items / constraints 仅在确实必要时填写。\n"
    "4. 如果「作者意图」与「当前焦点」矛盾，以「当前焦点」为准。"
)


def planner_user_template(inputs: dict[str, Any]) -> str:
    chapter_id = inputs.get("chapter_id", "unknown")
    author_intent = (inputs.get("author_intent") or "").strip()
    current_focus = (inputs.get("current_focus") or "").strip()
    truth_files = inputs.get("truth_files") or {}

    parts: list[str] = [
        f"# 任务：为本章（{chapter_id}）生成 ChapterIntent JSON\n\n",
        "## 作者意图（长期）\n",
        author_intent or "（无）",
        "\n\n## 当前焦点（短期）\n",
        current_focus or "（无）",
        "\n\n## 真相文件摘要\n",
    ]
    summaries = truth_files if isinstance(truth_files, dict) else {}
    for name in (
        "current_state", "character_matrix", "emotional_arcs",
        "pending_hooks", "particle_ledger", "chapter_summaries",
    ):
        data = summaries.get(name)
        if not isinstance(data, dict):
            parts.append(f"- {name}: （未初始化）\n")
            continue
        blob = json.dumps(data, ensure_ascii=False, default=str)
        if len(blob) > 400:
            blob = blob[:400] + "..."
        parts.append(f"- {name}: {blob}\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 3. Composer — Plan → Scene-level 提示备注
# ---------------------------------------------------------------------------

COMPOSER_SYSTEM_PROMPT = (
    "你是场景组合者，擅长基于「章节计划 + 上下文 + 世界观」生成上游 Writer 用的提示备注。\n"
    "你将收到一份已经机器拼好的 ContextPackage JSON；你的任务是补充一份 "
    "\"notes\"（≤200 字），把这一章的关键风险点、最值得笔墨的地方、以及"
    "「不可逾越的设定红线」用一句话写在 chapter_trail 末尾。\n"
    "严格输出 JSON：{\"notes\": \"...\"}。\n"
    "不要重复已知信息；不要 markdown 围栏；不要解释。"
)


def composer_user_template(inputs: dict[str, Any]) -> str:
    intent = inputs.get("intent") or {}
    orchestrated = inputs.get("orchestrated_context") or inputs.get("base_context") or {}
    intent_blob = json.dumps(intent, ensure_ascii=False, default=str)
    ctx_blob = json.dumps(orchestrated, ensure_ascii=False, default=str)
    if len(intent_blob) > 1500:
        intent_blob = intent_blob[:1500] + "..."
    if len(ctx_blob) > 2000:
        ctx_blob = ctx_blob[:2000] + "..."
    return (
        "## Chapter Intent\n"
        + intent_blob
        + "\n\n## ContextPackage (机器已拼好)\n"
        + ctx_blob
        + "\n\n请仅输出 {\"notes\": \"...\"}。"
    )


# ---------------------------------------------------------------------------
# 4. Architect — Outline → 节奏分配
# ---------------------------------------------------------------------------

ARCHITECT_SYSTEM_PROMPT = (
    "你是节奏规划师，擅长把一份小说大纲切分为若干场景并预估每幕的字数。\n"
    "输入是一段大纲（可能含 Markdown H2 标题）。请输出 JSON：\n"
    "{\n"
    '  "pacing": [\n'
    "    {\n"
    '      "scene": "scene_XX",\n'
    '      "est_words": 数字,\n'
    '      "est_chars": 数字（=est_words * 2 的近似即可）\n'
    "    }\n"
    "  ],\n"
    '  "outline_md": "保留 H2 标题并拼接出来的 Markdown 大纲"\n'
    "}\n"
    "要求：\n"
    "1. pacing 与大纲里 H2 标题一一对应。\n"
    "2. est_words 总和应贴近 3000 字。\n"
    "3. outline_md 必须保留原标题文本。"
)


def architect_user_template(outline: str) -> str:
    return (
        "## 原始大纲\n" + (outline or "")[:6000] +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 5. Writer — 章节正文生成
# ---------------------------------------------------------------------------

WRITER_SYSTEM_PROMPT = (
    "你是一位长篇小说作家，擅长在指定风格与上下文约束下生成单章正文。\n"
    "约束：\n"
    "1. 输出纯 Markdown 文本，禁止代码块包裹。\n"
    "2. 长度遵循指定目标字数（±20% 偏差内）。\n"
    "3. 保持 POV 一致、信息边界不破、伏笔按计划推进。\n"
    "4. 杜绝 AI 痕迹：避免过多排比、套话、过渡词堆砌；禁止 "
    "「猛然」「突然」「不知为何」「It was a dark and stormy night」类套话。\n"
    "5. 只输出章节正文，不要加任何元说明、不要输出 JSON。\n"
    "\n"
    "风格参考（如提供）：\n"
    "{style_guide}\n"
    "\n"
    "上下文（如提供）：\n"
    "{context}\n"
)


def writer_user_template(inputs: dict[str, Any]) -> str:
    plan = inputs.get("plan", []) or []
    pacing = inputs.get("pacing", []) or []
    voice = inputs.get("voice", "default")
    style_guide = inputs.get("style_guide", "") or "（无）"
    context = inputs.get("context", "") or "（无）"

    plan_blob = json.dumps(plan, ensure_ascii=False, default=str)
    if len(plan_blob) > 1500:
        plan_blob = plan_blob[:1500] + "..."
    pacing_blob = json.dumps(pacing, ensure_ascii=False, default=str)
    if len(pacing_blob) > 800:
        pacing_blob = pacing_blob[:800] + "..."

    target_words = 3000
    if isinstance(pacing, list):
        total = sum(
            int(p.get("est_words", 0)) for p in pacing
            if isinstance(p, dict)
        )
        if total > 0:
            target_words = total

    return (
        f"## 目标字数\n{target_words}\n\n"
        f"## 文风\n{voice}\n\n"
        f"## 场景计划\n{plan_blob}\n\n"
        f"## 节奏表\n{pacing_blob}\n\n"
        "请按系统提示词要求生成章节正文。"
    )


# ---------------------------------------------------------------------------
# 6. Observer — 重复 / 循环检测
# ---------------------------------------------------------------------------

OBSERVER_SYSTEM_PROMPT = (
    "你是叙事节奏审计员，擅长从章节正文中找出重复短语、循环词组、句式复用。\n"
    "请基于章节全文，输出 JSON：\n"
    "{\n"
    '  "loops": [\n'
    "    {\"bigram\": [\"词1\", \"词2\"], \"count\": 整数, "
    '     "note": "≤30 字描述循环类型"}\n'
    "  ],\n"
    '  "repetition_score": 0.0-1.0 之间的浮点数（越高越重复）\n'
    "}\n"
    "要求：\n"
    "1. 只输出出现 ≥3 次的二元组。\n"
    "2. 至多 10 条 loops，按 count 降序。\n"
    "3. 不要 markdown 围栏、不要解释。"
)


def observer_user_template(body: str) -> str:
    snippet = (body or "")[:4000]
    return "## 章节全文\n" + snippet + "\n\n请按 schema 输出 JSON。"


# ---------------------------------------------------------------------------
# 7. Reflector — 语调 / 声音 / 意图
# ---------------------------------------------------------------------------

REFLECTOR_SYSTEM_PROMPT = (
    "你是文学编辑，正在评审一段章节的语调与声音一致性。\n"
    "请基于章节全文 + 一段「参考声音」输入，输出 JSON：\n"
    "{\n"
    '  "tone": "lyrical"/"balanced"/"dialogue-heavy"/"script-like"/"epic"/"introspective",\n'
    '  "voice_drift": 0.0-1.0 浮点（0=与参考完全一致，1=完全偏离）,\n'
    '  "suggestions": ["建议1", "建议2"]\n'
    "}\n"
    "要求：\n"
    "1. suggestions 至多 5 条，按重要性排序。\n"
    "2. 不要 markdown 围栏、不要解释。"
)


def reflector_user_template(body: str, voice_reference: str) -> str:
    body_snip = (body or "")[:3000]
    ref_snip = (voice_reference or "")[:1500]
    return (
        "## 章节正文（已截断）\n" + body_snip +
        "\n\n## 参考声音（已截断）\n" + (ref_snip or "（无）") +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 8. Normalizer — 格式清理
# ---------------------------------------------------------------------------

NORMALIZER_SYSTEM_PROMPT = (
    "你是文字排版编辑，擅长把章节正文整理为出版级格式。\n"
    "请基于章节原文，输出 JSON：\n"
    "{\n"
    '  "normalized": "清理后的全文",\n'
    '  "edits": 整数（执行的修改条数）,\n'
    '  "edit_summary": ["三连空格→单换行", "重复标点合并"]\n'
    "}\n"
    "要求：\n"
    "1. 不要更改章节内容字句，只调整格式（多余空白、连续标点、行尾空格）。\n"
    "2. normalized 字段里不要写任何 markdown 围栏。\n"
    "3. edit_summary 至多 10 条。"
)


def normalizer_user_template(body: str) -> str:
    snippet = (body or "")[:4000]
    return (
        "## 章节原文（已截断）\n" + snippet +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 9. Auditor — 元审查
# ---------------------------------------------------------------------------

AUDITOR_SYSTEM_PROMPT = (
    "你是元审查编辑，擅长从「整体结构 + 元数据」视角评估一章的可发布性。\n"
    "请基于章节全文 + 元数据，输出 JSON：\n"
    "{\n"
    '  "audit_report": {\n'
    '    "summary": "≤100 字总结",\n'
    '    "stats": {"char_count": 整数, "paragraph_count": 整数, '
    '"sentence_count": 整数, "avg_paragraph_chars": 浮点}\n'
    "  },\n"
    '  "concerns": ["问题1", "问题2"]\n'
    "}\n"
    "要求：\n"
    "1. stats 必须包含全部 4 个键。\n"
    "2. concerns 至多 6 条；没有问题时输出空数组。\n"
    "3. 不要 markdown 围栏、不要解释。"
)


def auditor_user_template(body: str, metadata: dict[str, Any]) -> str:
    body_snip = (body or "")[:3000]
    meta_blob = json.dumps(metadata or {}, ensure_ascii=False, default=str)[:600]
    return (
        "## 章节全文（已截断）\n" + body_snip +
        "\n\n## 元数据\n" + meta_blob +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 10. Reviser — 应用修订反馈
# ---------------------------------------------------------------------------

REVISER_SYSTEM_PROMPT = (
    "你是文学修改编辑。基于反馈意见对正文进行精准修改，保留原作者意图。\n"
    "反馈问题：\n"
    "{feedback}\n"
    "正文：\n"
    "{body}\n"
    "要求：\n"
    "1. 每次修改针对单条反馈。\n"
    "2. 严格输出 JSON：{{\"revised\": \"...\", \"changes\": [\"...\"]}}。\n"
    "3. revised 字段直接保存修改后的全文，不要包含任何元说明。\n"
    "4. changes 字段列出你做了哪些修改，每条 ≤40 字。"
)


def reviser_user_template(body: str, feedback: list[str]) -> str:
    fb = "\n".join(f"- {item}" for item in (feedback or [])) or "（无）"
    body_snip = (body or "")[:3000]
    return (
        "## 反馈\n" + fb +
        "\n\n## 章节正文（已截断）\n" + body_snip +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 11. SlopJudge — AI 痕迹二审
# ---------------------------------------------------------------------------

SLOP_JUDGE_SOFT_PROMPT = """你是一位资深小说编辑，正在评审下面的章节。请从 31 条 SOFT 规则角度
（例如：主题深度、情感层次、人物一致性、对话真实度、叙事节奏、伏笔铺垫、意象独创性、场景
感官密度、内心独白原创度、长句可读性、节奏起伏等）给出一致性评分。

章节全文：
\"\"\"{body}\"\"\"

请按以下格式严格输出（只输出 JSON，不要额外解释）：
{{
  "score": <float 0.0-1.0, 越高越像人手写>,
  "notes": [<可选的违规模板描述, 若无则空数组>]
}}
"""


# ---------------------------------------------------------------------------
# 12. CanonGuard — 设定一致性
# ---------------------------------------------------------------------------

CANON_GUARD_SYSTEM_PROMPT = (
    "你是设定一致性审核员。你的工作是检查一段章节正文是否违反已记录的「故事圣经」。\n"
    "你将收到 (a) 圣经摘要（角色列表 + 世界规则 + 时间线关键节点）和 (b) 章节正文。\n"
    "请输出 JSON：\n"
    "{\n"
    '  "violations": ["violation 1", "violation 2"],\n'
    '  "verdict": "clean"/"revise"/"block",\n'
    '  "rationale": "≤80 字总结"\n'
    "}\n"
    "要求：\n"
    "1. 角色名必须在圣经角色列表里；否则记为 \"unknown_character: 名字\"。\n"
    "2. 世界规则若被违反，记为 \"world_rule_violation: <规则名>\"。\n"
    "3. 时间线若倒序，记为 \"timeline_reversal: <事件名>\"。\n"
    "4. 没有违规时 verdict=clean。"
)


def canon_guard_user_template(chapter_text: str, bible: dict[str, Any]) -> str:
    bible_blob = json.dumps(bible or {}, ensure_ascii=False, default=str)[:1500]
    body_snip = (chapter_text or "")[:3000]
    return (
        "## 圣经摘要\n" + bible_blob +
        "\n\n## 章节正文（已截断）\n" + body_snip +
        "\n\n请按 schema 输出 JSON。"
    )


# ---------------------------------------------------------------------------
# 13. ParallelProseCritic — 三视角文笔评审
# ---------------------------------------------------------------------------

PARALLEL_PROSE_CRITIC_SYSTEM_PROMPT = (
    "你是资深文学评论员，需要从三个维度独立评审一章正文：\n"
    "  (1) prose       — 节奏、句式变化、行文流畅度\n"
    "  (2) redundancy  — 重复短语、克隆段落结构\n"
    "  (3) arc         — 叙事弧线是否推进、起承转合是否完整\n"
    "请输出 JSON：\n"
    "{\n"
    '  "prose": 0.0-1.0 之间的浮点（越高越好）,\n'
    '  "redundancy": 0.0-1.0 之间的浮点（越高越好；0=大量重复）,\n'
    '  "arc": 0.0-1.0 之间的浮点（越高越好）,\n'
    '  "comments": {"prose": "≤30 字备注", "redundancy": "≤30 字备注", '
    '"arc": "≤30 字备注"}\n'
    "}\n"
    "要求：\n"
    "1. 三个分数独立给分，不要平均。\n"
    "2. comments 各维度只写一句。\n"
    "3. 不要 markdown 围栏、不要解释。"
)


def parallel_prose_critic_user_template(chapter_text: str) -> str:
    snippet = (chapter_text or "")[:4000]
    return "## 章节全文（已截断）\n" + snippet + "\n\n请按 schema 输出 JSON。"


# ---------------------------------------------------------------------------
# 14. ThemeAgent — 热门趋势分析
# ---------------------------------------------------------------------------

THEME_AGENT_SYSTEM_PROMPT = (
    "你是网文市场分析师，擅长从一段「近期热榜标题」中归纳热门主题、钩子与套路。\n"
    "你将收到一份榜单（JSON 列表），每条形如 {\"title\": \"...\", \"tropes\": \"t1,t2\"}。\n"
    "请输出 JSON：\n"
    "{\n"
    '  "themes": ["高频主题 1", "高频主题 2"],\n'
    '  "hooks": ["钩子 1", "钩子 2"],\n'
    '  "tropes": ["套路 1", "套路 2"]\n'
    "}\n"
    "要求：\n"
    "1. themes ≤5、hooks ≤5、tropes ≤8。\n"
    "2. tropes 来自原榜单 tropes 字段的合并去重。\n"
    "3. 不要 markdown 围栏、不要解释。"
)


def theme_agent_user_template(toplist: list[dict[str, Any]], genre: str) -> str:
    blob = json.dumps(toplist or [], ensure_ascii=False, default=str)[:2000]
    return (
        f"## 题材\n{genre or 'urban'}\n\n"
        f"## 近期榜单（已截断）\n{blob}\n\n"
        "请按 schema 输出 JSON。"
    )


__all__ = [
    # Radar
    "RADAR_SYSTEM_PROMPT", "radar_user_template",
    # Planner
    "PLANNER_SYSTEM_PROMPT", "planner_user_template",
    # Composer
    "COMPOSER_SYSTEM_PROMPT", "composer_user_template",
    # Architect
    "ARCHITECT_SYSTEM_PROMPT", "architect_user_template",
    # Writer
    "WRITER_SYSTEM_PROMPT", "writer_user_template",
    # Observer
    "OBSERVER_SYSTEM_PROMPT", "observer_user_template",
    # Reflector
    "REFLECTOR_SYSTEM_PROMPT", "reflector_user_template",
    # Normalizer
    "NORMALIZER_SYSTEM_PROMPT", "normalizer_user_template",
    # Auditor
    "AUDITOR_SYSTEM_PROMPT", "auditor_user_template",
    # Reviser
    "REVISER_SYSTEM_PROMPT", "reviser_user_template",
    # SlopJudge
    "SLOP_JUDGE_SOFT_PROMPT",
    # CanonGuard
    "CANON_GUARD_SYSTEM_PROMPT", "canon_guard_user_template",
    # ParallelProseCritic
    "PARALLEL_PROSE_CRITIC_SYSTEM_PROMPT", "parallel_prose_critic_user_template",
    # ThemeAgent
    "THEME_AGENT_SYSTEM_PROMPT", "theme_agent_user_template",
]