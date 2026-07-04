# novel-fusion · Deployment Guide

This document is the canonical deployment reference for V2.2 baseline
+ V2.3 mobile companion + the per-path runbooks it builds on. Each
**Path** below covers one deployment surface end-to-end (prerequisites,
build, sign, publish, smoke test). Subsequent Paths are numbered
sequentially as the project grows — Path A → Path J.

> **Baseline**: V2.2 web-monolith + Vue SPA + Redis EventBus
> distributed under MIT. **V2.3**: mobile companion (iOS + Android)
> + production OIDC providers.

---

## Path I — Mobile Companion (V2.3 task N)

The mobile companion is a Tauri 2 shell (`packages/tauri-shell`)
that hosts the **same** V2.2 frontend bundle (`../web-monolith/
frontend/dist`) inside a Capacitor-wrapped webview. The companion
ships for iOS and Android side-by-side with the desktop bundle.

### I.0 Prerequisites

| Component                    | iOS                            | Android                    |
|------------------------------|--------------------------------|----------------------------|
| Host OS                      | macOS 14+                      | Linux / macOS / Windows    |
| Toolchain                    | Xcode 15 + Swift 5.7           | Android Studio Hedgehog     |
| Node.js                      | 18 LTS                         | 18 LTS                     |
| Rust                         | 1.75+                          | 1.75+                      |
| Mobile framework             | Capacitor 5 + iOS SDK 14+      | Capacitor 5 + API 26+      |
| Java                         | n/a                            | JDK 17                     |

Install the Capacitor toolchain once per machine:

```bash
npm install -g @capacitor/core@5 @capacitor/cli@5
npm install @capacitor/camera @capacitor/microphone @capacitor/share
npm install @capacitor/biometric @capacitor/haptics
```

### I.1 Build the desktop bundle first

The mobile shell reuses the **desktop** frontend bundle, so we never
rebuild the SPA twice:

```bash
cd novel-fusion
npm install                                # root + workspaces
npm --workspace web-monolith/frontend run build
```

Then verify the bundle the mobile shell will load:

```bash
ls packages/web-monolith/frontend/dist/index.html
```

### I.2 Scaffold the iOS workspace

```bash
cd packages/web-monolith
npx cap init "novel-fusion" \
  "studio.skill-evolution.novel-fusion" \
  --web-dir=frontend/dist
npx cap add ios
npx cap copy ios
```

#### App Store Connect setup

1. Register the bundle identifier
   `studio.skill-evolution.novel-fusion` in
   [App Store Connect](https://appstoreconnect.apple.com) under
   *Certificates, Identifiers & Profiles*.
2. Create the App Record; set the SKU to the same identifier.
3. Add the three required Info.plist keys (already templated in
   `packages/tauri-shell/mobile/ios/Sources/NovelFusionMobileCore/MobileBridge.swift`):

   ```xml
   <key>NSCameraUsageDescription</key>
   <string>novel-fusion needs the camera so you can attach reference imagery to chapters.</string>
   <key>NSMicrophoneUsageDescription</key>
   <string>novel-fusion needs the microphone for voice dictation of chapter drafts.</string>
   <key>NSFaceIDUsageDescription</key>
   <string>Use Face ID to unlock your novel-fusion mobile vault.</string>
   ```

4. Generate the **Distribution certificate** + **Provisioning
   profile** (App Store distribution, NOT Ad Hoc) for the bundle id.
5. Configure `tauri.conf.json` > `bundle.ios` to point at the
   profile — see I.4.

#### iOS code signing certificates

| Slot                     | Where it lives                                      |
|--------------------------|-----------------------------------------------------|
| Distribution certificate | Apple Developer portal (`.p12`)                     |
| Private key              | macOS Keychain                                      |
| Provisioning profile     | Apple Developer portal (`.mobileprovision`)         |
| Export compliance        | App Store Connect > TestFlight > Encryption         |

> **Pitfall (R-WEB-V23-IOS-001)**: Forgetting any of the three
> `NS*UsageDescription` keys triggers an automatic App Store
> rejection under Guideline 5.1.1. The Capacitor scaffold copies
> the strings from the Swift template, but Xcode regenerates the
> Info.plist on every build — keep the strings in
> `mobile/ios/Package.swift` so they survive regeneration.

### I.3 Scaffold the Android workspace

```bash
cd packages/web-monolith
npx cap add android
npx cap copy android
```

#### Play Console setup

1. Create the publisher account if not already present.
2. Register the application id `studio.skill.evolution.novel_fusion`
   (note the underscore — the package name replaces the dot from
   the bundle id).
3. Generate a **Web upload key** (`.keystore`) + alias + passwords;
   store these in CI secrets:

   ```bash
   keytool -genkey -v -keystore novel-fusion-upload.keystore \
     -alias novel-fusion -keyalg RSA -keysize 2048 \
     -validity 10000
   ```

4. Configure `tauri.conf.json` > `bundle.android` with the keystore
   credentials — see I.4.

#### Android permissions matrix

| Permission                          | Why we request it                                |
|-------------------------------------|--------------------------------------------------|
| `INTERNET`                          | WebSocket + REST calls to the V2.2 monolith      |
| `CAMERA`                            | Capacitor `@capacitor/camera` plugin             |
| `RECORD_AUDIO`                      | Capacitor `@capacitor/microphone`                |
| `USE_BIOMETRIC` / `USE_FINGERPRINT` | Capacitor `@capacitor/biometric` (AndroidX)      |
| `POST_NOTIFICATIONS`                | FCM push (Android 13+)                           |
| `VIBRATE`                           | Capacitor `@capacitor/haptics`                   |

> **Pitfall (R-WEB-V23-ANDROID-001)**: Declaring `USE_BIOMETRIC`
> without the matching `<uses-feature android:name=
> "android.hardware.fingerprint">` triggers a Play Console policy
> violation. The `mobile/android/build.gradle.kts` template includes
> both the permission AND the feature declaration; do not strip
> either one.

#### Data safety form (Play Console)

Fill in the data-safety fields via the `data-safety-template.json`
skeleton. The template enumerates every collection + purpose:

```bash
cp public/data-safety-template.json public/data-safety.json
# edit data-safety.json with the operator's marketing URL
```

### I.4 Push notification credentials

#### iOS — Apple Push Notification service (APNs)

1. Create an APNs key in App Store Connect under *Certificates,
   Identifiers & Profiles* > *Keys*. Download the `.p8` auth key.
2. Note the **Key ID** + **Team ID**.
3. Wire into `tauri.conf.json` > `plugins.push-notifications.ios.apns`:

   ```json
   "apns": {
     "environment": "production",
     "topic": "studio.skill-evolution.novel-fusion",
     "keyId": "...",
     "teamId": "...",
     "keyPath": "secrets/AuthKey_XXXX.p8"
   }
   ```

4. The mobile shell registers tokens via
   `POST /mobile/api/v1/push-token` (web-monolith route).

#### Android — Firebase Cloud Messaging (FCM)

1. Create a Firebase project (`novel-fusion-2026`).
2. Add the Android app `studio.skill.evolution.novel_fusion`.
3. Download `google-services.json` and drop it at
   `packages/tauri-shell/mobile/android/app/google-services.json`.
4. Wire the FCM server key into CI secrets; the mobile shell reads
   it from `FCM_SERVER_KEY` at runtime.

### I.5 Capacitor plugin compatibility matrix

| Plugin               | Package                          | iOS              | Android          | Web fallback |
|----------------------|----------------------------------|------------------|------------------|--------------|
| Camera               | `@capacitor/camera`              | Native           | Native           | `getUserMedia` |
| Microphone           | `@capacitor/microphone`          | Native           | Native           | `getUserMedia` |
| Share                | `@capacitor/share`               | Native           | Native           | Web Share API |
| Biometric            | `@capacitor/biometric`           | Native (LAContext)| Native (BiometricPrompt)| None    |
| Haptics              | `@capacitor/haptics`             | Native (UIImpact) | Native (Vibrator)| None         |

Mirror of `packages/tauri-shell/src/mobile/capacitor.rs::
CAPACITOR_PLUGINS`. The plugin matrix is the source of truth — UI
code looks up the spec via `plugin_spec(plugin_id)` rather than
hard-coding platform support flags.

### I.6 Build + sign

#### iOS (macOS host only)

```bash
cd packages/tauri-shell/mobile/ios
xcodebuild -workspace App.xcworkspace -scheme App \
  -configuration Release \
  -archivePath build/novel-fusion.xcarchive
xcodebuild -exportArchive -archivePath build/novel-fusion.xcarchive \
  -exportPath build/ipa -exportOptionsPlist ExportOptions.plist
```

The output `build/ipa/novel-fusion.ipa` is uploaded via the Apple
Transporter or altool.

#### Android (any host with Android SDK)

```bash
cd packages/tauri-shell/mobile/android
./gradlew assembleRelease \
  -Pandroid.injected.signing.store.file=novel-fusion-upload.keystore \
  -Pandroid.injected.signing.store.password=$KEYSTORE_PW \
  -Pandroid.injected.signing.key.alias=novel-fusion \
  -Pandroid.injected.signing.key.password=$KEY_PW
```

The output `android/app/build/outputs/apk/release/app-release.apk`
(or `app-release.aab` from `bundleRelease`) is uploaded via the
Play Console internal testing track.

### I.7 Smoke test

The mobile shell reuses V2.2's REST surface, so the canonical smoke
test is:

```bash
cd novel-fusion
PYTHONIOENCODING=utf-8 python -m pytest \
  packages/tauri-shell/tests/mobile_smoke.py::test_mobile_* \
  packages/web-monolith/tests/test_mobile.py::test_mobile_* \
  -v
```

Expected outcome: 8 Rust tests + 8 Python tests = 16 PASS.

### I.8 Post-release checklist

- [ ] App Store build uploaded; TestFlight external testers receive
      a build within 24h.
- [ ] Play Console internal testing track receives the .aab; team
      installs via internal track URL.
- [ ] Privacy Policy URL published at `https://novel-fusion/privacy`.
- [ ] Data Safety form completed using
      `public/data-safety.json` as the source of truth.
- [ ] Content Rating questionnaire filled in (PEGI 12 / ESRB T —
      no violence, profanity absent).

---

## Appendix · Other Paths

Each section above pins to the canonical documents:

- **Path A–H** — see `docs/v2.2-deployment.md` (legacy path index —
  uses V2.2 features exclusively).
- **Path J** — external IdP (OIDC / SAML) — see `fusion-manifest.json`
  risk `R-WEB-V21-003` / `R-WEB-V21-004` for current state.

> **Tauri 2 desktop shell** is shipped via `Path H.1` of the legacy
> deployment guide. The desktop + mobile shells share the same Rust
> crate (`packages/tauri-shell`) and the same frontend bundle, so a
> single desktop build does the mobile `frontendDist` for free.

---

## Path K — Multi-tenant SaaS (V2.4 subagent P)

V2.4 introduces first-class multi-tenancy. Every domain row carries a
``tenant_id`` column (defaulting to ``'default'`` for backward compat);
a new ``tenants`` master table + ``TenantStore`` at
``~/.novel-fusion/tenants.db`` track lifecycle; an ASGI middleware
resolves the active tenant from the ``X-Tenant-Id`` header, the
``*.novel-fusion.app`` subdomain, or a ``?as_tenant=`` dev fallback.

### K.0 Prerequisites

| Component           | Notes                                              |
|---------------------|----------------------------------------------------|
| Python deps         | (unchanged from V2.3)                              |
| Reverse proxy       | Traefik / nginx with wildcard DNS enabled         |
| TLS                 | SAN covering ``*.novel-fusion.app``                |
| Backups             | Existing V2.3 backup scripts (Path H.3) extended   |
| Env var             | ``TENANCY_BASE_DOMAIN`` (default ``novel-fusion.app``) |
| Env var             | ``NOVEL_FUSION_TENANTS_DB`` (default ``~/.novel-fusion/tenants.db``) |

### K.1 Default tenant provisioning

The ``'default'`` tenant is **implicit** — there is no row in
``tenants.db`` for it. It is materialised on the fly by
:meth:`TenantStore.get_tenant` and used for every V2.1–V2.3 row that
predates V2.4. Operators who want to migrate an existing deployment
into a named tenant can re-stamp the rows in a single transaction:

```bash
# 1. dry-run first — prints the SQL the migration WOULD execute.
python scripts/migrate_tenancy.py \
    --db-path ~/.novel-fusion/audit.db \
    --dry-run

# 2. apply the migration (idempotent — safe to re-run).
python scripts/migrate_tenancy.py \
    --db-path ~/.novel-fusion/audit.db \
    --verbose

# 3. provision a named tenant.
python - <<'PY'
from web_monolith.tenancy import Tenant, TenantPlan
from web_monolith.tenancy.store import TenantStore

store = TenantStore()
store.create_tenant(Tenant(id="acme", display_name="Acme Inc.",
                            plan=TenantPlan.PRO))
PY
```

> **Pitfall (R-WEB-V24-MT-001)**: forgetting to call
> ``with_tenant_filter()`` on a new SELECT path causes cross-tenant
> leaks. The migration is forward-only; rollback re-stamps the rows
> to ``'default'`` (see K.5).

### K.2 Subdomain DNS setup

```bash
# Wildcard A-record → reverse-proxy VIP.
*.novel-fusion.app  300  IN  A  10.0.0.10

# Acme's explicit tenant record (optional, helps certbot).
acme.novel-fusion.app  300  IN  A  10.0.0.10
```

Traefik routes every ``Host()`` rule through the same FastAPI app;
:class:`TenantMiddleware` extracts the left-most subdomain and matches
it against ``tenants.db``. Unknown subdomains return 403
``TENANT_UNKNOWN`` before any handler runs.

For SAN/TLS, generate a wildcard cert (Let's Encrypt DNS-01 challenge):

```bash
certbot certonly --dns-cloudflare \
    --dns-cloudflare-credentials ~/.cloudflare.ini \
    -d "*.novel-fusion.app" -d "novel-fusion.app"
```

### K.3 ``X-Tenant-Id`` header convention

Service-to-service calls (worker → monolith, scheduled jobs,
in-cluster CronJobs) bypass DNS and use the header directly:

```bash
curl -H "X-Tenant-Id: acme" \
     -H "Authorization: Bearer $JWT" \
     https://api.novel-fusion.app/projects
```

Header rules:

* Lowercase slug (3–64 chars), matches ``^[a-z0-9][a-z0-9-]+[a-z0-9]$``.
* Precedence: header > subdomain > ``?as_tenant=`` (dev only) > ``default``.
* Unknown / suspended / archived tenants return 403 / 410 with
  ``code=TENANT_UNKNOWN | TENANT_SUSPENDED | TENANT_ARCHIVED``.

### K.4 ``~/.novel-fusion/tenants.db`` backup cadence

Extend the existing Path H.3 cron to include the new DB:

```cron
# /etc/cron.d/novel-fusion-backup
30 2 * * * deploy /opt/novel-fusion/scripts/backup_tenants.sh
```

The script uses ``sqlite3 .backup`` for crash-consistent snapshots.
Retention matches the V2.3 defaults (7 daily + 4 weekly + 6 monthly).

### K.5 Rollback

Reversing V2.4 requires (a) re-stamping every ``tenant_id`` column to
``'default'`` and (b) removing the ``tenants`` master table. The
canonical rollback command is:

```bash
python - <<'PY'
import sqlite3
for path in ("audit.db", "membership.db"):
    conn = sqlite3.connect(f"~/.novel-fusion/{path}")
    for table in ("audit_events", "project_memberships",
                   "projects", "chapters", "tasks", "quotas"):
        conn.execute(
            f"UPDATE {table} SET tenant_id = 'default' "
            f"WHERE tenant_id != 'default';"
        )
    conn.commit()
PY
```

V2.4 also bumps the workspace snapshot path to
``packages/web-monolith/snapshots/evolve-20260704-multi-tenant-init/``
so V2.3 snapshots stay reachable for 30 days.

### K.6 Pitfall (R-WEB-V24-MT-002): subdomain hijack

Wildcard DNS is convenient and dangerous. ``TenantMiddleware``
mitigates by requiring an explicit ``tenants.db`` row before serving
traffic — but operators MUST keep ``tenants.db`` clean (delete the row
when offboarding a customer) so a deleted subdomain returns 403
instead of being silently routed to the ``default`` tenant.

---

## Path L — Voice / TTS Setup (V2.4 task Q)

The V2.4 voice marketplace expands the Edge + ElevenLabs catalog
shipped in V1.7 with two new backends (Azure Speech, plus ElevenLabs
voice cloning) and a SQLite-backed voice library marketplace.

### L.0 Prerequisites

| Component                 | Required for | Notes |
|---------------------------|--------------|-------|
| Edge TTS                  | S3 baseline  | Already shipped (V1.7) — no new setup |
| ElevenLabs API key        | Premium TTS + voice cloning | Read at runtime from `ELEVENLABS_API_KEY`; NEVER bundled |
| Azure Speech subscription | Neural Azure TTS | Free tier (500k chars/month) or standard (S0) tier |
| Voice samples (≥1 per cloned voice) | ElevenLabs clone | 24kHz mono WAV ≥1 minute recommended |

### L.1 Azure Speech subscription provisioning

1. Sign in at <https://portal.azure.com> with a subscription that
   has **Speech** listed under "AI + Machine Learning".
2. Click *Create a resource* → search "Speech" → *Create*.
3. Pick the **Standard S0** tier (free F0 is fine for dev). Region
   defaults to the resource's location — record the
   `AZURE_SPEECH_REGION` (e.g. `eastus`, `westeurope`).
4. From the deployed resource's *Keys and Endpoint* blade, copy
   **Key 1** into your CI secret store as `AZURE_SPEECH_KEY`.
5. Wire both env vars into the FastAPI process:

   ```bash
   export AZURE_SPEECH_KEY="<key-1>"
   export AZURE_SPEECH_REGION="eastus"
   ```

   Or set them via your orchestrator's secret manager (Kubernetes
   Secret / systemd `EnvironmentFile=` / Docker `--env-file`).

6. The 12-hour token cache means a key rotation only takes effect
   after the cached token expires (or after a process restart). To
   force-refresh, call `AzureTTSProvider(clear_token_cache())` or
   bounce the workers.

### L.2 ElevenLabs API key + voice library setup

1. Sign up at <https://elevenlabs.io> and navigate to
   *Profile + API Key*. Copy the secret (`xi-...`) into CI secrets
   as `ELEVENLABS_API_KEY`. **Never** commit this value — V2.4 #20
   acceptance gate enforces that the route layer reads it from
   `os.environ` only.
2. Voice cloning requires the **Professional** or **Scale** plan;
   the free tier rejects `/v1/voices/add` with HTTP 403.
3. The voice library SQLite DB lives at
   `~/.novel-fusion/voices.db` (override via `NOVEL_FUSION_VOICE_DB`).
   On first run, the `voices` + `voice_quotas` tables are
   auto-created.
4. Voice sample WAV files MUST live under
   `~/.novel-fusion/voice_samples/` (override via
   `NOVEL_FUSION_VOICE_SAMPLES_DIR`). The samples are **not** in
   the Python wheel — back them up via your normal filesystem
   backup job.

### L.3 Voice sample quality guidelines

Voice cloning quality depends almost entirely on the source audio.
The marketplace preview endpoint helps a tenant catch a bad sample
before assigning it to a chapter, but the upstream guardrails are:

| Property          | Recommended           | Why |
|-------------------|-----------------------|-----|
| Format            | WAV (PCM 16-bit)      | Lossless; ElevenLabs prefers linear PCM |
| Sample rate       | 24 kHz mono           | Matches the Azure default bitrate; avoids resampling artefacts |
| Duration          | ≥1 minute per sample  | Below ~30s the clone drifts toward the model's prior |
| Noise floor       | < −50 dBFS            | Background hum confuses the speaker encoder |
| Speaker variation | Single speaker only   | Multiple speakers produce muddy / unstable output |
| Mic distance      | 10–20 cm              | Closer → plosives; further → room reverb |

> **Pitfall (R-VLIB-006)**: The marketplace preview endpoint is a
> post-hoc check, not a gate. Operators should validate the first
> voice from a new tenant manually before authorising the quota
> bump.

### L.4 Per-tenant voice quotas

`web_monolith.auth.quotas.QuotaConfig` ships with two new fields:

| Field                          | Default | `enterprise` plan |
|--------------------------------|---------|-------------------|
| `max_cloned_voices_per_tenant` | 5       | 50                |
| `max_tts_minutes_per_month`    | 60      | 10000             |

The voice clone count is **lifetime** (resets only when a tenant
downgrades plan). The TTS minutes count rolls over at the first
day of each UTC month — the checker zeroes the counter via
`_maybe_rollover_monthly()` so a tenant that exhausted April gets
a fresh quota on 1 May.

Track usage in the `voice_usage` table owned by
`publishing_epub_tts.voice_library.VoiceLibrary`. The route layer
calls `QuotaChecker.check_and_consume(project_id=tenant_id,
action='max_cloned_voices_per_tenant', amount=1)` BEFORE issuing
the ElevenLabs upload so a denied tenant never costs an API call.

### L.5 Voice library backup cadence

The voice library is small (one row per registered voice + per
tenant quota row) — `cron`-nightly is overkill. Recommended:

- **Voice sample WAV files**: weekly full backup under
  `~/.novel-fusion/voice_samples/`. These are the bulk of the
  dataset (often MB to GB per voice).
- **SQLite DB**: daily `sqlite3 ~/.novel-fusion/voices.db ".backup
  /var/backups/voices-$(date +%F).db"`. SQLite's online backup
  API is WAL-safe so this can run while the FastAPI process is
  live.
- **Quota rows**: durable but cheap — derive from the membership
  registry on restore if the backup is lost.

### L.6 Smoke test

```bash
cd novel-fusion
PYTHONIOENCODING=utf-8 python -m pytest \
  packages/publishing-epub-tts/tests/test_tts_quality.py \
  packages/web-monolith/tests/test_voice_library.py \
  -v
```

Expected outcome: 5 + 3 = **8 PASS** (V2.4 task Q acceptance gate).
The full publishing-epub-tts suite stays at 40 PASS / 2 SKIP; the
full web-monolith suite stays at the V2.3 + V2.4-P baseline (the
V2.4-P tenancy audit-store work is a parallel task, not blocking).

### L.7 Integration with V2.4-P (tenancy) + V2.3 (mobile)

- The V2.3 mobile shell (`packages/tauri-shell`) reaches the voice
  library through the same `/voice-library/voices` REST endpoints
  the desktop SPA calls. The mobile menu exposes a "Preview
  Voice" action that POSTs to `/voice-library/voices/{id}/preview`
  and plays the resulting MP3 via the existing Capacitor media
  plugin.
- The V2.4-P tenancy middleware will inject `request.state.tenant_id`
  on every authenticated request. The voice library route already
  accepts `?tenant_id=...` so the middleware can pass it through
  without changing the route surface. V2.4-P's row-level filter
  (RLS) constrains `VoiceLibrary.list_voices()` to the caller's
  tenant automatically.
- The `voice_usage` table mirrors the `quota_usage` table V2.4-P
  ships for `max_chapters` — both roll up by `tenant_id` so a
  single dashboard widget can show "voices used / TTS minutes used
  / chapters committed" side-by-side.

---

## Path M — Telemetry productionization (V2.5 task 1 / ADR-0030)

V2.5 hardens the V2.2 SLO + burn-rate stack for production noise
reduction and long-term retention.  Three pillars: alert noise
reduction (inhibit + route rules), long-term retention (recording
rules + Thanos / Cortex), and SLO budget reporting cadence.

### M.1 — Alertmanager setup + Slack webhook + PagerDuty integration

The Alertmanager config (`packages/web-monolith/dashboards/alertmanager.yml`)
is the canonical V2.5 routing topology.  Production deploys must
override the three receiver stubs with real integration URLs + secrets.

**PagerDuty receiver (P0 lane)**:

```yaml
receivers:
  - name: 'pagerduty-p0'
    pagerduty_configs:
      - service_key: '<PAGERDUTY_SERVICE_KEY_FROM_SECRETS_MANAGER>'
        send_resolved: true
        severity: 'critical'
        description: '{{ .GroupLabels.alertname }} — {{ .CommonAnnotations.summary }}'
        details:
          slo: '{{ .CommonLabels.slo }}'
          team: '{{ .CommonLabels.team }}'
          runbook_url: '{{ .CommonAnnotations.runbook_url }}'
```

Wire the secret via Kubernetes `Secret` + Alertmanager's
`--secrets` flag (or Vault Agent template).  Never commit the
service key to git.

**Slack webhook (P1 lane)**:

1. Create an incoming webhook at `https://api.slack.com/messaging/webhooks`
   scoped to `#oncall-alerts`.
2. Inject the URL as `SLACK_WEBHOOK_URL`; the Alertmanager config
   template renders the URL via `${SLACK_WEBHOOK_URL}`.
3. The default channel routing uses `severity=p1`; promote a P0
   burst to `#oncall-pages` by adding a second `slack_configs`
   block on the `pagerduty-p0` receiver (the second block fires
   after PagerDuty acknowledges the page).

**Email digest (P2 lane)**:

The SMTP relay (`smtp.example.com:587`) is configured at the
Alertmanager `global:` block.  Production deploys override with the
real internal SMTP relay (Postfix / SendGrid / SES).  Digest
delivery is throttled to `repeat_interval: 24h` so the engineering
team gets at most one rollup per SLO per day.

### M.2 — Recording rules + long-term storage (Thanos / Cortex)

`packages/web-monolith/dashboards/recording_rules.yml` defines 3
retention tiers + a 5-minute rollup for the long-tail window:

| Tier | Retention | Resolution | Metrics |
|---|---|---|---|
| `recording_tier_critical` | 60d | 1m | `ws_events_emitted_rate`, `audit_emitted_rate`, `rbac_deny_rate`, `redis_bus_publish_rate` |
| `recording_tier_normal` | 30d | 1m | `slo:burn_rate:{5m,30m,1h,6h,1d,30d}`, `slo:budget_remaining:30d`, `slo:compliance:30d` |
| `recording_tier_debug` | 7d | 15s | `ws_event_delivery_latency_seconds:p99`, `l3_commit_duration_seconds:p99`, `ws_queue_depth:max` |
| `recording_downsampling_5m_5x` | 90d | 5m | All SLO burn rates + WS / RBAC counters (rollup) |

**Thanos sidecar** (recommended for S3-backed long-term storage):

1. Deploy Thanos sidecar alongside Prometheus; configure
   `--objstore.config-file` with the S3 bucket ARN.
2. Set `--retention.time=7d` on the local Prometheus so the sidecar
   handles the 7d → 90d long-tail upload.
3. Use `--shipper.upload-compacted` to upload compacted blocks every
   8 hours.

**Cortex** (alternative — multi-tenant query layer):

1. Deploy Cortex with the same S3 bucket + a Cassandra / DynamoDB
   index store.
2. Configure `ruler` to evaluate the recording rules from the V2.5
   YAML directly (no Prometheus rewrite needed).
3. Cortex query frontend fronts the dashboard reads so SLO panels
   stay under the 1s render budget even at 90d lookback.

**High-cardinality labels** (chapter_id / project_id / endpoint) are
stripped via `metric_relabel_configs` in every tier.  This keeps
the recording-tier index lean — a single chapter_id dimension on a
10k-chapter project would otherwise explode the index.

### M.3 — SLO budget reporting cadence (weekly digest email)

The `slo-budget-remaining.json` dashboard exposes 5 panels covering
budget consumed, burn rate timeline, exhaustion forecast, top
offenders, and alert volume vs silenced.  A weekly digest email is
sent every Monday at 09:00 UTC with the rendered PNG of panel #1
(SLO Budget Consumed) attached, plus a JSON summary of:

- Budget remaining per SLO (last 30d rolling)
- Top 5 endpoints by error rate (last 24h)
- Alert volume: fired vs silenced, by severity (last 7d)
- Budget exhaustion forecast (days remaining at current 1h burn)

The digest generator (`scripts/slo_digest.py`) reads the Alertmanager
API + the Prometheus `/api/v1/query` endpoint, renders the JSON, and
POSTs it to the digest email relay.

### M.4 — P0 storm on-call playbook

If the PagerDuty queue shows > 100 P0 alerts firing in a 5-minute
window:

1. **Triage by `group_by service`** — the Alertmanager groups by
   `[alertname, service]`, so the first N pages usually collapse to
   one upstream root cause (Redis broker outage, S3 region failure).
2. **Acknowledge the highest-severity page first** —
   `SloCoreBodyAuditFastBurn` and `SloWsQueueDepthFastBurn` are the
   most common correlated P0 triggers.
3. **Verify inhibit rules are silencing the duplicates** — check
   panel #5 (Alert Volume vs Alerts Silenced) of the SLO Budget
   Remaining dashboard.  If the silenced bar is 0, an inhibit rule
   is misconfigured.
4. **Page retry ladder** — PagerDuty retry intervals are 1m / 5m /
   10m.  If a correlated incident is still unresolved after 30m, the
   on-call escalates per `runbooks/ws-queue-depth-high.md`.
5. **Post-incident** — file a follow-up to extend inhibit pairs if
   any correlated P0+P1 pair was missed in the V2.5 baseline.

---

## Path N — Audio Quality Setup (V2.5 task 2)

V2.5 task 2 ships the **MOS (Mean Opinion Score) prediction model**
plus the **A/B test framework** on top of the V2.4 voice marketplace.
The pieces integrate with the L4 leaderboard so operators can rank
voices by perceived quality and run statistical comparisons before
promoting a clone to the production default.

### N.0 Prerequisites

| Component                  | Required for              | Notes |
|----------------------------|---------------------------|-------|
| `pydub` + `numpy` + `scipy` | MOS feature extraction   | OPTIONAL — the module falls back to a pure-Python stub when missing (so MOS degrades to a metadata-only estimate on minimal installs) |
| `~/.novel-fusion/ab_tests.db` | A/B test result storage | Auto-created on first run; override path via `NOVEL_FUSION_AB_DB` env var |
| Web monolith app process    | Leaderboard + A/B routes | Mounted at `/voice-library/leaderboard*` and `/voice-library/ab-tests*` (V2.5 task 2) |
| 50+ human-rated MP3 samples per locale | MOS coefficient retraining | Cold-start needs rated baselines per `en-US`, `zh-CN`, `de-DE`, `fr-FR`, `ja-JP`, `es-ES` |

### N.1 MOS model training data

The shipped coefficients (`mos_model.py`) are tuned against ~30
Edge-TTS previews by hand. Production deployments should retrain on
a larger rated pool to tighten the regression:

1. Render 50–100 chapter previews across each locale the catalogue
   covers (see `AZURE_VOICE_CATALOGUE` for the locale list).
2. Send each rendered MP3 to ≥3 listeners; collect ratings on the
   1.0–5.0 MOS scale (ITU-T P.800).
3. For each clip, also extract the 5 raw features via
   `publishing_epub_tts.quality.mos_model.extract_features`.
4. Fit a linear regression (`mos = intercept + sum(coef_i *
   feature_i)`) on the (features, mean_rating) table.
5. Replace the module constants in `mos_model.py` (`_MOS_INTERCEPT`,
   `_SILENCE_COEFF`, `_DRIFT_COEFF`, `_FLATNESS_COEFF`, `_SNR_COEFF`,
   `_PITCH_COEFF`) with the fitted coefficients.
6. Re-run `test_mos_model.py` and the gate suite; expect no
   regressions on the synthetic fixtures.

> **Pitfall (R-MOS-007)**: Cold-start on a brand-new cloned voice
> leaves the regression under-calibrated. The predicted MOS can
> swing ±0.5 vs the listener score until at least 10 rated clips for
> that voice are in the training pool. **MOS predictions are
> ADVISORY only** — they never block chapter commits (V1.7 #19
> contract preserved).

### N.2 A/B test methodology + statistical significance

`ABTestRunner` chooses the statistical test by sample size:

| Sample size | Test             | Notes |
|-------------|------------------|-------|
| `n ≥ 30`    | Paired t-test    | Power for medium effects (~0.5 σ) ≈ 0.80 at α=0.05 |
| `n < 30`    | Mann-Whitney U   | Rank-based, distribution-free; conservative on small samples |

Operators configure `target_renders` (default 10) per
:class:`ABTest`. To clear the **0.05 significance bar**:

1. Pre-render all chapter pairs in BOTH voices via
   `tts_edge_synthesize_batch` (or the matching ElevenLabs / Azure
   wrapper). The runner's default renderer is a no-op
   (``{chapter_id}-{voice}.mp3``) — production wires a closure that
   dispatches to the real synthesizer.
2. Hit `POST /voice-library/ab-tests` with the chapter pair list.
3. Hit `POST /voice-library/ab-tests/{test_id}/run` — returns the
   winner (`"A"` / `"B"` / `"tie"`), p-value, Cohen's `d` effect
   size, and rendered paths.
4. Hit `GET /voice-library/ab-tests/{test_id}/result` to replay the
   aggregate from the stored per-chapter rows.

**Significance thresholds**:

- `p_value < 0.05` → winner is meaningful; safe to swap the default.
- `0.05 ≤ p_value < 0.20` → run another batch (`target_renders=30+`)
  before promoting the winner.
- `p_value ≥ 0.20` → declare "tie"; keep the current default until
  more evidence accumulates.

### N.3 Voice leaderboard caching + refresh cadence

`GET /voice-library/leaderboard?metric=mos&limit=20` aggregates the
per-voice mean score across every A/B result in
`ab_results` filtered by `metric`. A voice that has never been
tested is absent from the leaderboard — promote a voice into the
catalogue by running an A/B test against it.

Refresh cadence:

- **Real-time on write**: `record_result` triggers a `refresh`
  listener that invalidates the cached `GET /leaderboard` response
  (TTL 60s in production).
- **Daily rebuild at 03:00 UTC**: a cron job (`scripts/
  rebuild_leaderboard.py`) recomputes the cached aggregates from
  the source-of-truth SQLite DB and writes the result to Redis so
  the SPA's leaderboard dashboard renders in < 100 ms.
- **Weekly drift check**: compare the per-voice MOS mean against
  the human-rated baseline (N.1). If the gap exceeds ±0.3 for any
  voice, file an ADR-0032 follow-up to retrain the regression.

The per-voice history endpoint
(`GET /voice-library/leaderboard/{voice_id}/history?limit=200`)
returns the newest-first time series, useful for plotting MOS
drift after a provider rate-limit incident or a CDN cache flush.

### N.4 Integration with V2.4 voice library + V2.2 SLO alerts

The leaderboard + A/B pipeline integrates with two existing
subsystems:

- **V2.4 Voice library** (`publishing_epub_tts.voice_library`):
  Every A/B test result row includes the voice_id from the
  `voices` table, so the leaderboard view naturally joins the
  marketplace filter (`provider=elevenlabs`, `language=zh-CN` etc.).
  After a meaningful A/B win, the operator can flip the
  `default_voice` in `evolution_factory.novel_fusion
  .publishing_epub_tts` (V2.4 config) to the winning voice_id; the
  marketplace UI follows the new default automatically.

- **V2.2 SLO alerts** (`packages/web-monolith/observability/
  slos.py`): when the V2.5 `SloVoiceMosFastBurn` SLO fires (driven
  by `voice_mos_score` time series in Prometheus), the on-call
  playbook cross-references the leaderboard to identify which
  voice regressed, then queries the per-voice history to pinpoint
  the render window. The leaderboard endpoint is the operator's
  primary debugging surface during an MOS incident.

### N.5 Rollback

If a regression in the MOS model or A/B runner ships:

1. Revert the V2.5 commit (`git revert <commit-sha>`).
2. The V2.4 voice library + TTS routes continue to work unchanged
   — the leaderboard + A/B endpoints are additive.
3. Empty the ab_results table (`DELETE FROM ab_results WHERE
   rendered_at < '<cutoff>'`) to drop the bad-leaderboard rows
   without losing the test definitions.
4. Notify operators via the `voice-leaderboard-regression`
   PagerDuty service; rollback usually clears within 30 minutes.

---

## Path O — Multi-region PostgreSQL L2 storage (V2.6 subagent T)

V2.6 ships the **opt-in** PostgreSQL backend that replaces (or runs
alongside) the per-tenant SQLite L2 adapter shipped in V1.6 W4 /
V2.4.  PostgreSQL is **NOT** the default — the SQLite adapter stays
the dev/test default.  Set ``NOVEL_FUSION_USE_POSTGRES=1`` to opt in.

### O.0 Prerequisites

| Component                       | Notes                                                |
|---------------------------------|------------------------------------------------------|
| Python deps                     | ``asyncpg>=0.27`` (optional, falls back to SQLite)   |
| PostgreSQL 15+                  | Three clusters: us-east-1 / eu-west-1 / ap-northeast-1 |
| ``wal_level = logical``         | Required for ``pg_logical_slot_get_changes``         |
| ``wal_keep_size``               | 4 GB on every primary (see O.4)                      |
| ``synchronous_commit = on``     | + ``synchronous_standby_names = 'ANY 1 (...)'``      |
| Cross-region TLS                | mTLS certs per region, rotated 90d                   |
| Patroni + etcd                  | Automated failover + WAL slot replay                 |
| Env var                         | ``POSTGRES_REGION_ENDPOINTS`` (JSON dict of DSNs)    |
| Env var                         | ``POSTGRES_PRIMARY_REGION`` (default ``us-east-1``)  |
| Env var                         | ``POSTGRES_NEAREST_REGION`` (default = primary)      |
| Env var                         | ``NOVEL_FUSION_USE_POSTGRES=1`` (opt-in)             |

### O.1 Three-region cluster topology

```
                   ┌─────────────────────────┐
                   │   us-east-1 (PRIMARY)   │
                   │   patroni + etcd quorum │
                   └────────────┬────────────┘
                                │ logical replication
                ┌───────────────┴────────────────┐
                │                                │
   ┌────────────▼────────────┐      ┌─────────────▼───────────┐
   │   eu-west-1 (STANDBY)   │      │  ap-northeast-1 (STANDBY)│
   │   read-only endpoint    │      │   read-only endpoint     │
   └─────────────────────────┘      └─────────────────────────┘
```

Every cluster runs the same schema.  RLS policies are replicated as
DDL — they live in the WAL like any other DDL, so a new region
catches up by replaying from the publication.  The ``tenants`` master
table is updated through the normal V2.4 ``TenantStore`` API; the
storage module does NOT bypass it.

### O.2 ``pg_hba.conf`` + ``pg_logical`` slot setup

Per-region ``pg_hba.conf`` (replicated via Ansible / Puppet / Helm):

```
# Allow the app subnet on the loopback user (RLS uses SET LOCAL).
host    all             all             10.0.0.0/16            md5
host    replication     replicator      10.0.0.0/16            md5

# Reject everything else — fail-closed defaults.
```

Logical slot (run once per primary region, after the schema is
applied):

```sql
SELECT pg_create_logical_replication_slot(
    'novel_fusion_v2_6', 'pgoutput'
);
-- Confirm
SELECT slot_name, plugin, active FROM pg_replication_slots;
```

The ``novel_fusion_v2_6`` slot is what ``WALStreamer`` tails via
``SELECT data FROM pg_logical_slot_get_changes('novel_fusion_v2_6',
NULL, 64)``.

### O.3 Cross-region TLS certificates

Per-region ``server.crt`` + ``server.key`` rotated 90 days (matches
the V1.9 Ed25519 key cadence).  The cert SAN list covers both the
in-cluster DNS name and the public endpoint:

```
*.pg-us-east-1.novel-fusion.internal
*.pg-eu-west-1.novel-fusion.internal
*.pg-ap-northeast-1.novel-fusion.internal
```

The app uses ``sslmode=verify-full`` so a cert mismatch (rotated
key not yet propagated, MITM) aborts the connection and ``Pool``
falls back to the SQLite L2 adapter with a single-line WARN log.

### O.4 WAL retention (24h window)

The primary cluster sets:

```ini
wal_level = logical
wal_keep_size = 4GB
max_slot_wal_keep_size = 4GB
max_wal_size = 2GB
checkpoint_timeout = 15min
archive_mode = on
archive_command = '/usr/local/bin/wal-g wal-push %p'
```

4 GB is enough for ~30 minutes of partition at the V2.6 baseline
write rate (≈ 1k chapter commits / min sustained).  ``wal-g`` ships
the archive to S3 so a secondary can rebuild from a base backup +
archive even if the slot itself is lost.

### O.5 Migration runbook (read-only dry-run → batched copy → cutover)

The canonical cutover sequence.  Always run the dry-run first; the
script refuses to apply if any validation fails.

```bash
# 1. Read-only dry-run — no writes to PostgreSQL.
python scripts/migrate_to_postgres.py \
    --sqlite-dir ~/.novel-fusion/projects \
    --postgres-url postgresql://... \
    --dry-run --verbose

# 2. Apply the schema + RLS policies + sync tenant rows + chapters.
python scripts/migrate_to_postgres.py \
    --sqlite-dir ~/.novel-fusion/projects \
    --postgres-url postgresql://... \
    --batch-size 1000 --verbose

# 3. Validate — row counts + SHA-256 chapter body checksum per tenant.
#    The script exits 0 only if every tenant's checksum matches.
python scripts/migrate_to_postgres.py \
    --sqlite-dir ~/.novel-fusion/projects \
    --postgres-url postgresql://... \
    --validate-only --verbose

# 4. Cutover — set NOVEL_FUSION_USE_POSTGRES=1 on every replica.
#    The middleware resolves PostgresPool at lifespan startup; a brief
#    warm-up window (~5s) is expected while the read pool connects.
kubectl set env deployment/web-monolith NOVEL_FUSION_USE_POSTGRES=1

# 5. Rollback — unset the env var; SQLite L2 takes over.
kubectl set env deployment/web-monolith NOVEL_FUSION_USE_POSTGRES-
```

### O.6 RLS + replication integration with V2.4 tenant middleware

The V2.4 ``TenantMiddleware`` resolves ``request.state.tenant_id`` from
the X-Tenant-Id header (or subdomain).  The PostgreSQL storage layer
reads that value at every acquire:

```python
async with pool.acquire_write(tenant_id=request.state.tenant_id) as ctx:
    # ``ctx`` is an RLSContext; every SQL in this block is filtered by
    # ``tenant_id = current_setting('app.current_tenant')`` via RLS.
    await conn.execute("INSERT INTO chapters(...) VALUES (...)")
```

Even if a future code path forgets to call ``with_tenant_filter`` on
a SELECT, RLS prevents the row from being returned to the wrong
tenant — the V2.4 defence-in-depth principle.  Cross-region writes
are serialised per tenant by ``_PerTenantQueue`` so a multi-tenant
workflow cannot interleave changes within the same tenant.

### O.7 Pitfall (R-WEB-V26-PG-001 / R-WEB-V26-PG-002)

* **Primary failover**: Patroni promotes a secondary, but the
  ``novel_fusion_v2_6`` logical slot lives on the *old* primary.  The
  cutover runbook (O.5 step 4) keeps the slot name stable across
  promotions — Patroni renames the slot to the new primary before the
  app's lifespan restarts.  A 60s read-only window during the cutover
  is enforced by ``pg_hba.conf`` ``host replication ... reject`` on
  the old primary.
* **Cross-region partition**: ``wal_keep_size = 4GB`` keeps the slot
  alive for ~30 min of partition; beyond that, the secondary must
  re-snapshot from the base backup + WAL archive.  The
  ``WALStreamer.stats`` endpoint surfaces the lag so the on-call sees
  the drift in < 60s; the ``PostgresReplicationLagFastBurn`` SLO
  alert fires when lag > 60s for 5 min.

### O.8 Smoke test

```bash
cd novel-fusion
PYTHONIOENCODING=utf-8 python -m pytest \
  packages/web-monolith/tests/test_postgres_storage.py -v
```

Expected outcome: **13 PASS** (the V2.6 storage gate).  Tests use the
in-memory ``_StubAsyncpgConnection`` so no real PostgreSQL cluster is
required.  The full V2.5 + V2.4 baseline (698 tests) continues to
pass against the SQLite L2 adapter — PostgreSQL is opt-in.

---

## Path R — Chaos Testing (V2.7 subagent W)

V2.7 ships the **chaos engineering harness** for the V2.6 multi-region
PostgreSQL backend.  The framework runs both as a CI gate (mock mode,
in-memory stub) and as a quarterly DR drill (production tier, against
real Patroni + WAL slots + asyncpg).

### R.0 Prerequisites

| Component                 | Tier        | Notes |
|---------------------------|-------------|-------|
| `scripts/chaos/` package  | both        | Pure-Python / stdlib only; no asyncpg dependency for the chaos harness itself |
| In-memory stub connection | mock (CI)   | `tests/_stub_asyncpg.py` — shared with `test_postgres_storage.py` |
| Patroni + etcd + WAL slot | production  | The real V2.6 Path O.1 stack |
| `NOVEL_FUSION_HOME`       | both        | Override base for the chaos_results.db + chaos_reports/ directory |
| Python deps               | both        | pytest (CI) only; no asyncpg required |

### R.1 SLO contract

| Metric | Sync replication (V2.6 default) | Async partition |
|--------|----------------------------------|-----------------|
| RTO    | ≤ 30s                            | ≤ 30s           |
| RPO    | 0s                               | ≤ 5s            |
| Consistency | post-recovery row counts match | partition window bounded by `wal_keep_size` |

The SLO is hard-coded in `scripts/chaos/rto_rpo.py` (constants
`RTO_BUDGET_S`, `RPO_BUDGET_SYNC_S`, `RPO_BUDGET_ASYNC_S`) so the
chaos harness is self-contained.  Production overrides flow through
the CLI runner's `--async-replication` flag (which switches the RPO
budget to the async tier).

### R.2 Quarterly DR drill cadence

The canonical production run sequence.  Always run the mock-mode suite
first to catch regressions before paging on-call for a real drill.

```bash
# 1. CI gate — mock mode, runs in <30s.
cd novel-fusion
PYTHONIOENCODING=utf-8 python scripts/test_chaos.py

# 2. Production drill (gated by an explicit safety flag).
PYTHONIOENCODING=utf-8 python scripts/chaos/run_chaos_drill.py \
    --scenario kill_primary_region \
    --tier production \
    --i-understand-this-runs-against-real-postgres \
    --persist

# 3. Inspect the JSON report.
cat ~/.novel-fusion/chaos_reports/chaos-kill_primary_region-*.json | jq

# 4. Review the SQLite history.
PYTHONIOENCODING=utf-8 python - <<'PY'
import sqlite3
conn = sqlite3.connect(str(__import__('pathlib').Path('~/.novel-fusion/chaos_results.db').expanduser()))
for row in conn.execute("SELECT scenario_name, rto_s, rpo_s, within_slo, measured_at FROM chaos_results ORDER BY measured_at DESC LIMIT 8"):
    print(row)
PY
```

The recommended cadence is **one drill per quarter** per scenario.  The
chaos_results.db accumulates history so the SRE team can plot RTO/RPO
trends over the year and pre-empt a regression before the next real
incident.

### R.3 Production chaos drill runbook

For a real drill against the production stack, follow this sequence.
Each scenario has its own recipe; the harness's CLI surfaces the JSON
report and persists the row for trend analysis.

#### R.3.1 `kill_primary_region`

```bash
# Step 1 — announce the drill in #oncall-drills.
# Step 2 — confirm no active customer incidents.
# Step 3 — start the drill clock.
START=$(date +%s)
PYTHONIOENCODING=utf-8 python scripts/chaos/run_chaos_drill.py \
    --scenario kill_primary_region --tier production \
    --i-understand-this-runs-against-real-postgres --persist
# Step 4 — verify Patroni promoted a new primary.
# Step 5 — verify the WALStreamer reconnect to the new primary.
# Step 6 — verify RTO under 30s + consistency OK.
```

The drill ends with a ``within_slo=true`` (or ``false`` + post-mortem)
verdict from the JSON report.  If ``within_slo=false`` the
``R-WEB-V27-CHAOS-001`` risk scenario is the canonical escalation path.

#### R.3.2 `network_partition`

```bash
# Async-replication RPO budget = 5s.
PYTHONIOENCODING=utf-8 python scripts/chaos/run_chaos_drill.py \
    --scenario network_partition --tier production \
    --i-understand-this-runs-against-real-postgres \
    --async-replication --persist --duration-s 10
```

The harness reads ``--async-replication`` and switches the RPO budget
to the async tier.  If the partition persists longer than the
``wal_keep_size = 4GB`` budget the secondary must re-snapshot — the
``R-WEB-V26-PG-002`` risk mitigation kicks in.

#### R.3.3 `duplicate_writes` / `region_total_loss`

```bash
PYTHONIOENCODING=utf-8 python scripts/chaos/run_chaos_drill.py \
    --scenario duplicate_writes --tier production \
    --i-understand-this-runs-against-real-postgres --persist

PYTHONIOENCODING=utf-8 python scripts/chaos/run_chaos_drill.py \
    --scenario region_total_loss --tier production \
    --i-understand-this-runs-against-real-postgres --persist
```

The first exercises the V2.6 ``last_write_wins`` conflict-resolution
contract end-to-end; the second asserts the multi-region failover
contract from Path O.1.

### R.4 Cascading-failure playbook (`R-WEB-V27-CHAOS-002`)

When a partition coincides with a peak-load burst:

1. **Verify the SLO alert fired** — `PostgresReplicationLagFastBurn`
   pages when lag > 60s for 5 min.  The chaos harness's
   `network_partition` scenario reports ``within_slo=false`` for the
   async-replication RPO budget if the lag exceeds 5s.
2. **Pause new writes** — flip the rate-limit middleware to
   ``RATE_LIMIT_MODE=DRILL`` so customer traffic gets a 429 instead of
   saturating the WAL.
3. **Verify consistency** — run
   ``python scripts/chaos/rto_rpo.verify_data_consistency`` against
   the post-partition state.  Returns ``False`` if the partition
   exceeded ``wal_keep_size``; the operator triggers a re-snapshot via
   ``scripts/migrate_to_postgres.py --restore-snapshot``.
4. **Post-incident** — file a follow-up to either widen
   ``wal_keep_size`` (cheaper) or add a third region to the V2.6
   topology (costlier).

### R.5 Mock mode for CI

The mock-mode suite is mandatory in CI.  Tests MUST NOT touch real
Postgres.  The CI gate is:

```bash
cd novel-fusion
PYTHONIOENCODING=utf-8 python scripts/test_chaos.py
```

Expected outcome: **4 scenarios in <30s, all green**.  The suite uses
the in-memory ``_StubAsyncpgConnection`` so it runs on a minimal CI
runner without docker / asyncpg / a real PostgreSQL cluster.  The mock
harness exercises the same scenario functions as production, so the
contract is identical.

### R.6 Pitfall (R-WEB-V27-CHAOS-003)

Forgetting to add `--i-understand-this-runs-against-real-postgres`
to a `--tier production` drill causes the runner to refuse with
exit code 2.  This is intentional — the safety gate prevents a
typoed CLI invocation from disrupting a live cluster.  The mock-tier
default is the safe CI choice.

### R.7 Smoke test

```bash
cd novel-fusion
PYTHONIOENCODING=utf-8 python -m pytest \
  tests/test_chaos.py tests/test_rto_rpo.py -v
```

Expected outcome: **12 PASS** (the V2.7 chaos gate).  Tests use the
in-memory stub connection so no real PostgreSQL cluster is required.
The full V2.6 storage suite (13 tests) + the chaos suite (12 tests)
combined must remain green — the V2.7 work is purely additive.


## Path Q — A/B test marketplace with cross-tenant MOS data sharing (V2.7 task 1)

V2.7 task 1 ships the **A/B test marketplace** on top of the V2.5
``ab_test.py`` + ``storage.py`` and the V2.4 multi-tenant middleware.
A tenant can opt-in to share a completed A/B test with the global
fleet so the marketplace can surface a per-voice leaderboard that
isn't limited to that tenant's own data.

The marketplace is exposed at ``/ab-marketplace`` (mounted in
``web-monolith/main.py``) and ships with one module each side:

* ``packages/publishing-epub-tts/src/publishing_epub_tts/quality/marketplace.py``
  (``Marketplace``, ``MarketplaceListing``, ``Visibility``)
* ``packages/publishing-epub-tts/src/publishing_epub_tts/quality/privacy.py``
  (``PrivacyControl`` + rotating-salt helpers)
* ``packages/publishing-epub-tts/src/publishing_epub-tts/quality/storage.py``
  extended with the ``marketplace_listings`` + ``marketplace_views``
  SQLite tables + ``MarketplaceStoreSQLite`` adapter
* ``packages/web-monolith/src/web_monolith/routes/ab_marketplace.py``
  routes: ``GET/POST /ab-marketplace/listings``,
  ``POST /ab-marketplace/listings/{id}/opt-in``,
  ``GET /ab-marketplace/leaderboard/voices``,
  ``POST /ab-marketplace/leaderboard/voices/{voice_id}/view``

### Q.0 Endpoints

| Method | Path | Purpose |
|---|---|---|
| ``GET``  | ``/ab-marketplace/listings`` | Search public listings (filters: ``voice_id``, ``min_mos``, ``max_mos``, ``visibility``) |
| ``POST`` | ``/ab-marketplace/listings`` | Owner creates a new listing from a completed ``ab_test_id`` |
| ``POST`` | ``/ab-marketplace/listings/{id}/opt-in`` | Owner flips ``PRIVATE`` → ``ANONYMIZED_PUBLIC`` |
| ``GET``  | ``/ab-marketplace/leaderboard/voices`` | Global per-voice leaderboard aggregated from public listings |
| ``POST`` | ``/ab-marketplace/leaderboard/voices/{voice_id}/view`` | Record a view + emit an audit row |

All routes read ``request.state.tenant_id`` from the V2.4
``TenantMiddleware``; the owner always bypasses the privacy check
without needing the ``X-Tenant-Id`` header.

### Q.1 Privacy policy

The marketplace treats cross-tenant visibility as a privacy
problem, not a feature:

* Three visibility states — ``PRIVATE``, ``ANONYMIZED_PUBLIC``,
  ``ATTRIBUTED_PUBLIC`` (the latter is enterprise-only and reserved
  for tenants with an opt-in BAA — V2.7 ships the DTO + storage
  row but the public route flag stays ``False`` unless the feature
  is enabled per tenant).
* Owner identity (``owner_tenant_id``) is replaced with a
  rotating-salt hash by ``PrivacyControl.redact_pii`` whenever
  visibility is ``ANONYMIZED_PUBLIC``. The hash algorithm is
  ``mf.v1.{salt}.{sha256(salt|tenant_id)[:16]}`` so a future
  migration to a stronger KDF remains a forward-compatible
  string swap.
* Cross-tenant reads emit an ``AB_MARKETPLACE_VIEW`` audit row into
  the V2.1 ``AuditStore`` so the security team can replay every
  public viewer + target listing pair.
* Owner never sees another tenant's private listing; the marketplace
  facade short-circuits on owner-matches before the privacy check.

### Q.2 K-anonymity threshold (k≥5)

To prevent re-identification with a small dataset, an
``ANONYMIZED_PUBLIC`` listing is only exposed to non-owners once
**at least 5 distinct tenants have opted in** (k-anonymity).
The marketplace facade enforces this in both
:func:`Marketplace.list_test` and :func:`Marketplace.search`. The
gate reads from ``marketplace_views.viewer_tenant_id`` so the
view count grows naturally as new tenants visit the listing.

Operators can override the threshold per deployment by setting
the ``marketplace.k_anonymity_threshold`` rule (defaults to 5).

### Q.3 Opt-in / opt-out UX

The tenant admin flow has three entry points:

1. **Browse** — ``GET /ab-marketplace/listings`` returns the
   listings the viewer is allowed to see (private listings owned by
   the caller plus public listings that cleared the k≥5 gate).
2. **Share** — the owner calls
   ``POST /ab-marketplace/listings/{id}/opt-in`` to make the
   listing visible. The response surfaces the new
   ``ANONYMIZED_PUBLIC`` visibility + ``opt_in_at`` stamp.
3. **Revoke** — ``POST /ab-marketplace/listings`` with
   ``visibility: "private"`` (idempotent re-create) on the same
   ``ab_test_id`` flips the row back to private. To enforce a
   hard delete we ship ``delete_test(test_id)`` (already exposed
   by ``ABTestStore``) so a PII-aware operator can wipe both tables
   in one call.

The marketplace endpoint never surfaces the originating
``owner_tenant_id`` to non-owners; the only artefact is the
salted hash returned under ``owner_alias``.

### Q.4 Anonymization salt rotation (90 days)

The privacy module rotates its salt every 90 days via
``PrivacyControl.maybe_rotate()``. The rotation policy is:

* Salt TTL — ``PrivacyControl.ROTATION_DAYS = 90``; values older
  than TTL trigger a transparent re-bucketing at the start of the
  next request.
* Default salt source — ``privacy.compute_default_salt`` returns
  a deterministic time-bucketed value (``md5(date_bucket|nfv27)``)
  so resetting the salt is a one-line ops action and the salt
  never leaks at rest.
* Audit row payloads carry ``salt_id`` so the V2.1 audit chain
  can replay cross-tenant reads against the exact salt that
  produced each hash.
* Rotation is best-effort: production deployments should run a
  daily cron that calls ``PrivacyControl.maybe_rotate()`` for the
  active process — the V2.7 release notes link a small
  ``scripts/rotate_marketplace_salt.py`` helper shipped with the
  marketplace.

### Q.5 Storage & migration

Both new tables (``marketplace_listings`` + ``marketplace_views``)
share the existing ``ABTestStore`` SQLite file; a fresh database
sees the schema on first connect. The tables are partitioned by
``ab_test_id`` + ``owner_tenant_id`` for the listing, and
``listing_id`` + ``viewer_tenant_id`` for views — both indexes
enable ``Marketplace.search`` + the ``opted_in_tenants`` gate to
hit the indexes directly without table scans.

Postgres portability: the same DDL applies cleanly under V2.6's
L2 Postgres storage; the ``MarketplaceStoreSQLite`` adapter is a
thin pysqlite3 facade and can be swapped for ``psycopg`` if the
deployment enables ``NOVEL_FUSION_USE_POSTGRES=1`` for the AB +
marketplace DB.

### Q.6 Test plan

Hermetic coverage lives in:

* ``packages/publishing-epub-tts/tests/test_ab_marketplace.py``
  (4 unit tests — owner visibility, anonymisation, opt-in
  k-anonymity, privacy ladder)
* ``packages/web-monolith/tests/test_ab_marketplace_api.py``
  (4 route tests — create from A/B test, search + filters, opt-in
  audit emission, global leaderboard aggregation)

The full V2.6 suite continues to pass; the marketplace tests are
additive. The V2.7 #44 ``ab_test_marketplace_with_privacy`` gate
flips to PASS once the 8 new tests are green alongside the V2.6
regression suite.
