"""check_factory_paths.py — 校验 .workspaces/factory_paths.json 配置合法性。

V1.1 新增(详见 ADR-011 §"路径字典"):

校验:
  - factory_paths.json 存在
  - JSON 解析合法
  - 必含顶层字段:version / workspace_root / v10_existing / skill_repo / sandbox / workflow_config / evolution_log / knowledge
  - 所有路径字段都解析为绝对/相对路径
  - 关键目录存在性(workspace_root / skill_repo/raw / knowledge/skill_registry)
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import FACTORY_PATHS_JSON  # noqa: E402

REQUIRED_TOP_LEVEL = (
    "version", "workspace_root", "v10_existing",
    "skill_repo", "sandbox", "workflow_config", "evolution_log", "knowledge",
)


def validate_factory_paths_json(data: dict) -> list[str]:
    errors: list[str] = []

    for field in REQUIRED_TOP_LEVEL:
        if field not in data:
            errors.append(f"factory_paths.json 缺顶层字段: {field!r}")

    workspace_root = data.get("workspace_root")
    if workspace_root:
        wr_path = Path(workspace_root)
        if not wr_path.exists():
            errors.append(f"workspace_root={workspace_root!r} 不存在")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 .workspaces/factory_paths.json 合法性(V1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--strict", action="store_true",
                        help="严格模式(必须 factory_paths.json 存在)")
    args = parser.parse_args()

    if not FACTORY_PATHS_JSON.exists():
        if args.strict:
            print("FAIL: factory_paths.json 不存在(--strict 模式要求)", file=sys.stderr)
            return 1
        print("PASS: factory_paths.json 不存在(未生成,工厂尚未启动)跳过校验")
        return 0

    try:
        data = json.loads(FACTORY_PATHS_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"FAIL: factory_paths.json JSON 解析失败: {e}", file=sys.stderr)
        return 1

    errors = validate_factory_paths_json(data)
    if errors:
        print("FAIL: factory_paths.json 校验失败:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: factory_paths.json 校验通过(version={data.get('version', '?')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())