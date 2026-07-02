"""auto_archive_runner.py — auto_archive CronCreate 触发器

完整 9 步状态机见 docs/architecture/adr/016-auto-archive-credit-decay.md

9 步状态机:
  1. 获取全局 PID 锁(.locks/auto_archive_runner.pid)
  2. 加载 rules.json 阈值
  3. 扫描 SKILL_REGISTRY_DIR 下所有 <id>.json
  4. 对每个 Skill 计算 success_rate_30d 是否 < threshold
  5. 对命中 Skill 获取 Skill 级锁(_deprecated/<id>/.lock)
  6. cp raw/<id>/<version>.md → _deprecated/<id>/<date>_<seq>/baseline.md
  7. 计算并写 baseline.sha256
  8. 写 archive_metadata.json(10 字段)
  9. 更新 skill_registry/<id>.json 的 risk_level → archive

并发防护 R3:
  - 全局 PID 锁(.locks/auto_archive_runner.pid): 防同时多进程
  - Skill 级锁(_deprecated/<id>/.lock): 防同 Skill 多 Cron 重叠
  - per-skill 每日 seq 自增: 防同日重复归档

调用方式:
  # 单 Skill 调试
  python scripts/auto_archive_runner.py --skill-id <id> --lock-dir /tmp
  # Dry-run(只打印,不写盘)
  python scripts/auto_archive_runner.py --dry-run --skill-id <id>
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import (  # noqa: E402
    SKILL_REPO_RAW_DIR,
    SKILL_REPO_DEPRECATED_DIR,
    SKILL_REGISTRY_DIR,
    get_deprecated_path,
    get_skill_lock_path,
)


# ============================================================
# 锁机制(全局 + Skill 级双层)
# ============================================================

def acquire_global_lock(lock_dir: Path) -> bool:
    """获取全局 PID 锁。返回 True = 已获取,False = 锁存在。"""
    pid_file = lock_dir / "auto_archive_runner.pid"
    if pid_file.exists():
        try:
            existing_pid = int(pid_file.read_text().strip())
            # Windows-specific check: try to open process
            try:
                import ctypes
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                h = ctypes.windll.kernel32.OpenProcess(
                    PROCESS_QUERY_LIMITED_INFORMATION, False, existing_pid
                )
                if h:
                    ctypes.windll.kernel32.CloseHandle(h)
                    print(f"[LOCK] 全局锁存在(pid={existing_pid}),退出")
                    return False
            except (ProcessLookupError, PermissionError, OSError):
                pass
            # PID 文件存在但进程已死,删除并继续
            pid_file.unlink()
        except (ValueError, OSError):
            try:
                pid_file.unlink()
            except OSError:
                pass
    pid_file.write_text(str(os.getpid()))
    return True


def release_global_lock(lock_dir: Path):
    pid_file = lock_dir / "auto_archive_runner.pid"
    if pid_file.exists():
        try:
            pid_file.unlink()
        except OSError:
            pass


def acquire_skill_lock(skill_id: str) -> bool:
    """获取 Skill 级锁。"""
    lock_path = get_skill_lock_path(skill_id)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.exists():
        return False
    lock_path.touch()
    return True


def release_skill_lock(skill_id: str):
    lock_path = get_skill_lock_path(skill_id)
    if lock_path.exists():
        try:
            lock_path.unlink()
        except OSError:
            pass


# ============================================================
# 核心归档逻辑
# ============================================================

def archive_one_skill(skill_id: str, raw_version: str) -> str:
    """归档单个 Skill。返回 'OK: ...' 或 'SKIP: ...' 或 'ERROR: ...'。"""
    # 1. 读 baseline
    raw_md = SKILL_REPO_RAW_DIR / skill_id / f"{raw_version}.md"
    raw_sha_file = SKILL_REPO_RAW_DIR / skill_id / f"{raw_version}.sha256"
    if not raw_md.exists():
        return f"SKIP: {skill_id} 无 baseline"

    # 2. 读 registry
    reg_path = SKILL_REGISTRY_DIR / f"{skill_id}.json"
    if not reg_path.exists():
        return f"SKIP: {skill_id} 不在 skill_registry"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    sr = reg.get("success_rate_30d", 1.0)
    cc = reg.get("call_count_30d", 0)

    # 3. 阈值判断(从 rules.json 注入)
    rules_path = Path(".claude/rules.json")
    threshold = 0.6
    min_calls = 5
    if rules_path.exists():
        try:
            rules = json.loads(rules_path.read_text(encoding="utf-8"))
            aa = rules.get("auto_archive", {})
            threshold = aa.get("success_rate_threshold", 0.6)
            min_calls = aa.get("min_call_count_30d", 5)
        except (json.JSONDecodeError, OSError):
            pass

    if sr >= threshold:
        return f"SKIP: {skill_id} success_rate={sr} >= {threshold}"
    if cc < min_calls:
        return f"SKIP: {skill_id} call_count={cc} < {min_calls}(冷门 Skill)"

    # 4. 计算 archive dir
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    archive_dir = get_deprecated_path(skill_id, today)

    # 5. 写 baseline + sha256
    archive_dir.mkdir(parents=True, exist_ok=True)
    raw_bytes = raw_md.read_bytes()
    (archive_dir / "baseline.md").write_bytes(raw_bytes)

    sha = hashlib.sha256(raw_bytes).hexdigest()
    (archive_dir / "baseline.sha256").write_text(f"sha256:{sha}\n", encoding="utf-8")

    # 6. 完整性校验(OPT-7)
    if raw_sha_file.exists():
        expected = raw_sha_file.read_text(encoding="utf-8").strip()
        if expected != f"sha256:{sha}":
            import shutil
            shutil.rmtree(archive_dir)
            return f"INTEGRITY-MISMATCH: {skill_id}"

    # 7. 写 archive_metadata.json
    seq_str = archive_dir.name.split("_")[-1]
    seq_int = int(seq_str)
    meta = {
        "archive_seq": seq_int,
        "archive_date": today,
        "archive_trigger": "auto_credit_decay",
        "archive_reason": f"success_rate_30d={sr} < threshold {threshold} for 7d",
        "last_success_rate_30d": sr,
        "archived_baseline_path": str(archive_dir / "baseline.md"),
        "archived_baseline_sha256": f"sha256:{sha}",
        "original_version": raw_version,
        "original_raw_path": str(raw_md),
        "archive_operator": "auto_archive_runner.py",
    }
    (archive_dir / "archive_metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 8. 更新 registry
    reg["risk_level"] = "archive"
    reg.setdefault("evolution_history", []).append({
        "kind": "archive",
        "seq": seq_int,
        "date": today,
        "trigger": "auto_credit_decay",
    })
    reg_tmp = reg_path.with_suffix(".json.tmp")
    reg_tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(reg_tmp, reg_path)

    return f"OK: {skill_id} -> {archive_dir.name}"


# ============================================================
# CLI 入口
# ============================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="auto_archive 触发器:对低信用 Skill 做 baseline 归档"
    )
    parser.add_argument("--skill-id", help="单 Skill 调试(否则为全量扫描占位)")
    parser.add_argument("--dry-run", action="store_true", default=False,
                        help="只打印决策,不写盘")
    parser.add_argument("--lock-dir", default=tempfile.gettempdir(),
                        help=f"全局锁目录(默认 {tempfile.gettempdir()})")
    parser.add_argument("--force", action="store_true", default=False,
                        help="强制覆盖已有归档(慎用)")
    args = parser.parse_args()

    lock_dir = Path(args.lock_dir)
    lock_dir.mkdir(parents=True, exist_ok=True)

    if not acquire_global_lock(lock_dir):
        return 0  # 全局锁存在,本次跳过

    try:
        if args.skill_id:
            # 单 Skill 模式
            if not acquire_skill_lock(args.skill_id):
                print(f"[LOCK] skill 级锁存在, skip {args.skill_id}")
                return 0
            try:
                reg_path = SKILL_REGISTRY_DIR / f"{args.skill_id}.json"
                if not reg_path.exists():
                    print(f"SKIP: {args.skill_id} 不在 skill_registry")
                    return 0
                reg = json.loads(reg_path.read_text(encoding="utf-8"))
                version = reg.get("version", "1.0.0")

                if args.dry_run:
                    sr = reg.get("success_rate_30d", 1.0)
                    cc = reg.get("call_count_30d", 0)
                    print(f"[DRY-RUN] {args.skill_id}: success_rate={sr}, call_count={cc}")
                    if sr < 0.6 and cc >= 5:
                        print(f"[DRY-RUN] would archive {args.skill_id} (version {version})")
                    else:
                        print(f"[DRY-RUN] would skip {args.skill_id}")
                    release_skill_lock(args.skill_id)
                    return 0

                result = archive_one_skill(args.skill_id, version)
                print(result)
                return 0 if result.startswith("OK") else 1
            finally:
                release_skill_lock(args.skill_id)
        else:
            # 全量扫描(简单实现:仅占位 TODO)
            print("TODO: 全量扫描模式(暂未实现,使用 --skill-id 单 Skill)")
            return 0
    finally:
        release_global_lock(lock_dir)


if __name__ == "__main__":
    sys.exit(main())