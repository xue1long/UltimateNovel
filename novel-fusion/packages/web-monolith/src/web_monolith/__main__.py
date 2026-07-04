"""``python -m web_monolith`` and PyInstaller binary entry point.

PyInstaller turns ``src/web_monolith/main.py`` into ``__main__`` inside
the frozen binary, which makes the package's relative imports
(``from .adapters import ...``) fail because there's no parent package
to resolve against.  This shim does the right thing under both the
source-tree (``python -m web_monolith``) and frozen-binary
(``./novel-fusion.exe``) invocation paths.

Usage:
    python -m web_monolith                 # source-tree dev
    ./novel-fusion.exe                     # frozen binary

V1.8 update channel (ADR-0022 §7 R3 mitigation / §6.3 W6)::

    ./novel-fusion.exe --check-update      # print available update + exit
    ./novel-fusion.exe --apply-update      # download, verify, swap, restart

V1.9 #28 addition (``s3_signed_update_channel``)::

    ./novel-fusion.exe --update-source s3    # production: S3 + CloudFront + Ed25519
    ./novel-fusion.exe --update-source github # V1.8 fallback (no signature)

V2.0 #31 addition (``multiregion_s3_failover``)::

    ./novel-fusion.exe                                  # default: s3-multiregion
    ./novel-fusion.exe --update-source s3-multiregion   # explicit multi-region failover
    ./novel-fusion.exe --update-source s3               # V1.9 single-region fallback
    ./novel-fusion.exe --update-source github           # V1.8 GitHub fallback

The update check is opt-in: the bare ``./novel-fusion.exe`` invocation
runs the server exactly as before, with no network calls.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

import uvicorn

# Pick a sensible default port; overridable via NOVEL_FUSION_PORT.
_PORT = int(os.environ.get("NOVEL_FUSION_PORT", "8765"))


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse the small set of subcommands the binary supports."""
    parser = argparse.ArgumentParser(
        prog="novel-fusion",
        description="novel-fusion web monolith (L7) entry point.",
    )
    parser.add_argument(
        "--check-update",
        action="store_true",
        help="Check for a newer release, print the result, and exit.",
    )
    parser.add_argument(
        "--apply-update",
        action="store_true",
        help=(
            "Download + verify + atomically swap the latest release, "
            "then restart the server.  Requires --check-update semantics."
        ),
    )
    parser.add_argument(
        "--update-source",
        choices=("s3-multiregion", "s3", "github"),
        default=None,
        help=(
            "Override the configured update source.  ``s3-multiregion`` "
            "(V2.0 default) walks us-east-1 / eu-west-1 / ap-northeast-1 "
            "with a circuit-breaker failover; ``s3`` uses the V1.9 "
            "single-region S3 + CloudFront + Ed25519 channel; ``github`` "
            "falls back to the V1.8 GitHub Releases endpoint with no "
            "signature verification."
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Override the listen port (defaults to NOVEL_FUSION_PORT or 8765).",
    )
    return parser.parse_args(argv)


def _run_check_update(args: argparse.Namespace) -> int:
    """Implement ``--check-update`` and ``--apply-update`` subcommands."""
    # Imported lazily so the update path is only paid for when invoked.
    from web_monolith import APP_VERSION
    from web_monolith.updater import (
        UpdaterConfig,
        apply_update,
        check_for_update,
        download_and_verify,
        load_config,
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = load_config()
    except Exception as exc:  # noqa: BLE001 — log + continue with defaults
        logging.getLogger(__name__).warning("updater config invalid: %s", exc)
        config = UpdaterConfig()

    # CLI override wins over YAML config when the user passes one.
    if args.update_source is not None:
        config = config.model_copy(update={"update_source": args.update_source})

    if not config.enabled:
        print("updater disabled by config")
        return 0

    print(
        f"updater source: {config.update_source} "
        f"(s3-multiregion=CloudFront+Ed25519+failover, "
        f"s3=CloudFront+Ed25519, github=legacy)"
    )

    manifest = check_for_update(APP_VERSION, config=config)
    if manifest is None:
        print(f"no update available (current={APP_VERSION})")
        return 0

    print(f"update available: {manifest.version} (current={APP_VERSION})")
    if manifest.release_notes:
        print("--- release notes ---")
        print(manifest.release_notes)
        print("---------------------")

    if not args.apply_update:
        print("re-run with --apply-update to install")
        return 0

    # Auto-apply still requires the user to have passed --apply-update
    # explicitly; ``updater.yaml`` cannot turn the destructive path on
    # by itself (ADR-0022 §7 R3 mitigation).
    sidecar = _sidecar_path()
    try:
        # In V1.9 S3 mode, the downloader uses manifest.url which now
        # points at the CloudFront / S3 object; SHA-256 is still
        # embedded in the signed manifest body.
        download_and_verify(manifest, sidecar)
    except Exception as exc:  # noqa: BLE001
        # Surface a clear error for the common V1.9 cases so the user
        # knows whether the manifest failed to verify (security) or
        # only the network failed (transient).
        msg = str(exc).lower()
        if "signature" in msg:
            print(
                f"update REJECTED: manifest signature did not verify "
                f"against any trusted public key ({exc}).  "
                f"Refusing to install — please update your trusted-keys "
                f"directory and re-run."
            )
            return 2
        print(f"update download failed: {exc}")
        return 1
    apply_update(sidecar, restart=True)
    # apply_update(restart=True) does not return on success.
    return 0


def _sidecar_path() -> "os.PathLike[str]":
    """Path the downloader writes the ``.new`` sidecar to."""
    from pathlib import Path

    if getattr(sys, "frozen", False):
        return Path(sys.executable).with_suffix(".exe.new")
    return Path.cwd() / "novel-fusion.exe.new"


def main(argv: list[str] | None = None) -> None:
    """CLI entry point.  ``--check-update`` / ``--apply-update`` short-circuit."""
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.check_update or args.apply_update:
        raise SystemExit(_run_check_update(args))
    if args.port is not None:
        os.environ["NOVEL_FUSION_PORT"] = str(args.port)

    # Importing inside main() so PyInstaller captures the symbol even
    # though it's set lazily via ``app: FastAPI = create_app()`` at
    # import time.  Both paths land on the same singleton.
    from web_monolith.main import app  # noqa: WPS433
    uvicorn.run(app, host="0.0.0.0", port=_PORT,
                proxy_headers=True, forwarded_allow_ips="*")


if __name__ == "__main__":
    main()
