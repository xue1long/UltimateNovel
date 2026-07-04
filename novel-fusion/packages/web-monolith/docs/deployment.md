# Novel-Fusion Web Monolith — Deployment Guide

> **Phase 4 W5 / V1.8** — covers three deployment paths from a single uvicorn
> process to a docker-compose stack with Qdrant + Redis.  All paths
> serve the same `/healthz` probe and the same `/ws/projects/{pid}/chapters/{cid}/progress`
> WebSocket endpoint (Phase 4 W4).
>
> **V1.8 addition**: Path D — CI Verification (closes V1.7 Gate #3).
>
> **V1.9 #28 addition**: Path E — S3 + CloudFront + Ed25519 signed update channel
> (production-ready auto-update; replaces the V1.8 GitHub placeholder).
>
> **V1.9 #29 addition**: Path F — Prometheus + Grafana observability stack
> (closes V1.9 Gate #29 `prometheus_grafana_observability`).
>
> **V2.0 #31 addition**: Path E.8 — Multi-region S3 + CloudFront failover
> (closes V2.0 Gate #31 `multiregion_s3_failover`; per-region circuit
> breaker, all-three-regions publish).
>
> **V2.1 task K addition**: Path H — Audit log + GDPR endpoints
> (closes V2.1 Gate #33 `audit_log_with_gdpr`; WAL-mode SQLite at
> `~/.novel-fusion/audit.db`, `/gdpr/export` + `/gdpr/forget` +
> `/gdpr/audit` REST endpoints, RBAC-aware, chain-preserving forget).
>
> **V2.6 task 2 addition**: Path P — Per-tenant analytics dashboard
> (closes V2.6 Gate `per_tenant_analytics_dashboard`; plan-tiered
> dashboards (free=5/pro=10/enterprise=20 panels) via
> `$tenant_id` + `$plan` Grafana template variables, SLO history
> with Prometheus HTTP API + SQLite snapshot fallback at
> `~/.novel-fusion/slo_history.db`, `/analytics/usage` +
> `/analytics/slo-history/{slo_name}` +
> `/analytics/dashboard-config` +
> `/analytics/export/csv` REST endpoints,
> CSV export rate-limited to 10/hour/tenant and gated by
> `PlanFeatures.export_csv`).

---

## Path A — Direct uvicorn (development)

Fastest path; no container, no reverse proxy.

```bash
# From the monorepo root.
cd novel-fusion

# 1. Install all sibling packages editable so the imports resolve.
pip install -e packages/web-monolith \
            -e packages/llm-adapter \
            -e packages/memory \
            -e packages/workflow-engine \
            -e packages/quality-gate \
            -e packages/agent-pool

# 2. Build the frontend bundle.
cd packages/web-monolith/frontend
npm install
npm run build     # outputs to ../dist/

# 3. Serve.
cd ..
PYTHONIOENCODING=utf-8 \
  python -m uvicorn web_monolith.main:app \
    --host 0.0.0.0 --port 8765 --reload
```

Open <http://localhost:8765/healthz> — expect `{"status":"ok","version":"0.1.0a1"}`.

The `--reload` flag restarts uvicorn on every Python file change.  The
in-process `:class:`EventBus`` resets on restart — fine for development,
not for multi-worker production (use Redis pub/sub, see ADR-0022 §6.1 R1).

---

## Path B — Docker (single-host stack)

Recommended for staging and small prod.  Ships the pre-built frontend
inside the image; no npm at runtime.

### B.1 Build

```bash
# Monorepo root (build context must include the sibling packages).
docker build \
  -t novel-fusion-web:0.5.0 \
  -f packages/web-monolith/Dockerfile \
  packages/web-monolith
```

Expected image size: **< 1.5 GB** on disk (ADR-0022 §7 R2).  The
multi-stage build drops `node_modules` and build artefacts from the
final image; only the `dist/` bundle survives.

### B.2 Run (single container, no compose)

```bash
docker run --rm -d \
  --name novel-fusion-web \
  -p 8765:8765 \
  -v $HOME/.novel-fusion:/home/nf/.novel-fusion \
  -e NOVEL_FUSION_PROJECTS_ROOT=/home/nf/.novel-fusion/projects \
  novel-fusion-web:0.5.0
```

### B.3 Run (compose with Qdrant + Redis)

```bash
docker compose -f packages/web-monolith/docker-compose.yml \
               -p novel-fusion up --build
```

What comes up:

| Service | Port | Purpose |
|---|---|---|
| `web` | 8765 (host) | The monolith — FastAPI + WebSocket |
| `qdrant` | 6333 (internal) | L2 vector store (canon lookups) |
| `redis` | 6379 (internal) | Placeholder for future multi-worker EventBus |

Health check loop:

```bash
./scripts/healthcheck.sh http://localhost:8765 12
```

### B.4 Tear down

```bash
# Keep volumes.
docker compose -p novel-fusion down

# Wipe everything (destructive — wipes chapter state).
docker compose -p novel-fusion down -v
```

---

## Path C — nginx reverse proxy + systemd (Linux bare-metal)

For when Docker isn't available (some hardened hosts).  nginx sits in
front of uvicorn for gzip, static-asset caching, and the WebSocket
upgrade handshake.

### C.1 Install the app

```bash
# Create a non-privileged user.
sudo useradd --create-home --shell /bin/bash nf

# Lay out the app under /opt.
sudo mkdir -p /opt/novel-fusion
sudo cp -r packages/web-monolith /opt/novel-fusion/web-monolith
# Repeat for llm-adapter / memory / workflow-engine / quality-gate /
# agent-pool (the monolith imports them lazily).

# Create a venv and install everything.
sudo -u nf python3.12 -m venv /opt/novel-fusion/.venv
sudo -u nf /opt/novel-fusion/.venv/bin/pip install \
  -e /opt/novel-fusion/web-monolith \
  -e /opt/novel-fusion/llm-adapter \
  -e /opt/novel-fusion/memory \
  -e /opt/novel-fusion/workflow-engine \
  -e /opt/novel-fusion/quality-gate \
  -e /opt/novel-fusion/agent-pool

# Build the frontend.
cd /opt/novel-fusion/web-monolith/frontend
sudo -u nf npm install --no-audit --no-fund
sudo -u nf npm run build     # outputs to ../dist/
```

### C.2 Install the systemd unit

```bash
sudo cp deploy/systemd/novel-fusion-web.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now novel-fusion-web.service
systemctl status novel-fusion-web
```

### C.3 Install nginx

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-enabled/novel-fusion
sudo nginx -t && sudo systemctl reload nginx
```

The config listens on port 80 and proxies `/api/*` and `/ws/*` to
`127.0.0.1:8765`.  Static assets under `/assets/` cache for 7 days.

### C.4 Verify

```bash
curl -fsS http://localhost/healthz        # nginx path
curl -fsS http://localhost:8765/healthz   # uvicorn path
./scripts/healthcheck.sh http://localhost 12
```

---

## Persistent state

The L2 persistent adapter (Phase 4 W4) writes to
`$NOVEL_FUSION_PROJECTS_ROOT/<project_id>/state.json` per project.  By
default that resolves to `~/.novel-fusion/projects`.

| Path | Container mount | Bare-metal |
|---|---|---|
| `state.json` (per project) | `/home/nf/.novel-fusion/projects/<id>/state.json` | `/home/nf/.novel-fusion/projects/<id>/state.json` |
| Qdrant storage | `qdrant-data` named volume | n/a (Qdrant only in compose) |
| Redis | `redis-data` named volume (future use) | n/a |

Backup recommendation: snapshot the `novel-fusion-data` named volume
(Docker) or `rsync -a /home/nf/.novel-fusion /backups/$(date +%F)`
(bare-metal) nightly.

---

## Path D — CI Verification (V1.8 — closes V1.7 Gate #3)

The V1.7 baseline marked Gate #3 (`docker_image_smoke`) as
*"implemented but environment-skipped"* because the local Windows
runner that authored the baseline has no docker daemon.  V1.8 ships a
portable CI smoke script that any docker-enabled worker can run.

### D.1 What the script does

Three steps, with hard fail-fast semantics (`set -euo pipefail`):

1. **Build** — `docker build -t novel-fusion-ci-smoke -f packages/web-monolith/Dockerfile .`
2. **Run** — start the container detached on host port 8765
3. **Probe** — `curl -fsS http://localhost:8765/healthz`, expect `{"status":"ok","version":"…"}`

The script also enforces two size budgets that ADR-0022 §7 R2 promises:

| Budget | Threshold | Source |
|---|---|---|
| Build context size | < 200 MiB | `.dockerignore` + monorepo hygiene |
| Built image size | < 1.5 GiB | Multi-stage build + `python:3.12-slim` + `pip install --no-deps`-style constraints |

### D.2 Run it

From the monorepo root, on any host with a docker daemon:

```bash
bash scripts/ci_docker_smoke.sh
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Build succeeded, image < 1.5 GiB, `/healthz` returned `{"status":"ok",…}` |
| non-zero | Any step failed (daemon missing, build error, image too big, probe failed) |

### D.3 Configuration knobs

All overridable via environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `IMAGE_TAG` | `novel-fusion-ci-smoke` | Image name+tag produced by the build step |
| `CONTAINER_NAME` | `novel-fusion-test` | Container name for the run step |
| `HOST_PORT` | `8765` | Host port mapped to the container's 8765 |
| `BOOT_WAIT_S` | `5` | Seconds to sleep before the `/healthz` probe |
| `MAX_IMAGE_BYTES` | `1610612736` | 1.5 GiB cap from ADR-0022 §7 R2 |
| `FIXTURE_PATH` | `scripts/__fixtures__/web-monolith/docker_smoke.json` | Golden fixture for regression checks |

### D.4 Known limitations

* **Local Windows runners do NOT ship a docker daemon.** Running
  `bash scripts/ci_docker_smoke.sh` on the same Windows box that
  produced V1.7 will exit non-zero at the `docker info` guard with
  `docker daemon unreachable`.  That is the **expected** failure
  mode on a host without docker; the script is designed for Linux
  CI workers (GitHub Actions `ubuntu-latest`, GitLab Linux runners,
  etc.).
* The script does NOT exercise `docker compose up`.  Compose-level
  coverage lives in the manual Path B.3 procedure; automating it
  is out of scope for V1.8 Gate #3 closure.

### D.5 Wiring it into CI

GitHub Actions excerpt (drop into `.github/workflows/novel-fusion-ci.yml`):

```yaml
- name: Docker smoke (Gate #3)
  if: runner.os == 'Linux'
  run: bash scripts/ci_docker_smoke.sh
```

Failure of the step blocks the merge, satisfying Gate #3.

### D.6 Cross-references

- `scripts/ci_docker_smoke.sh` (the script itself)
- `scripts/__fixtures__/web-monolith/docker_smoke.json` (golden fixture)
- `packages/web-monolith/Dockerfile` (the image under test)
- ADR-0022 §7 R2 (the risk register entry this script mitigates)
- `fusion-manifest.json` quality_gates.L5_dims.docker-ci-smoke-script-runs

---

## Path E — S3 + CloudFront + Ed25519 update channel (V1.9 #28)

V1.8 shipped the auto-update scaffolding (manifest fetch + SHA-256
verify + atomic swap) wired to a GitHub Releases endpoint, with rate
limits and no signature verification.  V1.9 promotes the channel to
**production-ready**: an S3 bucket fronted by CloudFront, with Ed25519
manifest signatures pinned to a rotating set of trusted public keys
shipped with each binary release.

### E.1 Why this exists

Three risks from V1.8's GitHub-only channel are closed here:

| Risk | V1.8 mitigation | V1.9 mitigation |
|---|---|---|
| GitHub 60-req/h rate limit on the unauthed API | opt-in `--check-update` only | S3 + CloudFront (no rate limit on a private bucket fronted by OAC) |
| MITM replacing the binary with a valid SHA-256 (collisions / signing key compromise) | none — only SHA-256 of the asset | Ed25519 manifest signature verified **before** any byte is downloaded to disk |
| Operators need a self-hosted / air-gapped update channel | `update_url` override in YAML | Reusable S3 channel — drop your own bucket + CDN in front |

### E.2 One-time AWS setup

#### E.2.1 S3 bucket (private)

```bash
# Pick a region close to the CloudFront edge.
aws s3api create-bucket \
  --bucket novel-fusion-releases \
  --region us-east-1 \
  --create-bucket-configuration LocationConstraint=us-east-1

# Block all public access (CloudFront OAC handles read-only access).
aws s3api put-public-access-block --bucket novel-fusion-releases \
  --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
```

#### E.2.2 IAM policy for `novel-fusion-update-reader`

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowCloudFrontServicePrincipalRead",
      "Effect": "Allow",
      "Principal": { "Service": "cloudfront.amazonaws.com" },
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::novel-fusion-releases/*",
      "Condition": {
        "StringLike": { "AWS:SourceArn": "arn:aws:cloudfront::<account>:distribution/<dist-id>" }
      }
    }
  ]
}
```

The operator's CI service role additionally needs `s3:PutObject` on
the bucket (release publish only — never granted to the binary).

#### E.2.3 CloudFront distribution

1. Origin = the S3 bucket above, with **Origin Access Control (OAC)**
   enabled, signing behavior = `always`, signing protocol = `sigv4`.
2. Viewer protocol policy = `redirect-to-https`, allowed methods =
   `GET, HEAD, OPTIONS` (no PUT — only CloudFront → S3 writes happen
   during publish, from the operator's CI).
3. Cache policy = managed `CachingOptimized` for the binary path
   (`releases/{version}/*`) — immutable per-version; managed
   `CachingDisabled` for `releases/manifest.json` — 60-second TTL is
   enough for human-paced update checks.
4. Price class = `PriceClass_100` (US/EU) by default; switch to
   `PriceClass_All` for global reach.

#### E.2.4 Generate the operator signing keypair (one-off)

```bash
mkdir -p ~/.novel-fusion/trusted_keys
cd ~/.novel-fusion
openssl genpkey -algorithm ed25519 -out operator_signing.key
openssl pkey -pubout -in operator_signing.key \
  -out trusted_keys/release-2026.pub
```

Drop the public key into the trusted-keys directory; the binary's
verifier auto-loads every `*.pub` it finds there.

### E.3 Key rotation (90-day cadence)

1. Generate a new keypair (see E.2.4); copy the **public** key into
   `~/.novel-fusion/trusted_keys/release-YYYY.pub` on every machine
   that runs the binary.
2. Sign the next release with the **new** private key.
3. **After** every client has rolled out (track via telemetry / 30-day
   grace), delete the previous `release-PREV.pub` file from the
   trusted-keys directory.
4. Re-run `release_publish.py --dry-run` to confirm rotated keys are
   honored before the next production publish.

The verifier accepts **any** trusted key (rotation support) so a
manifest signed by either the current or the previous key verifies —
this is what allows a 30-day rotation window without an outage.

### E.4 Publish a release (`scripts/release_publish.py`)

```bash
# Required: the operator's private key (never bundled into the binary).
export NOVEL_FUSION_SIGNING_KEY=/home/ops/.novel-fusion/operator_signing.key

# AWS creds for the operator's CI runner — instance profile preferred.
export NOVEL_FUSION_S3_BUCKET=novel-fusion-releases
export NOVEL_FUSION_S3_ENDPOINT=https://d111111abcdef8.cloudfront.net
export AWS_REGION=us-east-1

# Build + sign + PUT + verify.
python scripts/release_publish.py
```

The script:

1. Reads the version from `packages/web-monolith/pyproject.toml`.
2. Runs `pyinstaller packages/web-monolith/novel-fusion.spec` to
   produce the `.exe`.
3. Computes the SHA-256 of the binary.
4. Signs the manifest body (canonical JSON) with the operator's Ed25519
   private key.
5. `PUT`s the manifest as
   `s3://novel-fusion-releases/releases/manifest.json` (content-type
   `application/json`, cache-control `no-cache`).
6. `PUT`s the binary as
   `s3://novel-fusion-releases/releases/<version>/novel-fusion-windows.exe`
   (content-type `application/octet-stream`, cache-control
   `public, max-age=31536000, immutable`).
7. `HEAD`s the CloudFront URL to confirm the manifest is publicly
   reachable through the OAC.  Non-zero exit on failure.

For local validation without an AWS account, run with `--dry-run` —
the script will build + sign but skip the PUTs.

### E.5 Client-side configuration

The shipped binary defaults to the S3 / CloudFront channel; no
configuration is required for production clients.  For dev / back-compat
use the `--update-source` CLI flag or set it in `updater.yaml`:

```yaml
# ~/.novel-fusion/updater.yaml
update_source: s3            # default; production-ready
s3_bucket: novel-fusion-releases
s3_endpoint_url: https://d111111abcdef8.cloudfront.net

# Optional: pin to a specific set of trusted keys.
# (Default: every *.pub under ~/.novel-fusion/trusted_keys/.)
# manifest_public_keys:
#   - /home/nf/.novel-fusion/trusted_keys/release-2026.pub
```

Switch back to V1.8 GitHub behavior with:

```bash
./novel-fusion.exe --update-source github --check-update
```

### E.6 Security guarantees

* **No AWS credentials bundled into the binary.**  Reads from
  `~/.novel-fusion/aws_credentials`, env vars (`AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`), or the ambient AWS provider chain.
* **Manifest signature verified before any byte of binary is
  downloaded** — defense in depth: a tampered manifest URL never
  reaches the downloader.
* **Key rotation is a zero-downtime operation** thanks to verifier's
  "accept any" semantics on the trusted-key list.
* **Backwards compatible with V1.8** — V1.8 clients use the legacy
  GitHub path via `--update-source github`; both paths can be served
  simultaneously during the V1.9 cutover.

### E.7 Cross-references

- ADR-0022 §7 R3 (the V1.8 risk register entry this path closes)
- `packages/web-monolith/src/web_monolith/updater/s3_source.py`
- `packages/web-monolith/src/web_monolith/updater/manifest_signer.py`
- `packages/web-monolith/src/web_monolith/updater/checker.py`
- `packages/web-monolith/tests/test_updater_s3.py`
- `scripts/release_publish.py`
- `fusion-manifest.json` quality_gates.L5_dims.s3-update-source-fetches-manifest

### E.8 Multi-region failover (V2.0 #31 `multiregion_s3_failover`)

V1.9 ships a single-region S3 channel.  V2.0 #31 extends the channel
to **three S3 regions** fronted by independent CloudFront
distributions: us-east-1 (primary), eu-west-1, ap-northeast-1.  Each
region has its own bucket (`novel-fusion-releases`, `-eu`, `-jp`) and
its own signed manifest.  When a region goes 5xx, times out, or
returns a bad signature the client opens a per-region circuit
breaker and falls through to the next region inside the same
`--check-update` call -- the user never notices a regional outage.

#### E.8.1 Why this exists

| Risk from V1.9 single-region channel | V2.0 #31 mitigation |
|---|---|
| Single region outage (us-east-1) prevents the auto-update channel from serving the latest manifest for the duration of the outage. | Three independent regions; circuit-breaker failover so the client degrades to the next healthy region within the same update-check call. |
| Operator-side single-region accidental deletion (`s3 rm --recursive` on the bucket). | Three buckets; an operator-side wipe only affects one region while the other two keep serving. |
| Regional compliance (EU GDPR data-residency requirements prefer eu-west-1). | Per-region manifest URL: the client always fetches the manifest from its chosen region, and a multi-region manifest's `url` field points at the binary in the same region. |

#### E.8.2 One-time AWS setup (per-region)

For each of the three regions, repeat the single-region setup with the
bucket + distribution location:

```bash
# us-east-1 (primary)
aws s3api create-bucket --bucket novel-fusion-releases --region us-east-1
aws s3api put-public-access-block --bucket novel-fusion-releases --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

# eu-west-1
aws s3api create-bucket --bucket novel-fusion-releases-eu --region eu-west-1 \
  --create-bucket-configuration LocationConstraint=eu-west-1
aws s3api put-public-access-block --bucket novel-fusion-releases-eu --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

# ap-northeast-1
aws s3api create-bucket --bucket novel-fusion-releases-jp --region ap-northeast-1 \
  --create-bucket-configuration LocationConstraint=ap-northeast-1
aws s3api put-public-access-block --bucket novel-fusion-releases-jp --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
```

For each of the three buckets, attach a matching IAM policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowCloudFrontServicePrincipalRead",
      "Effect": "Allow",
      "Principal": { "Service": "cloudfront.amazonaws.com" },
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::<bucket-name>/*",
      "Condition": {
        "StringLike": { "AWS:SourceArn": "arn:aws:cloudfront::<account>:distribution/<dist-id>" }
      }
    }
  ]
}
```

(Replace `<bucket-name>` with `novel-fusion-releases`, `...-eu`, or
`...-jp`; replace `<dist-id>` with the matching CloudFront
distribution ARN.)  Three CloudFront distributions (or one global
distribution with **origin group** failover) follow the E.2.3 recipe.

For the operator-side publishing IAM role, grant `s3:PutObject` on
**all three** bucket ARNs (`arn:aws:s3:::<bucket>/*`); the release
script does three sequential PUTs.

#### E.8.3 Client-side configuration

The shipped binary defaults to the V2.0 `s3-multiregion` channel; no
configuration is required for production clients.

```yaml
# ~/.novel-fusion/updater.yaml  (V2.0 defaults shown; rarely overridden)
update_source: s3-multiregion
s3_regions:
  - us-east-1
  - eu-west-1
  - ap-northeast-1
s3_buckets:
  us-east-1: novel-fusion-releases
  eu-west-1: novel-fusion-releases-eu
  ap-northeast-1: novel-fusion-releases-jp
s3_endpoint_overrides:
  us-east-1: https://d111111abcdef8.cloudfront.net
  eu-west-1: https://d222222abcdef8.cloudfront.net
  ap-northeast-1: https://d333333abcdef8.cloudfront.net
region_fail_threshold: 3          # consecutive failures -> OPEN
region_retry_after_s: 300         # seconds before re-attempting
```

Switch back to the V1.9 single-region channel with `--update-source s3`,
or to the V1.8 GitHub fallback with `--update-source github`.

#### E.8.4 Circuit breaker

Per-region failure tracking lives in `~/.novel-fusion/circuit_breaker.json`:

```json
{
  "schema_version": 1,
  "regions": {
    "us-east-1": {
      "failures": 3,
      "opened_at": 1720070000.0,
      "open_until": 1720070300.0
    }
  }
}
```

After `region_fail_threshold` (3) consecutive failures in a region the
breaker opens for `region_retry_after_s` (300s) seconds; the client
skips the region entirely during the window.  Once the window
elapses the next probe acts as a half-open check -- a successful
fetch closes the breaker and resets the counter; a failed fetch
re-opens it for another `region_retry_after_s` window.

State is **persisted to disk** on every transition so a binary
restart does not immediately re-attempt a known-dead region.

#### E.8.5 Publisher (`scripts/release_publish.py`)

The V2.0 publisher uploads the manifest + binary to **all three
regions by default** (one signed manifest + binary each, with the
per-region URL baked into each manifest's `url` field so multi-region
clients always download from the closest healthy bucket):

```bash
# Full publish to all 3 regions.
python scripts/release_publish.py

# Smoke-test a single region before rollouts.
python scripts/release_publish.py --regions us-east-1 --dry-run
python scripts/release_publish.py --regions eu-west-1

# Re-publish only the regions that just came back from an outage.
python scripts/release_publish.py --regions us-east-1
```

Each region gets its own `--regions` retry loop (3 attempts,
linear 1.5s backoff) before it is marked down.  Exit codes:

| Code | Meaning |
|---|---|
| `0` | All target regions published and verified |
| `2` | Operator signing key missing or invalid |
| `3` | Publish failed in **all** target regions (CI should fail) |
| `4` | Partial publish (some regions OK, some failed -- operator can re-run with `--regions` on the failed set) |

#### E.8.6 Failure-mode matrix

| Region 1 | Region 2 | Region 3 | Client behaviour |
|---|---|---|---|
| OK | OK | OK | Region 1 wins (priority order); fetch_manifest returns; no breaker activity |
| 5xx | OK | OK | Region 1 breaker increments; region 2 succeeds; breaker for region 1 sees 1 failure, not yet OPEN |
| DOWN (3x 5xx) | OK | OK | Region 1 breaker OPEN (300s); region 2 wins |
| DOWN (3x 5xx) | DOWN (3x 5xx) | OK | Region 3 wins (only fallback left) |
| DOWN | DOWN | DOWN | All 3 breakers OPEN; `--check-update` returns `None`; CLI prints "no update available"; client stays on current version |
| bad signature (other regions OK) | OK | OK | Region 1 breaker increments; region 2 succeeds (manifest verifies there) |
| any | CloudFront 403 | any | Network-side failure: region breaker increments; next region takes over |
| Bad bucket config (CF 404 on all 3) | -- | -- | Every region fails the manifest fetch; breakers trip; `--check-update` returns `None`; logged WARNING; next check after `region_retry_after_s` probes again |

#### E.8.7 Cross-references

- `packages/web-monolith/src/web_monolith/updater/s3_source.py` (RegionCircuitBreaker + MultiRegionS3UpdateSource)
- `packages/web-monolith/src/web_monolith/updater/checker.py` (`_build_source` dispatch)
- `packages/web-monolith/src/web_monolith/updater/__main__.py` (`--update-source s3-multiregion`)
- `packages/web-monolith/tests/test_updater_multiregion.py` (7+ tests covering failover + circuit breaker + signature per region + publisher)
- `scripts/release_publish.py` (multi-region publish with `--regions`)
- `fusion-manifest.json` quality_gates.L5_dims (`multiregion-fallback-on-5xx`, `circuit-breaker-opens-after-3-failures`, `circuit-breaker-recovers-after-retry`, `multiregion-signature-verifies-per-region`, `release-publish-uploads-to-all-regions`)

---

## Path F — Prometheus + Grafana observability stack (V1.9 #29)

V1.9 ships a turn-key observability stack alongside the monolith: 13
Prometheus metric families covering the WS EventBus, Redis bus,
publishing pipeline (PDF / EPUB / TTS / cover), L5 quality gate, L2
persistence, and L3 commit gate.  The `docker-compose.yml` now
includes two extra services — `prometheus` (v2.54.0) and `grafana`
(11.2.0) — that auto-load dashboards + alert rules on first boot.

### F.1 What runs where

| Service | Port (host) | Purpose |
|---|---|---|
| `prometheus` | 9090 | Scrapes `web:8000/metrics` every 15s; 15-day TSDB retention |
| `grafana`    | 3000 | Auto-provisions Prometheus datasource + novel-fusion dashboard |

The `/metrics` endpoint on the monolith is gated by the
`X-Metrics-Token` header when `METRICS_TOKEN` is set (production
default); unset = open (dev).

### F.2 Bring it up

```bash
# From packages/web-monolith/
docker compose -p novel-fusion up -d prometheus grafana
```

Wait ~30s for Grafana to finish provisioning, then open
<http://localhost:3000> (default `admin` / `${GRAFANA_ADMIN_PASSWORD:-admin}`).
The **Novel-Fusion Overview** dashboard appears under the
`novel-fusion` folder with 11 panels wired to the Prometheus
datasource — no manual import step required.

### F.3 What the dashboard shows

| Panel | Source metric | Use |
|---|---|---|
| WS EventBus Rate | `rate(ws_events_emitted_total[5m])` | Per-kind emit fan-out |
| WS Delivery Latency | `histogram_quantile(0.95, ws_event_delivery_latency_seconds)` | Target < 100ms |
| Publishing Pipeline P95 | `publishing_pipeline_duration_seconds` heatmap | PDF/EPUB/TTS p95 |
| Quality Gate Verdicts | `quality_gate_verdicts_total` | Clean/revise/block ratio |
| L3 Commit Duration | `histogram_quantile(l3_commit_duration_seconds)` | Target p95 < 5s |
| Redis Bus Activity | `redis_bus_publish_total` / `redis_bus_subscribe_total` | Pub/sub liveness |
| L2 Persistence Latency | `l2_persistence_duration_seconds` | state.json r/w |
| Cover Cache Hit Rate | `cover_cache_hits_total / cover_fetcher_calls_total` | Reuse ratio |
| WS Queue Depth | `ws_queue_depth{project_id,chapter_id}` | Stuck-consumer detection |
| Alert Status | Prometheus alertmanager state | Wired alerts |

### F.4 Alert rules

Five alerts auto-load from `dashboards/alerts.yml`:

| Alert | Trigger | Window |
|---|---|---|
| `WSQueueDepthTooHigh` | `max(ws_queue_depth) > 1000` | 5m |
| `L3CommitTooSlow` | p95 `l3_commit_duration_seconds > 5s` | 10m |
| `RedisBusDisconnected` | `redis_bus_publish = 0 && ws_events_emitted > 0` | 1m |
| `PublishingPipelineFailure` | `rate(publishing_events_total{success="false"}[5m]) > 0.1` | 5m |
| `QualityGateBlockStorm` | `rate(quality_gate_verdicts_total{verdict="block"}[5m]) > 1.0` | 5m |

The Prometheus container is wired with `rule_files:
/etc/prometheus/alerts.yml` so the rules evaluate every 30s; they
appear as **inactive** in Grafana's alert list panel until a threshold
crosses.  Wiring to ops Slack / PagerDuty is via the Alertmanager
block — *not* implemented in V1.9; operators add the block when they
deploy Alertmanager alongside the stack.

### F.5 Slack / PagerDuty wiring (documented, not implemented)

To send alerts to a Slack `#alerts-novel-fusion` channel, deploy
Alertmanager (one extra container in the compose file) with the
following snippet:

```yaml
alertmanager:
  image: prom/alertmanager:v0.27.0
  ports:
    - "9093:9093"
  volumes:
    - ./alertmanager.yml:/etc/alertmanager/alertmanager.yml:ro
  command:
    - "--config.file=/etc/alertmanager/alertmanager.yml"

# alertmanager.yml
route:
  receiver: 'slack-novel-fusion'
receivers:
  - name: 'slack-novel-fusion'
    slack_configs:
      - api_url: '${SLACK_WEBHOOK_URL}'   # set in .env
        channel: '#alerts-novel-fusion'
        send_resolved: true
```

Then add `alerting:` and `alertmanagers:` stanzas to `prometheus.yml`
pointing at `alertmanager:9093`.  V1.9 ships the alert rules; the
notification fan-out is the operator's responsibility (per ADR-0026
§3.4 — `webhook_url` documented but intentionally not wired into the
core stack).

### F.6 Configuration knobs

| Env var | Default | Purpose |
|---|---|---|
| `METRICS_ENABLED` | `false` | Master switch — opt-in to recording metrics |
| `METRICS_TOKEN` | _(unset)_ | When set, `/metrics` requires `X-Metrics-Token` header |
| `GRAFANA_ADMIN_PASSWORD` | `admin` | Admin password for the Grafana container |

### F.7 Known limitations

* Metrics are off by default — operators MUST set `METRICS_ENABLED=1`
  in the compose env or the dashboard stays empty.
* The `/metrics` endpoint shares the FastAPI process with the WS
  handler.  Scrape cost is sub-5ms per request (just `generate_latest`
  over a small registry) so the 15s scrape interval is safe; tightening
  below 10s would violate the V1.9 mandate and risk stampeding small
  Prometheus instances.

### F.8 Cross-references

- ADR-0026 §3 (the observability contract this path implements)
- `packages/web-monolith/src/web_monolith/observability/metrics.py`
- `packages/web-monolith/src/web_monolith/observability/__init__.py`
- `packages/web-monolith/dashboards/alerts.yml`
- `packages/web-monolith/dashboards/novel-fusion-overview.json`
- `packages/web-monolith/grafana-provisioning/`
- `packages/web-monolith/tests/test_metrics.py` (21 regression tests)
- `fusion-manifest.json` quality_gates.L5_dims.metrics-emit-on-ws-events

---

## Path G — SSO + RBAC + per-project quotas (V2.1 task J)

V2.1 task J ships the **identity layer** (OIDC + SAML providers behind
a single `AuthMiddleware`), the **role-based access control** (global
`Role` + per-project `ProjectRole`), the **SQLite-backed membership
registry**, and the **per-project quota checker** that reads
`~/.novel-fusion/quotas.yaml` and rolls up `store_bytes` from the L2
adapter's project directory.

### G.1 OIDC provider (Auth0 / Okta / Keycloak)

Set `AUTH_PROVIDER=oidc` and provide the four required endpoints:

```bash
export AUTH_PROVIDER=oidc
export OIDC_CLIENT_ID=<your-client-id>
export OIDC_CLIENT_SECRET=<your-client-secret>
export OIDC_AUTHORIZATION_ENDPOINT=https://<tenant>/authorize
export OIDC_TOKEN_ENDPOINT=https://<tenant>/oauth/token
export OIDC_JWKS_URI=https://<tenant>/.well-known/jwks.json
# Optional — required for API-mode IdPs (Auth0, Okta API audience):
export OIDC_AUDIENCE=https://api.novel-fusion.example
# Optional — defaults to "openid profile email":
# export OIDC_REDIRECT_URI=https://app.novel-fusion.example/auth/callback
```

`OIDCProvider.authorize_redirect(state, code_verifier)` builds the
**Authorization Code Flow + PKCE** redirect URL with
`code_challenge_method=S256`.  The SPA stores `state` + `code_verifier`
in `sessionStorage`, then `window.location`s to the returned URL; the
callback posts the `code` + `code_verifier` back to `/auth/oidc/callback`
which exchanges them for tokens and writes a `nf_session` cookie
mirroring the local-dev shape (`<user_id>:<email>:<role1,role2>`).

The bearer-token verifier validates the JWT against the JWKS endpoint
on every request (RS256 + key cache with 1h TTL).

### G.2 SAML SP-initiated SSO

```bash
export AUTH_PROVIDER=saml
export SAML_SP_ENTITY_ID=https://app.novel-fusion.example/saml
export SAML_ACS_URL=https://app.novel-fusion.example/saml/acs
export SAML_IDP_ENTITY_ID=https://idp.example/saml/metadata
export SAML_IDP_SSO_URL=https://idp.example/saml/sso
export SAML_IDP_X509_CERT="-----BEGIN CERT-----\n...\n-----END CERT-----"
```

The IdP metadata XML is imported by `SAMLProvider.__init__`; production
deploys should also enable **NTP / chrony** on every SP and IdP host so
`NotBefore` / `NotOnOrAfter` (default 60s window) never rejects a valid
assertion.  See the runbook for the Prometheus alert that pages the
on-call when `node_timex_offset_seconds` > 30.

### G.3 `quotas.yaml` schema

The quota checker reads `~/.novel-fusion/quotas.yaml` on first call and
caches the parsed config for the process lifetime.  Override the path
with `NOVEL_FUSION_QUOTAS_YAML` for testing.

```yaml
default:
  max_chapters: 100                # lifetime per project
  max_llm_calls_per_day: 1000      # rolls over at UTC midnight
  max_storage_bytes: 104857600     # 100 MiB, rolled up from L2 dir
  max_published_runs_per_day: 50   # rolls over at UTC midnight

projects:
  flagship-novel:
    max_chapters: 250
    max_storage_bytes: 1073741824  # 1 GiB

  micro-fiction:
    max_chapters: 12
    max_llm_calls_per_day: 50
```

A quota of `-1` (the default) means **unlimited** — the checker still
records the consumption so tightening the config later sees the
existing usage.  Over-limit requests raise `QuotaExceededError` which
the route maps to **HTTP 429** with a body like:

```json
{
  "detail": "quota exceeded",
  "project_id": "flagship-novel",
  "action": "commit_chapter",
  "quota": "max_chapters",
  "remaining": 0,
  "limit": 250,
  "reset_at": null
}
```

`store_bytes` is **not** a counter — it walks
`<PROJECTS_ROOT>/<project_id>/` and sums file sizes on every check, so
deleting chapters reclaims budget immediately.  Tests inject a stub
`l2_adapter` to bypass the disk walk.

### G.4 Membership administration

The membership table lives at `~/.novel-fusion/membership.db` (override
with `NOVEL_FUSION_MEMBERSHIP_DB`).  Per-project roles are
**OWNER / CONTRIBUTOR / VIEWER**, and a single user can hold multiple
roles on the same project (e.g. OWNER + VIEWER).

CLI administration (no UI in V2.1 — use SQL or the API):

```bash
sqlite3 ~/.novel-fusion/membership.db \
  "INSERT INTO project_memberships (user_id, project_id, role, granted_at)
   VALUES ('alice', 'flagship-novel', 'OWNER', strftime('%Y-%m-%dT%H:%M:%SZ','now'));"
```

Or via the Python API (used by the create-project route to auto-seed
OWNER on the creator):

```python
from web_monolith.auth.membership import MembershipRegistry
from web_monolith.auth.models import ProjectRole

reg = MembershipRegistry()
reg.grant("alice", "flagship-novel", ProjectRole.OWNER)
reg.revoke("alice", "flagship-novel", ProjectRole.CONTRIBUTOR)  # drop one role
reg.revoke("alice", "flagship-novel")                            # drop all roles
```

GDPR-forget (`POST /gdpr/forget/{user_id}`) calls
`MembershipRegistry.remove_user(user_id)` which drops the user from
every project they belong to and returns the sorted list of
`project_id`s they were removed from.

### G.5 Global role vs project role cheat sheet

| Endpoint | Auth requirement |
|---|---|
| `POST /projects` | `Role.AUTHOR` (or higher) |
| `DELETE /projects/{id}` | `Role.ADMIN` OR `ProjectRole.OWNER` on `{id}` |
| `POST /chapters/{id}/commit` | `ProjectRole.CONTRIBUTOR` on the project_id in the body |
| `GET  /quality/review` | any authenticated user |
| `POST /quality/approve` | `Role.REVIEWER` |
| `POST /agents/{name}/invoke` | `Role.EDITOR` |
| `GET  /state` | any authenticated user |
| `POST /state/rollback` | `Role.ADMIN` |
| `POST /gdpr/forget/{id}` | `Role.ADMIN` |
| `GET  /gdpr/export/{id}` | `Role.ADMIN` OR self |

`Role.ADMIN` always **bypasses** the project-role check
(`allow_admin=True` on `require_project_role`) so an operator can drop
a misbehaving project without first granting themselves OWNER.

### G.6 Cross-references

* ADR-0028 (V2.1 final) — the close-out ADR that captures the
  SSO + RBAC + quota interlock.
* `fusion-manifest.json` `risk.scenarios` `R-WEB-V21-003 .. -005` —
  the OIDC-outage / SAML-clock-skew / quota-reset-race scenarios
  documented above.
* `docs/runbooks/oidc-outage.md` — step-by-step degradation runbook.

---

## Path H — Audit log + GDPR endpoints (V2.1 task K)

V2.1 task K ships the **append-only audit log** and the **GDPR
right-to-be-forgotten** REST endpoints.  Every successful route
action emits one `AuditEvent`; every 403 from the RBAC layer emits an
`RBAC_DENY` row.  GDPR-forget redacts PII in place rather than
deleting rows so the audit chain (event `id` + `ts`) survives.

### H.1 Storage

| Path | Container mount | Bare-metal |
|---|---|---|
| `audit.db` | `/home/nf/.novel-fusion/audit.db` | `/home/nf/.novel-fusion/audit.db` |
| `audit.db-wal` | same dir (WAL sidecar) | same dir |
| Nightly backup | `/home/nf/.novel-fusion/backups/audit-YYYY-MM-DD.db` | same |

The store opens with **WAL mode** (`PRAGMA journal_mode=WAL`) so
committed events survive a crash mid-write and concurrent readers
never block the writer.  Override the default path with the
`NOVEL_FUSION_AUDIT_DB` environment variable (used by the docker-compose
volume bind-mount and by integration tests under `tmp_path`).

### H.2 GDPR endpoints

All three endpoints live under the `/gdpr` prefix; the RBAC contract
is intentionally decoupled from the V2.1-J auth subsystem so this path
is testable without a SAML stack:

| Endpoint | Method | Auth | Behaviour |
|---|---|---|---|
| `/gdpr/export/{user_id}` | GET | ADMIN role OR `user_id == caller.id` | Returns `{user_id, audit_event_count, project_memberships[], audit_events[]}` |
| `/gdpr/forget/{user_id}` | POST | ADMIN role | Redacts `actor_email` to `[REDACTED]` + clears `ip_address` on every audit row tied to `user_id`; drops user from project memberships. Emits a `FORGET_USER` audit event recording the redacted count. |
| `/gdpr/audit/{user_id}`  | GET | ADMIN role | Transparency endpoint — returns the count of audit events tied to a user without leaking content. |

Identity is resolved from request headers (`X-User-Id`, `X-User-Roles`)
which the V2.1-J OIDC middleware sets; a dev fallback accepts
`?as_user=` + `?as_roles=` query params.

### H.3 Daily cron (SQLite VACUUM + integrity check)

```cron
# /etc/cron.d/novel-fusion-audit
30 3 * * * nf /opt/novel-fusion/.venv/bin/python -c "
import sqlite3, shutil, datetime, pathlib
db = pathlib.Path.home() / '.novel-fusion' / 'audit.db'
if not db.exists(): exit(0)
# 1. integrity check — bail loud on corruption.
with sqlite3.connect(str(db)) as c:
    r = c.execute('PRAGMA integrity_check').fetchone()[0]
    if r != 'ok':
        raise SystemExit(f'audit.db integrity_check failed: {r!r}')
# 2. nightly backup.
backup_dir = pathlib.Path.home() / '.novel-fusion' / 'backups'
backup_dir.mkdir(parents=True, exist_ok=True)
shutil.copy2(str(db), str(backup_dir / f'audit-{datetime.date.today():%Y-%m-%d}.db'))
# 3. WAL checkpoint + VACUUM (reclaim disk after long-running writes).
with sqlite3.connect(str(db)) as c:
    c.execute('PRAGMA wal_checkpoint(TRUNCATE);')
    c.execute('VACUUM;')
" >> /var/log/novel-fusion-audit.log 2>&1
```

The cron runs at 03:30 local time — well outside the 09:00 EU + 22:00
US peak commit windows — so the VACUUM lock contention with the
writer is minimal.  Operators wanting a tighter RPO can replace the
nightly `cp` with a streaming `sqlite3 .backup` invocation.

### H.4 Right-to-be-forgotten UX

1. **Self-service** — a logged-in user navigates to **Settings →
   Privacy → Download my data**.  The frontend POSTs to
   `/gdpr/export/{self.id}` and offers a JSON download.
2. **Admin dashboard** — admins see a **Forgotten Users** tab listing
   every `FORGET_USER` audit event with its `redacted_count`.  A red
   **Forget User** button on any user profile triggers a confirmation
   modal.
3. **Email confirmation** — for compliance, the admin's confirmation
   modal sends a one-time token to the user's last-known email (via
   the V1.8 cover-scheduler SMTP relay).  The token is required in
   the POST body as `?confirm=<token>` so an attacker who hijacks the
   admin session cannot silently execute the forget.
4. **Orphaned projects** — if the forgotten user was the sole owner of
   one or more projects, the forget response's
   `project_memberships_removed` list contains the project IDs and the
   admin dashboard surfaces a "**X project(s) now have no owner**"
   warning so the auditor role can re-assign within the 30-day grace
   window.  See `fusion-manifest.json` risk `R-WEB-V21-002`.
5. **Retention** — redacted audit rows are kept for **7 years** to
   satisfy financial-record retention requirements; PII is gone but
   the chain (`id` + `ts` + `actor_id`) remains queryable for
   compliance forensics.

### H.5 Backup + restore

```bash
# Operator: snapshot before a GDPR-forget or release publish.
sqlite3 ~/.novel-fusion/audit.db ".backup /var/tmp/audit-snapshot.db"

# Operator: restore from the most recent nightly backup.
cp ~/.novel-fusion/backups/audit-2026-07-04.db ~/.novel-fusion/audit.db
systemctl restart novel-fusion-web
```

The `.backup` command is online-safe — it does NOT lock writers and
captures a consistent point-in-time snapshot.

### H.6 Cross-references

- `packages/web-monolith/src/web_monolith/audit/` (the module)
- `packages/web-monolith/src/web_monolith/routes/gdpr.py` (REST surface)
- `packages/web-monolith/tests/test_audit.py` (8 store + emitter + route tests)
- `packages/web-monolith/tests/test_gdpr.py` (6 endpoint tests)
- `fusion-manifest.json` quality_gates.L5_dims (`audit-event-recorded-on-every-action` through `audit-emits-on-quota-exceeded`)
- `fusion-manifest.json` risk (`R-WEB-V21-001` corruption, `R-WEB-V21-002` orphaned projects)

---

## Path J — External IdP integration (V2.3 task 2)

V2.3 task 2 ships **production OIDC + JIT provisioning** for three
external identity providers: **Okta**, **Auth0**, and **Azure AD /
Azure AD B2C**.  The V2.1 `LocalProvider` / generic OIDCProvider /
SAMLProvider remain working — `AUTH_PROVIDER=local` is still the dev
fallback and the test-suite baseline.

### J.1 IdP configuration overview

`web_monolith.auth.config.IdPConfig` reads from the following env vars
(or a file-backed secret path for `IDP_CLIENT_SECRET_PATH` /
`IDP_WEBHOOK_SHARED_SECRET_PATH` so the secret never appears in
`/proc/<pid>/environ`):

| Env var | Default | Purpose |
|---|---|---|
| `IDP_PROVIDER` | `local` | One of `okta` / `auth0` / `azure_ad` |
| `IDP_ISSUER_URL` | `""` | Tenant URL — e.g. `https://dev-12345.okta.com` |
| `IDP_CLIENT_ID` | `""` | SPA application id |
| `IDP_CLIENT_SECRET` | `""` | Optional (Okta SPA + Azure SPA use PKCE-only) |
| `IDP_CLIENT_SECRET_PATH` | `""` | File path for the client secret (preferred) |
| `IDP_AUDIENCE` | `""` | API audience (Auth0 / Okta API mode) |
| `IDP_REDIRECT_URI` | `""` | `https://app.novel-fusion.example/auth/callback` |
| `IDP_SCOPES` | `openid,profile,email,groups` | OAuth scopes |
| `IDP_ADMIN_GROUP` | `novel-fusion-admins` | Group name that maps to `Role.ADMIN` |
| `IDP_CLOCK_SKEW_TOLERANCE_S` | `300` | Default 5 min — see §J.5 |
| `IDP_JWKS_ROTATION_S` | `21600` | Default 6h JWKS re-poll |
| `IDP_SCIM_WEBHOOK_ENABLED` | `false` | Toggle the `/auth/scim/webhook` receiver |
| `IDP_WEBHOOK_SHARED_SECRET` | `""` | HMAC-SHA256 secret for the SCIM webhook |
| `IDP_WEBHOOK_SHARED_SECRET_PATH` | `~/.novel-fusion/scim_webhook_secret` | File-backed path (preferred) |
| `IDP_M2M_CLIENT_ID` / `IDP_M2M_CLIENT_SECRET` / `IDP_M2M_AUDIENCE` | `""` | Okta SCIM / Auth0 Management API M2M |
| `AZURE_TENANT_ID` | `""` | Azure tenant id (default `common`) |
| `AZURE_B2C_USER_FLOW` | `""` | When set, switches to B2C authority |

The config dataclass is the **single source of truth** for these
settings — the OktaProvider / Auth0Provider / AzureADProvider read
from `IdPConfig` (not directly from `os.environ`) so unit tests can
inject explicit values via the dataclass constructor.

### J.2 Okta setup

1. **Create the SPA application** in Okta admin:
   * Applications → Create App Integration → **OIDC - OpenID Connect**
   * Sign-in redirect URI: `https://app.novel-fusion.example/auth/callback`
   * Sign-out redirect URI: `https://app.novel-fusion.example/auth/logout`
   * Grant types: **Authorization Code (with PKCE)**
   * Group claim: add a `groups` claim with a regex filter (e.g.
     `.*` for testing; in production filter to `novel-fusion-.*`).

2. **Assign groups** to the app:
   * `novel-fusion-admins` → ADMIN
   * `novel-fusion-editors` → EDITOR
   * `novel-fusion-reviewers` → REVIEWER
   * `novel-fusion-authors` → AUTHOR

3. **SCIM provisioning** (optional, for de-provisioning when users
   leave the IdP):
   * Applications → your app → **Provisioning** → Integration: **SCIM**
   * SCIM connector base URL:
     `https://app.novel-fusion.example/auth/scim`
   * Credentials: use the M2M token issued by Okta's API → Tokens
     (`api://<your-server>/v1/token`); set `IDP_M2M_CLIENT_ID` /
     `IDP_M2M_CLIENT_SECRET` in the web-monolith env.

4. **Wire the env vars** (see J.1 for the full list) and set
   `AUTH_PROVIDER=okta`.  `IDP_ISSUER_URL` is the Okta tenant URL
   (`https://<tenant>.okta.com` or `https://dev-<n>.okta.com`).

### J.3 Auth0 setup

1. **Create a Regular Web Application** (Auth0 dashboard →
   Applications → Create Application):
   * Type: **Regular Web Applications**
   * Allowed Callback URLs:
     `https://app.novel-fusion.example/auth/callback`
   * Allowed Logout URLs: `https://app.novel-fusion.example/`
   * Token Authentication: **RS256**.

2. **Custom claims** (Auth0 Actions):
   * Add an Action on the `post-login` trigger that emits
     `https://novel-fusion.app/roles` from the user's
     `app_metadata.roles` array.  The V2.3 `_claim_roles_from_payload`
     helper merges this namespaced claim with the standard `groups`
     claim so the JIT provisioner resolves the same set of local roles
     regardless of which IdP surface the claim lives on.

3. **Management API token** (for user CRUD / SCIM):
   * APIs → Auth0 Management API → **Machine to Machine Applications** →
     authorize the SPA app, grant the `read:users` + `update:users` +
     `create:users` scopes.
   * Copy the access token into `IDP_M2M_CLIENT_SECRET` (or the file
     path variant).

4. **Wire the env vars** and set `AUTH_PROVIDER=auth0`.
   `IDP_ISSUER_URL` is `https://<tenant>.auth0.com` (trailing slash is
   preserved in the discovery cache key; the token's `iss` claim must
   match).

### J.4 Azure AD / Azure AD B2C setup

1. **App registration** (Azure Portal → Microsoft Entra ID → App
   registrations → New registration):
   * Name: `novel-fusion-web`
   * Redirect URI: `SPA` →
     `https://app.novel-fusion.example/auth/callback`
   * Account types: **Accounts in this organizational directory only**
     (single-tenant) or **Multitenant** for B2B.

2. **Client secret** (Certificates & secrets → New client secret) →
   copy into `IDP_CLIENT_SECRET_PATH` file.

3. **Group claims** (Token configuration → Add groups claim):
   * Select **Security groups** + **Cloud-only groups** (for SSO
     groups, see [Configure group claims for apps using Azure AD
     groups](https://learn.microsoft.com/azure/active-directory/hybrid/how-to-connect-fed-group-claims)).
   * Optionally emit groups in the `roles` claim (newer convention).

4. **Azure AD B2C** (when using B2C):
   * Set `AZURE_B2C_USER_FLOW` to the user-flow name (e.g.
     `B2C_1_signupsignin`) — the provider's `authority()` then returns
     the B2C endpoint on `b2clogin.com` instead of
     `login.microsoftonline.com`.

5. **Wire the env vars** and set `AUTH_PROVIDER=azure_ad`.
   `AZURE_TENANT_ID` is the directory id (or `common` for
   multi-tenant).

### J.5 SCIM webhook + shared secret rotation

* **Webhook URL**:
  `https://app.novel-fusion.example/auth/scim/webhook`
  (mount the SCIM receiver in `web_monolith.auth.jit.handle_scim_event`).
* **Signature header**: `X-SCIM-Signature: <hex(HMAC-SHA256(secret, body))>`.
  Verified via `hmac.compare_digest` (constant-time) — a missing or
  wrong signature returns **HTTP 401** without inspecting the body.
* **Shared secret**: file-backed via
  `IDP_WEBHOOK_SHARED_SECRET_PATH` (default
  `~/.novel-fusion/scim_webhook_secret`).  The path is operator-only
  readable; never commit the secret to git.
* **Rotation cadence**: **90 days** (matches the Ed25519 manifest
  signing-key rotation in Path E.3).  The rotation procedure:
  1. Generate a new 32+ byte secret: `openssl rand -hex 32 > ~/.novel-fusion/scim_webhook_secret.new`
  2. Update the IdP's webhook secret (Okta → Provisioning → Integration
     → click the **Rotate** button; Auth0 → custom Action secret).
  3. `mv ~/.novel-fusion/scim_webhook_secret.new ~/.novel-fusion/scim_webhook_secret`
  4. Reload the web-monolith process (SIGHUP-style — the secret is
     read on every webhook call, not cached).

### J.6 IdP clock skew tolerance

The default `IDP_CLOCK_SKEW_TOLERANCE_S=300` (5 minutes) matches the
industry-standard OAuth 2.0 default (RFC 6749 §4.1.4) and the SAML
NotBefore/NotOnOrAfter window of 60s.  The provider rejects any
token whose `auth_time` claim is more than 300s ahead of OR behind
the local clock — a strong signal of clock-drift on either the SP
or the IdP.

For environments with NTP-managed clocks, **300s is plenty of
slack**; tighten to 60s with `IDP_CLOCK_SKEW_TOLERANCE_S=60` if your
operator contract demands it.  The Prometheus alert from Path G.2
(`node_timex_offset_seconds > 30`) is still the canary for
clock-drift in general.

### J.7 Migration from LocalProvider

When flipping `AUTH_PROVIDER` from `local` to a production IdP, use
`web_monolith.auth.migration.import_from_local_csv` to bulk-export
the existing user base into an IdP-ready manifest:

```bash
python -c "
from web_monolith.auth.migration import import_from_local_csv
print(import_from_local_csv(
    '~/legacy-users.csv',
    provider='okta',
    output_dir='~/.novel-fusion/migration/',
))
"
```

The CSV header must include at least `email` + `display_name` (or
`first_name` / `last_name`); the optional `groups` column maps to
the IdP group name.  The function writes
`~/.novel-fusion/migration/<batch_id>.json` — feed that file to
Okta's "Import Users from CSV" UI, or `auth0 users import` for
Auth0, or the Azure AD Graph `bulkCreate` API.

After the import completes, the existing local users can log in via
the IdP for the first time; `JITProvisioner` creates the local row
on the fly (idempotent on `provider + provider_sub`).

### J.8 Cross-references

* `src/web_monolith/auth/discovery.py` (well-known + JWKS + clock skew)
* `src/web_monolith/auth/providers.py` (`OktaProvider` /
  `Auth0Provider` / `AzureADProvider` + shared `_verify_token_basic`)
* `src/web_monolith/auth/jit.py` (`JITProvisioner` +
  `verify_scim_signature` + `handle_scim_event`)
* `src/web_monolith/auth/migration.py` (`import_from_local_csv`)
* `tests/test_external_idp.py` (8 unit tests)
* `fusion-manifest.json` quality_gates.L5_dims (`okta-discovery-parses-well-known-config` …
  `idp-clock-skew-detected-within-tolerance`)
* `fusion-manifest.json` risk (`R-WEB-V23-IDP-001` IdP outage,
  `R-WEB-V23-IDP-002` SCIM signature tampering)
* `docs/runbooks/oidc-outage.md` (the V2.1 fallback runbook covers
  the V2.3 providers too — flipping `AUTH_PROVIDER=local` for 5
  minutes restores service while NTP / IdP recover)

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `curl http://localhost:8765/healthz` returns 404 | uvicorn bound to `127.0.0.1` only | Re-launch with `--host 0.0.0.0` |
| `/healthz` 200, `/api/projects` 502 | nginx upstream misconfigured | Check `upstream novel_fusion_backend` in `deploy/nginx.conf` |
| WebSocket disconnects after ~30s | Nginx `proxy_read_timeout` too short | Default 3600s in our config; verify with `nginx -T` |
| `agent_pool not importable` warning | L4 sibling not installed | `pip install -e packages/agent-pool` |
| Frontend shows blank page, console 404 on `/assets/index-*.js` | `dist/` not built or wrong path | `cd frontend && npm run build`; verify `ls ../dist/index.html` |
| Docker image > 1.5 GB | `.dockerignore` missing | See `packages/web-monolith/.dockerignore`; check with `docker images novel-fusion-web:0.5.0` |
| `uv` 404 during docker build | Base image changed | Use `ghcr.io/astral-sh/uv:latest` (current Dockerfile) |
| `journalctl -u novel-fusion-web` shows `PermissionError: state.json` | `nf` user can't write to projects dir | `sudo chown -R nf:nf /home/nf/.novel-fusion` |
| `--check-update` prints `manifest signature did not verify` | Trusted-keys dir empty / wrong key shipped with binary | Drop a `*.pub` into `~/.novel-fusion/trusted_keys/`, or run `--update-source github` to fall back to V1.8 (no signature) |
| `--check-update` prints `CloudFront HTTP 403` | OAC misconfigured (or S3 bucket policy missing the CloudFront service principal) | See Path E.2.2 — add the IAM statement and confirm the OAC signing behaviour = `always` |
| `--check-update` prints `HTTP 404` on the manifest key | Wrong `manifest_key` in `updater.yaml`, or the publish script PUT to a different key | Confirm both sides use `releases/manifest.json` (the default) and re-run `scripts/release_publish.py` |
| `curl http://localhost:9090/targets` shows `novel-fusion-web` down | `METRICS_ENABLED` is off on the web container, or `METRICS_TOKEN` mismatch | Confirm `METRICS_ENABLED=1` in `docker-compose.yml`; the scrape config doesn't currently send `X-Metrics-Token` — either unset `METRICS_TOKEN` or add a `bearer_token_file` stanza to `prometheus.yml` |
| Grafana dashboard empty after boot | Provisioning failed — check `docker logs novel-fusion-grafana` | Manually import `dashboards/novel-fusion-overview.json` via the Grafana UI (`+ > Import > Upload JSON file`) |

---

## Path P — Per-tenant analytics dashboard (V2.6 task 2)

Layer the per-tenant analytics dashboard on top of Path F
(Prometheus + Grafana) + Path H (audit + GDPR) + the V2.4 tenant
middleware.  Closures:

* `per_tenant_analytics_dashboard` — `L5_dims` +
  `/analytics/dashboard-config` returns plan-tier-specific
  panel counts.
* `analytics_export_csv_gated_by_plan` — CSV export is
  feature-gated + rate-limited (10/hour/tenant).
* `slo_history_prometheus_with_fallback` — Prometheus HTTP
  query with SQLite snapshot fallback when the scrape target
  is unreachable.

### P.1 — Prometheus `tenant` label propagation

Every V1.9 / V2.2 / V2.6 metric family MUST carry a `tenant`
label so the per-tenant dashboard's
`tenant=~"$tenant_id"` template variable can filter the same
dataset.  The label is set in three places:

```python
# L1 llm-adapter — chat_total
chat_total.labels(tenant=tenant_id).inc()

# V2.2 observability/slos.py — every SLO histogram
ws_event_delivery_latency_seconds.labels(tenant=tenant_id).observe(latency)

# V2.6 usage_collector — daily rollup is tenant-scoped at
# the table level (tenant_id column) but the Prometheus view
# includes a derived tenant gauge built from the rollup:
usage_tenant_chapter_count.labels(tenant=tenant_id).set(chapters)
```

Verify the propagation is in place with a single
Prometheus call once a tenant has used the platform:

```bash
curl -G http://prometheus:9090/api/v1/query \
    --data-urlencode 'query=count by (__name__) ({tenant=~".+"})'
```

You should see every metric family appear in the result with
at least one cardinality bucket.  Add the label to any metric
shipped without it before merging.

### P.2 — Grafana template variable `$tenant_id`

`dashboards/tenant-dashboard.json` declares three template
variables:

* `$ds`       — Prometheus datasource (auto-resolved via the
                provisioning in `grafana-provisioning/`).
* `$tenant_id` — textbox, default `default`.  The SPA reads
                  the tenant id off `request.state.tenant_id`
                  (V2.4 :class:`TenantMiddleware`) and pins
                  this variable before opening Grafana's
                  embedded iframe.
* `$plan`     — textbox, default `pro`.  The SPA hides panels
                whose `description` tag indicates a higher
                tier than the user's plan.

`$tenant_id` is the **only** way operators can pivot the
dashboard between tenants — there is no role-based
auto-filter inside Grafana.  Per-tenant labels ARE enforced
at the wire level by `SLOHistoryQuery` so a misconfigured
caller cannot bypass the filter.

### P.3 — CSV export rate limit (per-tenant)

`POST /analytics/export/csv?type=usage|slo&days=30` enforces a
per-tenant token bucket: 10 calls / hour / tenant.  The
bucket is process-local (matching the V2.1 quota-checker
pattern) so a production deployment may swap in a Redis
limiter via:

```python
from web_monolith.routes import analytics
analytics.set_csv_rate_limiter(redis_limiter)
```

without changing the route surface.

Rate-limit response: `429` with
`{"code": "EXPORT_RATE_LIMITED", "retry_after": "<ISO8601>"}`.
The SPA picks up `retry_after` and surfaces a "try again
in N minutes" toast.

CSV export is also gated by `PlanFeatures.export_csv`:

* FREE plan        — endpoint returns 403 `CSV_EXPORT_FORBIDDEN`.
* PRO / ENTERPRISE — endpoint serves the CSV; the response is
  a `text/csv` attachment with
  `Content-Disposition: attachment; filename="analytics-<type>-<tenant_id>.csv"`.

### P.4 — Prometheus-unreachable runbook

Symptoms: `used_fallback: true` flag is set on every
`/analytics/slo-history/{slo_name}` response for >24h, or the
slo-history-fallback-time alert fires.

1. Confirm Prometheus is up:
   `curl -fsS http://prometheus:9090/-/ready` should return
   `Ready`.
2. Check the path: every query passes through
   `SLOHistoryQuery.query()` which wraps the `httpx.get` call
   in a try/except — so a transient network blip surfaces as
   `used_fallback: true`, NOT a 5xx.  The SPA shows a yellow
   banner: "data may be stale — using local cache".
3. Check the SQLite snapshot freshness: the
   `~/.novel-fusion/slo_history.db` row count for the V2.2
   5 SLOs should match `last_rollup_at` within the cron
   interval (default 24h).  If cron is failing, the V2.5
   audit health-check surfaces it under
   `audit.scheduler.failed_runs`.
4. Fix Prometheus, then the next `/analytics/slo-history/...`
   call returns `used_fallback: false` automatically — no
   restart required.

### P.5 — Plan-tier cross-tenant guard

The FREE plan MUST NOT see PRO/ENTERPRISE-only panels.
Enforced at three layers:

* **Config-time** — `get_plan_features(plan)` returns 5/10/20
  panels respectively; the SPA hides everything over
  `max_dashboard_panels`.
* **Route-time** — `/analytics/dashboard-config` returns
  the exact `PlanFeatures` so the SPA has a single source of
  truth.
* **API-time** — `/analytics/slo-history/{slo_name}` caps
  `days` at `max_slo_history_days` (7/30/90); CSV export
  returns 403 on FREE.

The tenant cannot bypass the panel cap by hand-editing the
Grafana template variable: every Prometheus query is filtered
by both `{tenant=...}` (wire level) AND `request.state.tenant_id`
(middleware level).  See ADR-0024 §K.2 for the audit-mode
health check that runs `SELECT COUNT(*) per tenant` daily.

---

## Cross-references

- ADR-0022 §6.2 (W5 deliverables) and §7 (risk register)
- ADR-0022 §6.1 (W4 WebSocket contract this stack serves)
- `Dockerfile` (multi-stage build, R2 mitigation)
- `docker-compose.yml` (single-host stack)
- `deploy/nginx.conf` (reverse proxy + WS upgrade)
- `deploy/systemd/novel-fusion-web.service` (bare-metal unit)
- `scripts/healthcheck.sh` (5s polling loop)