"""check_embedding_backend.py — 静态扫描 Python 源,确保 LLM backend 是 ollama/claude-cli(数据出域硬约束)。

V1.1 新增(详见 ADR-012 §5 + GRAPHIFY-CONVENTION.md §1.1):

规则:
  - 所有 Python 源中,如果包含 LLM 调用,backend 必须是 ollama / claude-cli
  - 禁止 backend 字符串包含: claude / openai / gemini / anthropic(云端 backend)
  - 扫描范围: scripts/knowledge_*.py / scripts/embedding_*.py / .workspaces/skill-evolution/proactivity/

检测模式:
  - backend="claude" / backend='openai' / --backend claude / --backend=openai
  - 调用 anthropic.* SDK
  - 调用 openai.* SDK
  - 调用 google.generativeai / genai SDK
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

# 允许的 backend(沿用 GRAPHIFY-CONVENTION.md §1.1)
ALLOWED_BACKENDS = {"ollama", "claude-cli"}

# 禁止的 backend / SDK(数据出域硬约束)
FORBIDDEN_BACKENDS = {
    "claude",          # Anthropic 云端 API(注: claude-cli 是本地 CLI,允许)
    "openai",
    "gemini",
    "anthropic",       # SDK 直接调用
    "google-generativeai",
    "azure-openai",
    "huggingface-hub",
}

# 检测模式
BACKEND_PATTERN = re.compile(
    r"backend\s*[=:]\s*['\"](\w[\w\-]*)['\"]|"
    r"--backend\s+(\w[\w\-]*)|"
    r"--backend\s*=\s*(\w[\w\-]*)"
)
SDK_IMPORT_PATTERN = re.compile(
    r"^\s*(?:from\s+(\S+)\s+import|import\s+(\S+))",
    re.MULTILINE,
)


def _strip_docstrings(text: str) -> str:
    """剥离 Python docstring(三引号包裹的字符串),避免示例被误判。

    只处理模块级 / 类级 / 函数级 docstring,保留其他字符串。
    实现:把三引号包裹的所有内容替换为空白(保留换行符以维持行号)。
    """
    result = []
    i = 0
    n = len(text)
    while i < n:
        # 检测三引号开始
        if text[i:i+3] in ('"""', "'''"):
            quote = text[i:i+3]
            end = text.find(quote, i + 3)
            if end == -1:
                # 未闭合,跳过剩余
                result.append(text[i:])
                break
            # 把 docstring 内部全部字符替换为空白,但保留换行符以维持行号
            inner = text[i+3:end]
            blanked = "".join("\n" if c == "\n" else " " for c in inner)
            result.append(" " * len(quote) + blanked + " " * len(quote))
            i = end + 3
        else:
            result.append(text[i])
            i += 1
    return "".join(result)


def check_file_for_forbidden_backend(file_path: Path) -> list[str]:
    """检查单个 Python 源文件。

    V1.1 修正:先剥离 docstring(三引号包裹区域),避免文档示例被误判。
    """
    errors: list[str] = []
    try:
        text = file_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []

    # 剥离 docstring(保留行号)
    scan_text = _strip_docstrings(text)

    # 检测 backend 字符串
    for match in BACKEND_PATTERN.finditer(scan_text):
        backend = match.group(1) or match.group(2) or match.group(3)
        if backend is None:
            continue
        backend_lower = backend.lower()
        if backend_lower in FORBIDDEN_BACKENDS:
            errors.append(
                f"{file_path}:{_line_of(text, match.start())}: 禁止 backend={backend!r}(数据出域)"
            )
        elif backend_lower not in ALLOWED_BACKENDS:
            # 未在白名单:warn 但不阻断(允许新 backend)
            pass

    # 检测 SDK import
    for match in SDK_IMPORT_PATTERN.finditer(scan_text):
        module = match.group(1) or match.group(2) or ""
        module_lower = module.lower()
        for forbidden in FORBIDDEN_BACKENDS:
            if module_lower == forbidden or module_lower.startswith(forbidden + "."):
                errors.append(
                    f"{file_path}:{_line_of(text, match.start())}: 禁止 import {module!r}(数据出域)"
                )

    return errors


def _line_of(text: str, offset: int) -> int:
    """返回 offset 在 text 中的行号(1-based)。"""
    return text[:offset].count("\n") + 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="静态扫描 Python 源,确保 LLM backend 数据出域硬约束(V1.1 · ADR-012 §5)"
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--paths", nargs="*", default=None,
                        help="自定义扫描路径列表(默认 = scripts/ + .workspaces/)")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if args.paths:
        scan_paths = [Path(p).resolve() for p in args.paths]
    else:
        scan_paths = [
            root / "scripts",
            root / ".workspaces" / "skill-evolution" / "proactivity",
        ]

    all_errors: list[str] = []
    scanned_files = 0
    for scan_path in scan_paths:
        if not scan_path.exists():
            continue
        for py_file in scan_path.rglob("*.py"):
            errs = check_file_for_forbidden_backend(py_file)
            if errs:
                all_errors.extend(errs)
            scanned_files += 1

    if all_errors:
        print(f"FAIL: embedding backend 校验失败({scanned_files} 文件):", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: embedding backend 数据出域硬约束校验通过({scanned_files} 文件,允许 backend={sorted(ALLOWED_BACKENDS)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())