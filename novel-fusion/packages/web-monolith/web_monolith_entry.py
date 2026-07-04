"""Entry point for the novel-fusion single-binary distribution (Phase 4 W5–W6).

PyInstaller invokes this script when the frozen binary starts.  It:

1. Boots the FastAPI app from :func:`web_monolith.main.create_app`.
2. Reads the port from the ``NOVEL_FUSION_PORT`` env var (default 8765).
3. Spawns a daemon thread that opens the user's default browser at the
   app's root URL once the server has had a moment to bind.
4. Drives ``uvicorn`` until the process is interrupted (Ctrl-C / SIGTERM).

The binary is intentionally minimal — every knob that needs to vary at
runtime is read from the environment so packaging-time secrets are not
required.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser

# Make sure the ``web_monolith`` package shipped inside ``_MEIPASS`` is
# importable when running from a frozen binary.  In a normal checkout the
# package is on ``sys.path`` already via ``pip install -e``.
if getattr(sys, "frozen", False):
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and meipass not in sys.path:
        sys.path.insert(0, meipass)

from web_monolith.main import create_app  # noqa: E402  (import after sys.path tweak)


def _open_browser_when_ready(url: str, delay_s: float = 2.0) -> None:
    """Open ``url`` in the user's default browser after ``delay_s`` seconds."""
    time.sleep(delay_s)
    try:
        webbrowser.open(url)
    except Exception:  # pragma: no cover — defensive: never let browser crash the server
        pass


def main() -> None:
    """Boot the FastAPI app under uvicorn and auto-open the browser."""
    app = create_app()
    port = int(os.environ.get("NOVEL_FUSION_PORT", "8765"))
    host = os.environ.get("NOVEL_FUSION_HOST", "127.0.0.1")
    url = f"http://{host}:{port}/"

    # Launch the browser opener in a daemon thread so Ctrl-C still cleanly
    # tears down uvicorn without a zombie waiter.
    threading.Thread(
        target=_open_browser_when_ready,
        args=(url,),
        daemon=True,
        name="novel-fusion-browser-launcher",
    ).start()

    import uvicorn  # local import — keeps PyInstaller hook discovery happy

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()