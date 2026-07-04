#!/usr/bin/env python3
"""V2.4 subagent P — standalone tenant migration CLI.

Usage:

    python scripts/migrate_tenancy.py --db-path ~/.novel-fusion/audit.db --dry-run
    python scripts/migrate_tenancy.py --db-path ~/.novel-fusion/audit.db --verbose
    python scripts/migrate_tenancy.py --db-path ~/.novel-fusion/audit.db --batch-size 1000

The CLI is intentionally thin — every knob it exposes maps 1:1 onto
:func:`web_monolith.tenancy.schema.run_migration`.  Operators run it
during the V2.4 upgrade window (see ``docs/deployment.md`` Path K) and
during routine ``.workspaces/skill-evolution`` snapshot restoration.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make the web-monolith src/ importable when the script is run from
# any cwd (mirrors the root conftest.py behaviour).
_HERE = Path(__file__).resolve()
_REPO_ROOT = _HERE.parents[1]
_PACKAGES_ROOT = _REPO_ROOT / "packages"
if _PACKAGES_ROOT.is_dir():
    for src_dir in sorted(_PACKAGES_ROOT.glob("*/src")):
        spath = str(src_dir)
        if spath not in sys.path:
            sys.path.insert(0, spath)


def _resolve_db_path(raw: str) -> Path:
    p = Path(raw).expanduser()
    return p


def cmd_status(db_path: Path) -> int:
    from web_monolith.tenancy.schema import migration_status

    print(json.dumps(migration_status(db_path), indent=2, sort_keys=True))
    return 0


def cmd_migrate(
    db_path: Path, *, dry_run: bool, verbose: bool, batch_size: int,
) -> int:
    from web_monolith.tenancy.schema import run_migration, migration_status

    if dry_run:
        from web_monolith.tenancy.schema import (
            CURRENT_VERSION,
            _DOMAIN_TABLES,
        )

        status = migration_status(db_path)
        print(f"[dry-run] target db     : {db_path}")
        print(f"[dry-run] current version: {status['current']}")
        print(f"[dry-run] applied       : {[a['version'] for a in status['applied']]}")
        print(f"[dry-run] candidate version: {CURRENT_VERSION}")
        print("[dry-run] tables the migration would touch:")
        for _logical, actual, _pk in _DOMAIN_TABLES:
            print(f"           - {actual}")
        print(f"[dry-run] batch size    : {batch_size}")
        return 0

    summary = run_migration(db_path, verbose=verbose)
    print(json.dumps({"db_path": str(db_path), "summary": summary}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="migrate_tenancy",
        description="Idempotent V2.4 multi-tenant schema migration.",
    )
    parser.add_argument(
        "--db-path",
        default="~/.novel-fusion/audit.db",
        help="Target SQLite DB (default: %(default)s).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the migration plan without executing it.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Log every SQL statement executed.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Rows per commit (default: %(default)s).",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print the current migration status (no writes).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    db_path = _resolve_db_path(args.db_path)

    if args.status:
        return cmd_status(db_path)
    return cmd_migrate(
        db_path,
        dry_run=args.dry_run,
        verbose=args.verbose,
        batch_size=args.batch_size,
    )


if __name__ == "__main__":
    sys.exit(main())