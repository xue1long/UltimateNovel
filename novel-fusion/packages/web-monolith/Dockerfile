# Novel-Fusion Web Monolith — V1.7 Dockerfile
#
# Multi-stage build to keep the runtime image < 1.5 GB
# (ADR-0022 §7 R2 mitigation):
#
#   stage1 (node:24-alpine)   → builds the Vue 3 frontend → dist/
#   stage2 (python:3.12-slim) → installs backend deps via uv,
#                               copies pre-built dist/ from stage1,
#                               copies V1.7 sibling novel-fusion packages
#                               as editable deps, then drops to a non-root
#                               user.
#
# V1.7 sibling packages installed as editable (per ADR-0022 §6.2 W5 + §7 R2):
#   - llm-adapter                 (L1)
#   - memory                      (L2)
#   - workflow-engine             (L3)
#   - quality-gate                (L5)
#   - agent-pool                  (L4)
#   - skill-pack                  (V1.7 productised skill registry)
#   - publishing-latex            (V1.7 publishing pipeline)
#   - publishing-epub-tts         (V1.7 publishing pipeline)
#   - publishing-cover-scheduler  (V1.7 publishing pipeline)
#
# Build context root:
#     docker build -t novel-fusion-web:0.7.0 \
#         -f packages/web-monolith/Dockerfile .
#
# Run:
#     docker run --rm -p 8765:8765 \
#         -v $HOME/.novel-fusion:/home/nf/.novel-fusion \
#         -e NOVEL_FUSION_PROJECTS_ROOT=/home/nf/.novel-fusion/projects \
#         novel-fusion-web:0.7.0
#
# Health check (from inside the container):
#     curl -fsS http://localhost:8765/healthz
#
# Size budget:
#     ADR-0022 §7 R2 — final image must be < 1.5 GB.
#     Verify via `docker images novel-fusion-web:0.7.0`.
#     Build context must stay < 200 MB; the script
#     scripts/ci_docker_smoke.sh enforces both invariants.

# ─── Stage 1: build the Vue 3 frontend ─────────────────────────────────────
FROM node:24-alpine AS frontend-builder

WORKDIR /build/frontend

# Cache npm install first (only re-runs when package.json / lock changes).
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund --prefer-offline

# Build the production bundle.
COPY frontend/ ./
RUN npm run build    # outputs to dist/

# ─── Stage 2: python runtime ────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Install uv (10-100x faster than pip) and minimal OS deps.
# `--no-install-recommends` keeps the apt layer small (ADR-0022 §7 R2).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Non-root user for the runtime — never run uvicorn as root.
RUN useradd --create-home --uid 10001 --shell /bin/bash nf

# Layout:
#   /app/web-monolith/                 ← this package (consumed)
#   /app/llm-adapter/                  ← sibling L1 package
#   /app/memory/                       ← sibling L2 package
#   /app/workflow-engine/              ← sibling L3 package
#   /app/quality-gate/                 ← sibling L5 package
#   /app/agent-pool/                   ← sibling L4 package
#   /app/skill-pack/                   ← sibling skill registry (V1.7)
#   /app/publishing-latex/             ← sibling V1.7 publishing pipeline
#   /app/publishing-epub-tts/          ← sibling V1.7 publishing pipeline
#   /app/publishing-cover-scheduler/   ← sibling V1.7 publishing pipeline
#   /app/dist/                         ← frontend bundle (from stage 1)
WORKDIR /app

# ── Layer 1: install web-monolith + its deps ────────────────────────────────
# Copy pyproject + README + src first so pip install only re-runs when these
# change; then copy the rest of the package for the editable install.
COPY packages/web-monolith/pyproject.toml packages/web-monolith/README.md \
     /app/web-monolith/
COPY packages/web-monolith/src /app/web-monolith/src

# Pull in V1.7 sibling packages as a single COPY layer.  Mounted read-only at
# runtime via docker-compose.override.yml for live development; built-in here
# for a self-contained production image.
COPY packages/llm-adapter                 /app/llm-adapter
COPY packages/memory                      /app/memory
COPY packages/workflow-engine             /app/workflow-engine
COPY packages/quality-gate                /app/quality-gate
COPY packages/agent-pool                  /app/agent-pool
COPY packages/skill-pack                  /app/skill-pack
COPY packages/publishing-latex            /app/publishing-latex
COPY packages/publishing-epub-tts         /app/publishing-epub-tts
COPY packages/publishing-cover-scheduler  /app/publishing-cover-scheduler

# Install with uv (lockfile-free here; uv picks the highest compatible
# version per pyproject's range).  --system so we use the system site-packages.
# publishing-* packages are installed as editable deps so the monolith can
# import them at runtime without an extra release step.
RUN uv pip install --system \
    /app/web-monolith \
    /app/llm-adapter \
    /app/memory \
    /app/workflow-engine \
    /app/quality-gate \
    /app/agent-pool \
    /app/skill-pack \
    /app/publishing-latex \
    /app/publishing-epub-tts \
    /app/publishing-cover-scheduler \
    uvicorn[standard]>=0.27

# ── Layer 2: copy pre-built frontend bundle ─────────────────────────────────
COPY --from=frontend-builder /build/frontend/dist /app/dist

# Persisted project files live under the home dir; mount a volume there
# so chapter commits survive container restarts.
ENV NOVEL_FUSION_PROJECTS_ROOT=/home/nf/.novel-fusion/projects \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN mkdir -p /home/nf/.novel-fusion/projects \
 && chown -R nf:nf /home/nf/.novel-fusion /app

USER nf
WORKDIR /app/web-monolith

EXPOSE 8765

# uvicorn entrypoint — 1 worker keeps the in-process EventBus singleton
# (Phase 4 W4).  Use a process manager (gunicorn -k uvicorn.workers.UvicornWorker
# --workers N) once we move EventBus to Redis pub/sub (ADR-0022 §6.1 R1).
ENTRYPOINT ["uvicorn", "web_monolith.main:app", \
            "--host", "0.0.0.0", "--port", "8765", \
            "--proxy-headers", "--forwarded-allow-ips", "*"]