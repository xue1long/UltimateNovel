"""check_evolution_log.py — 校验 evolution_log/*.jsonl 字段完整性。

V1.1 新增(详见 ADR-009 §"Monitor 兼 Warehouse" + ADR-011 §"evolution_log"):

校验:
  - evolution_log/ 存在
  - 每个 jsonl 文件每行必含字段:
    ts(ISO8601) / task_id / factory_kind / skill_id / level / actor / event
  - 时间戳 ≤ 24h 漂移(可放宽)
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import EVOLUTION_LOG_DIR  # noqa: E402

ISO8601_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$")
REQUIRED_FIELDS = ("ts", "task_id", "factory_kind", "skill_id", "level", "actor", "event")
VALID_LEVELS = {"L1", "L2", "L3", "L4"}
VALID_FACTORY_KINDS = {"pain", "refine", "fusion", "workflow", "feedback", "archive_wakeup"}


def _parse_iso(ts_str: str) -> datetime:
    """宽松 ISO8601 解析。"""
    # 处理 Z 后缀
    if ts_str.endswith("Z"):
        ts_str = ts_str[:-1] + "+00:00"
    return datetime.fromisoformat(ts_str)


def validate_log_line_obj(entry, file_path: Path, line: str) -> list[str]:
    """校验一行 jsonl(已解析为 dict)。ADR-013:与文件名 track 交叉校验。"""
    errors: list[str] = []
    line_no = line[:80]  # for error msg

    if not isinstance(entry, dict):
        return [f"{file_path.name}: 顶层不是 object: {line_no!r}"]

    # 必含字段
    for field in REQUIRED_FIELDS:
        if field not in entry:
            errors.append(f"{file_path.name}: 缺必填字段 {field!r} (行={line_no!r})")

    # ts 校验
    ts = entry.get("ts")
    if ts:
        if not ISO8601_PATTERN.match(ts):
            errors.append(f"{file_path.name}: ts={ts!r} 不是合法 ISO8601")
        else:
            # 漂移校验(允许 24h 未来漂移 + 30 天过去)
            try:
                entry_time = _parse_iso(ts)
                if entry_time.tzinfo is None:
                    entry_time = entry_time.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                drift = entry_time - now
                if drift > timedelta(hours=24):
                    errors.append(f"{file_path.name}: ts={ts!r} 漂移 > 24h 未来")
                elif drift < timedelta(days=-30):
                    errors.append(f"{file_path.name}: ts={ts!r} 漂移 > 30 天过去")
            except ValueError as e:
                errors.append(f"{file_path.name}: ts={ts!r} 解析失败: {e}")

    # level 校验
    level = entry.get("level")
    if level and level not in VALID_LEVELS:
        errors.append(f"{file_path.name}: level={level!r} 非法,合法值={sorted(VALID_LEVELS)}")

    # factory_kind 校验
    factory_kind = entry.get("factory_kind")
    if factory_kind and factory_kind not in VALID_FACTORY_KINDS:
        errors.append(f"{file_path.name}: factory_kind={factory_kind!r} 非法,合法值={sorted(VALID_FACTORY_KINDS)}")

    # ADR-013: track 字段交叉校验(若有则必须与文件名一致)
    track = entry.get("track")
    if track and track not in ("fault", "thought"):
        errors.append(f"{file_path.name}: track={track!r} 非法,合法值=['fault','thought']")
    if track:
        if ".fault.jsonl" in file_path.name and track != "fault":
            errors.append(f"{file_path.name}: track={track!r} 与文件名(双轨:fault)不匹配")
        elif ".thought.jsonl" in file_path.name and track != "thought":
            errors.append(f"{file_path.name}: track={track!r} 与文件名(双轨:thought)不匹配")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 evolution_log/*.jsonl 字段完整性(V1.1 双轨制)"
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--legacy-warn-only", action="store_true", default=True,
                        help="legacy *.jsonl 命中仅警告不 fail(默认 True)")
    args = parser.parse_args()

    if not EVOLUTION_LOG_DIR.exists():
        print("PASS: evolution_log/ 不存在(无流水),跳过校验")
        return 0

    # ADR-013: 双轨制 + legacy 兼容 — set union 一次完成,避免 3 次 glob 之间 race
    files = sorted(
        set(EVOLUTION_LOG_DIR.glob("*.fault.jsonl")) |
        set(EVOLUTION_LOG_DIR.glob("*.thought.jsonl")) |
        set(EVOLUTION_LOG_DIR.glob("*.jsonl"))  # legacy
    )
    if not files:
        print("PASS: evolution_log/ 下无 jsonl 文件,跳过校验")
        return 0

    all_errors: list[str] = []
    total_lines = 0
    for jsonl_file in files:
        # ADR-013 B: 空文件显式跳过(executor 写入中?)
        if jsonl_file.stat().st_size == 0:
            print(f"[SKIP] {jsonl_file.name} 为空文件(executor 写入中?)")
            continue
        # ADR-013 C: legacy *.jsonl 警告(grace 期 1 个月,默认不 fail)
        if (jsonl_file.suffix == ".jsonl"
                and not jsonl_file.name.endswith(".fault.jsonl")
                and not jsonl_file.name.endswith(".thought.jsonl")):
            print(f"[ADVISORY-EVOLUTION-LOG-LEGACY] {jsonl_file.name} 为 V1.0 单轨文件,请迁移到 .fault.jsonl/.thought.jsonl 双轨(详见 ADR-013)",
                  file=sys.stderr)
            if not args.legacy_warn_only:
                all_errors.append(f"{jsonl_file.name}: legacy 文件需迁移(CI strict mode)")

        try:
            lines = jsonl_file.read_text(encoding="utf-8").splitlines()
        except OSError as e:
            all_errors.append(f"{jsonl_file.name}: 读取失败: {e}")
            continue

        for line_no, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            # ADR-013 E: 部分写入防护 — 无效 JSON 行 WARN 不阻断
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                print(f"[WARN] {jsonl_file.name}:L{line_no}: 部分写入或损坏", file=sys.stderr)
                continue
            errs = validate_log_line_obj(entry, jsonl_file, line)
            for err in errs:
                all_errors.append(f"{jsonl_file.name}:L{line_no}: {err}")
            total_lines += 1

    if all_errors:
        print(f"FAIL: evolution_log 校验失败({total_lines} 行):", file=sys.stderr)
        for err in all_errors[:20]:  # 最多显示 20 条
            print(f"  - {err}", file=sys.stderr)
        if len(all_errors) > 20:
            print(f"  ... 还有 {len(all_errors) - 20} 条错误省略", file=sys.stderr)
        return 1

    print(f"PASS: evolution_log 校验通过({total_lines} 行,{len(files)} 个文件)")
    return 0


if __name__ == "__main__":
    sys.exit(main())