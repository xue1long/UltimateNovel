"""check_borrow_attribution.py — 校验借鉴段落必含 [source: obra/superpowers@<skill>]。

[source policy] Tier A/C 借鉴段(HARD-GATE / IRON-LAW / SUGGEST 强制段)落地
必须带 [source: obra/superpowers@<skill_name>] 标签,缺一即 FAIL。
扫描范围:.claude/agents/*.md + scripts/*.py 中含 superpowers 风格的关键词。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# superpowers 风格的强制门标记(借鉴段落必含)
SUPERPOWERS_GATE_PATTERNS = [
    (re.compile(r"IRON[\-_ ]?LAW", re.IGNORECASE), "Iron Law"),
    (re.compile(r"HARD[\-_ ]?GATE", re.IGNORECASE), "HARD-GATE"),
    (re.compile(r"<EXTREMELY[\-_ ]?IMPORTANT>", re.IGNORECASE), "EXTREMELY-IMPORTANT block"),
    (re.compile(r"RED[\-_ ]?GREEN[\-_ ]?REFACTOR", re.IGNORECASE), "TDD cycle"),
    (re.compile(r"Gate[\-_ ]?Function", re.IGNORECASE), "Gate Function"),
    (re.compile(r"Brainstorming", re.IGNORECASE), "brainstorming"),
    (re.compile(r"Systematic\s+Debugging", re.IGNORECASE), "systematic-debugging"),
    (re.compile(r"NO\s+(?:COMPLETION\s+)?CLAIMS\s+WITHOUT", re.IGNORECASE), "Iron Law phrase"),
]

# 必含的 attribution 标签格式
ATTR_PATTERN = re.compile(r"\[source:\s*obra/superpowers@[^\]\s]+\]", re.IGNORECASE)

# 扫描路径
SCAN_PATTERNS = [
    ".claude/agents/*.md",
    "scripts/*.py",
    "scripts/*.md",
]

# 排除自身文件 / fixtures / 测试
EXCLUDE_PATTERNS = [
    re.compile(r"check_borrow_attribution\.py$"),
    re.compile(r"__fixtures__"),
    re.compile(r"test-runs"),
]


def _scan_one(path: Path) -> list[str]:
    """单文件扫描:返回违规项 list

    Section 感知:若 `## <heading>` 或 `### <heading>` 段标题中已带
    attribution 标签,则同段(下一个 ## 之前)的所有 gate keyword
    视为已被覆盖。文件级全局标签也接受。
    """
    text = path.read_text(encoding="utf-8", errors="ignore")
    errors = []

    # 1. 找出文件级全局 attribution(若有,所有未指定 skill 的 gate 都被覆盖)
    has_global_attr = bool(re.search(
        r"\[source:\s*obra/superpowers(\b|@general|\])", text, re.IGNORECASE))

    # 2. 找出每个 section 的 attribution 索引位置
    #    用 ## / ### heading 做切分(简化:每个 ## 或 ### 都开新段)
    sections: list[tuple[int, str]] = []
    for m in re.finditer(r"^(#{1,4})\s+[^\n]+$", text, re.MULTILINE):
        sections.append((m.start(), m.group(0)))

    def find_attr_in_section(pos: int) -> bool:
        """pos 之后,该 section 结束之前,是否含 attribution?"""
        end = len(text)
        for s_pos, s_heading in sections:
            if s_pos > pos:
                end = s_pos
                break
        return bool(ATTR_PATTERN.search(text[pos:end]))

    # 3. 扫每个 gate pattern
    for pat, label in SUPERPOWERS_GATE_PATTERNS:
        for m in pat.finditer(text):
            line_no = text[: m.start()].count("\n") + 1
            in_section = find_attr_in_section(m.start())
            if in_section or has_global_attr:
                continue
            errors.append(
                f"{path}:{line_no}: 命中 [{label}] 但所在段缺"
                f" attribution 标签 [source: obra/superpowers@<skill>]"
            )
    return errors


def run(root: Path) -> int:
    files: list[Path] = []
    for sp in SCAN_PATTERNS:
        files.extend(root.glob(sp))
    # 排除
    filtered = []
    for p in files:
        if any(ep.search(str(p)) for ep in EXCLUDE_PATTERNS):
            continue
        filtered.append(p)

    if not filtered:
        print("⊘ borrow_attribution: 未发现 .claude/agents/*.md 或 scripts/*.{py,md};跳过")
        return 0

    failed = 0
    for p in sorted(filtered):
        errs = _scan_one(p)
        rel = p.relative_to(root)
        if errs:
            print(f"  ✗ {rel}:", file=sys.stderr)
            for e in errs:
                print(f"    - {e}", file=sys.stderr)
            failed += 1
        else:
            print(f"  ✓ {rel}")

    if failed:
        print(f"✗ borrow_attribution: {failed}/{len(filtered)} 文件含未标源的超能力段",
              file=sys.stderr)
        return 1
    print(f"✓ borrow_attribution: {len(filtered)}/{len(filtered)} 文件已标源")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 superpowers 借鉴段必含 attribution")
    parser.add_argument("--root", default=".", help="项目根路径")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"[ERR] --root 路径不存在: {root}", file=sys.stderr)
        return 2

    return run(root)


if __name__ == "__main__":
    sys.exit(main())
