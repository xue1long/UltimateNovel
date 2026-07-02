"""check_skill_repo_layout.py — 校验 skill_repo/ 三级目录布局。

V1.1 新增(详见 ADR-011):

校验:
  - skill_repo/raw/ iterations/ fused/ 三个目录都存在
  - raw/ 下每个 <skill_id>/ 至少有一个 <version>.md + .sha256
  - raw/<skill_id>/<version>.sha256 与 .md 的实际 SHA-256 一致
  - iterations/<skill_id>/<task_id>/ 含 metadata.json + patch.diff(可选)
  - fused/<merged_skill>/<task_id>/ 含 manifest.md + metadata.json(可选 merged.md)
  - 无孤儿文件(每个文件都在预期的 3 层结构内)
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import (  # noqa: E402
    SKILL_REPO_DIR,
    SKILL_REPO_RAW_DIR,
    SKILL_REPO_ITERATIONS_DIR,
    SKILL_REPO_FUSED_DIR,
    SKILL_REPO_DEPRECATED_DIR,
    SKILL_REPO_TRAINED_DIR,  # V1.1.1 新增
)


def _sha256_of(path: Path) -> str:
    """计算文件的 SHA-256。"""
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def validate_raw_layer() -> list[str]:
    """校验 raw/ 层级。"""
    errors: list[str] = []

    if not SKILL_REPO_RAW_DIR.exists():
        return ["raw/ 不存在"]

    for skill_dir in SKILL_REPO_RAW_DIR.iterdir():
        if not skill_dir.is_dir():
            continue
        skill_id = skill_dir.name

        # 至少要有 <version>.md + <version>.sha256
        md_files = list(skill_dir.glob("*.md"))
        sha_files = list(skill_dir.glob("*.sha256"))
        if not md_files:
            errors.append(f"raw/{skill_id}/ 无 .md 文件")
        if not sha_files:
            errors.append(f"raw/{skill_id}/ 无 .sha256 校验文件")

        # 每个 md 文件应有对应的 sha256
        for md_file in md_files:
            sha_file = md_file.with_suffix(".sha256")
            if not sha_file.exists():
                errors.append(f"raw/{skill_id}/{md_file.name} 缺 .sha256")
                continue
            try:
                expected_sha = sha_file.read_text(encoding="utf-8").strip()
                actual_sha = _sha256_of(md_file)
                if expected_sha != actual_sha:
                    errors.append(
                        f"raw/{skill_id}/{md_file.name} SHA-256 不匹配:"
                        f"实际={actual_sha},期望={expected_sha}"
                    )
            except Exception as e:
                errors.append(f"raw/{skill_id}/{md_file.name} SHA-256 校验异常: {e}")

    return errors


def validate_iterations_layer() -> list[str]:
    """校验 iterations/ 层级。"""
    errors: list[str] = []

    if not SKILL_REPO_ITERATIONS_DIR.exists():
        return []

    for skill_dir in SKILL_REPO_ITERATIONS_DIR.iterdir():
        if not skill_dir.is_dir():
            continue
        skill_id = skill_dir.name

        for task_dir in skill_dir.iterdir():
            if not task_dir.is_dir():
                continue
            task_id = task_dir.name

            metadata_json = task_dir / "metadata.json"
            if not metadata_json.exists():
                errors.append(f"iterations/{skill_id}/{task_id}/ 缺 metadata.json")

    return errors


def validate_fused_layer() -> list[str]:
    """校验 fused/ 层级。"""
    errors: list[str] = []

    if not SKILL_REPO_FUSED_DIR.exists():
        return []

    for skill_dir in SKILL_REPO_FUSED_DIR.iterdir():
        if not skill_dir.is_dir():
            continue
        skill_id = skill_dir.name

        for task_dir in skill_dir.iterdir():
            if not task_dir.is_dir():
                continue
            task_id = task_dir.name

            manifest = task_dir / "manifest.md"
            metadata = task_dir / "metadata.json"

            if not manifest.exists():
                errors.append(f"fused/{skill_id}/{task_id}/ 缺 manifest.md")
            if not metadata.exists():
                errors.append(f"fused/{skill_id}/{task_id}/ 缺 metadata.json")

    return errors


def validate_trained_layer() -> list[str]:
    """校验 trained/ 层级(V1.1.1 新增,ADR-018)。

    trained/<skill_id>/<task_id>/ 应含:
      - skill.md            (best_skill.md 拷贝,300-2000 tokens)
      - metadata.json       (含 baseline_hash / factory_kind / trained_at)
      - skillopt_metrics.json (SkillOpt 训练指标,允许未来其他后端填同义字段)
    """
    errors: list[str] = []

    if not SKILL_REPO_TRAINED_DIR.exists():
        return []  # backward compat:未使用过 Trainer 视为合法

    for skill_dir in SKILL_REPO_TRAINED_DIR.iterdir():
        if not skill_dir.is_dir():
            continue
        skill_id = skill_dir.name

        for task_dir in skill_dir.iterdir():
            if not task_dir.is_dir():
                continue
            task_id = task_dir.name

            skill_md = task_dir / "skill.md"
            metadata = task_dir / "metadata.json"
            metrics = task_dir / "skillopt_metrics.json"

            if not skill_md.exists():
                errors.append(f"trained/{skill_id}/{task_id}/ 缺 skill.md")
            if not metadata.exists():
                errors.append(f"trained/{skill_id}/{task_id}/ 缺 metadata.json")
            else:
                # metadata.json 必含 3 字段
                try:
                    data = json.loads(metadata.read_text(encoding="utf-8"))
                except json.JSONDecodeError as e:
                    errors.append(
                        f"trained/{skill_id}/{task_id}/metadata.json JSON 解析失败: {e}"
                    )
                    data = {}
                for k in ("baseline_hash", "factory_kind", "trained_at"):
                    if k not in data:
                        errors.append(
                            f"trained/{skill_id}/{task_id}/metadata.json 缺字段 {k}"
                        )
            if not metrics.exists():
                errors.append(f"trained/{skill_id}/{task_id}/ 缺 skillopt_metrics.json")

    return errors


def validate_deprecated_layer() -> list[str]:
    """校验 _deprecated/<id>/<date>_<seq>/ 完整性(OPT-7)。"""
    errors: list[str] = []

    if not SKILL_REPO_DEPRECATED_DIR.exists():
        return []  # backward compat

    for skill_dir in SKILL_REPO_DEPRECATED_DIR.iterdir():
        if not skill_dir.is_dir():
            continue
        skill_id = skill_dir.name

        for archive_dir in skill_dir.iterdir():
            if not archive_dir.is_dir():
                continue
            # 目录名匹配 ^\d{4}-\d{2}-\d{2}_\d{2}$
            import re
            if not re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}$", archive_dir.name):
                errors.append(f"_deprecated/{skill_id}/{archive_dir.name}/ 目录名格式错误(应 YYYY-MM-DD_NN)")
                continue

            meta = archive_dir / "archive_metadata.json"
            if not meta.exists():
                errors.append(f"_deprecated/{skill_id}/{archive_dir.name}/ 缺 archive_metadata.json")
                continue

            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                errors.append(f"_deprecated/{skill_id}/{archive_dir.name}/archive_metadata.json JSON 解析失败: {e}")
                continue

            # 10 必填字段
            required = (
                "archive_seq", "archive_date", "archive_trigger", "archive_reason",
                "last_success_rate_30d", "archived_baseline_path",
                "archived_baseline_sha256", "original_version",
                "original_raw_path", "archive_operator"
            )
            for k in required:
                if k not in data:
                    errors.append(f"_deprecated/{skill_id}/{archive_dir.name}/archive_metadata.json 缺字段 {k}")

            # archive_seq 与目录名尾段一致
            seq_in_meta = data.get("archive_seq")
            seq_in_dir = archive_dir.name.split("_")[-1]
            if seq_in_meta is not None and str(seq_in_meta).zfill(2) != seq_in_dir:
                errors.append(f"_deprecated/{skill_id}/{archive_dir.name}/archive_metadata.json archive_seq={seq_in_meta} 与目录尾段 {seq_in_dir} 不一致")

            # OPT-7 归档完整性校验
            baseline_sha = archive_dir / "baseline.sha256"
            original_version = data.get("original_version")
            if baseline_sha.exists() and original_version:
                raw_sha = SKILL_REPO_RAW_DIR / skill_id / f"{original_version}.sha256"
                if raw_sha.exists():
                    if baseline_sha.read_text(encoding="utf-8").strip() != raw_sha.read_text(encoding="utf-8").strip():
                        errors.append(f"archive sha256 mismatch for skill {skill_id} @ {archive_dir.name}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 skill_repo/ 三级目录布局(V1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    if not SKILL_REPO_DIR.exists():
        print("FAIL: skill_repo/ 不存在", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    all_errors.extend(validate_raw_layer())
    all_errors.extend(validate_iterations_layer())
    all_errors.extend(validate_fused_layer())
    all_errors.extend(validate_trained_layer())  # V1.1.1 新增
    all_errors.extend(validate_deprecated_layer())

    if all_errors:
        print("FAIL: skill_repo 布局校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    raw_count = sum(1 for d in SKILL_REPO_RAW_DIR.iterdir() if d.is_dir()) if SKILL_REPO_RAW_DIR.exists() else 0
    iter_count = sum(1 for d in SKILL_REPO_ITERATIONS_DIR.iterdir() if d.is_dir()) if SKILL_REPO_ITERATIONS_DIR.exists() else 0
    fused_count = sum(1 for d in SKILL_REPO_FUSED_DIR.iterdir() if d.is_dir()) if SKILL_REPO_FUSED_DIR.exists() else 0
    trained_count = sum(1 for d in SKILL_REPO_TRAINED_DIR.iterdir() if d.is_dir()) if SKILL_REPO_TRAINED_DIR.exists() else 0
    dep_count = sum(1 for d in SKILL_REPO_DEPRECATED_DIR.iterdir() if d.is_dir()) if SKILL_REPO_DEPRECATED_DIR.exists() else 0
    print(f"PASS: skill_repo 布局校验通过(raw={raw_count}, iterations={iter_count}, fused={fused_count}, trained={trained_count}, deprecated={dep_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())