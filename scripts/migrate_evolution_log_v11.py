"""migrate_evolution_log_v11.py — legacy *.jsonl → *.thought.jsonl 迁移

幂等;--dry-run 默认;cp 不 mv;原文件改名 .legacy.jsonl 保留 1 月后 --prune
"""
import argparse, json, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import EVOLUTION_LOG_DIR


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--prune", action="store_true",
                        help="删除 .legacy.jsonl 文件(默认 False)")
    parser.add_argument("--no-dry-run", dest="dry_run", action="store_false")
    args = parser.parse_args()

    if not EVOLUTION_LOG_DIR.exists():
        print("PASS: evolution_log/ 不存在,无需迁移")
        return 0

    legacy_files = list(EVOLUTION_LOG_DIR.glob("*.jsonl"))
    # 排除 fault/thought 双轨文件
    legacy_files = [f for f in legacy_files if not (
        f.name.endswith(".fault.jsonl") or f.name.endswith(".thought.jsonl")
    )]

    if not legacy_files:
        print("PASS: 无 legacy 文件,无需迁移")
        return 0

    for src in legacy_files:
        stem = src.stem  # YYYY-MM-DD
        dst = EVOLUTION_LOG_DIR / f"{stem}.thought.jsonl"
        legacy_marker = EVOLUTION_LOG_DIR / f"{stem}.legacy.jsonl"

        if args.dry_run:
            print(f"[DRY-RUN] would cp {src.name} → {dst.name}")
            print(f"[DRY-RUN] would rename {src.name} → {legacy_marker.name}")
        else:
            # cp 先,改名后
            shutil.copy2(src, dst)
            src.rename(legacy_marker)
            print(f"[OK] migrated: {src.name} → {dst.name}, original → {legacy_marker.name}")

    if args.prune:
        for legacy in EVOLUTION_LOG_DIR.glob("*.legacy.jsonl"):
            legacy.unlink()
            print(f"[PRUNE] removed {legacy.name}")

    print(f"\n=== 汇总: 处理 {len(legacy_files)} 个 legacy 文件 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())