# Runbook · publishing-pipeline-slow.md

> **Applies to**: `SloPublishingPipelineFastBurn` (P0), `SloPublishingPipelineSlowBurn` (P1), `PublishingPipelineFailure` (V1.9 baseline).
> **SLO source**: `observability/slos.py::SLO_CATALOG.PUBLISHING_PIPELINE` (target 95% / ≤ 30 s LaTeX, ≤ 5 s EPUB, ≤ 60 s TTS / 30 d).

---

## 1. Trigger condition

This runbook activates when **any** of the following fires:

- `SloPublishingPipelineFastBurn{{kind}}` (P0 page) — `{{kind}}` is `latex`, `epub`, or `tts`.
- `SloPublishingPipelineSlowBurn{{kind}}` (P1 ticket).
- `PublishingPipelineFailure` (V1.9 baseline) — failure ratio > 10% in 5 m for a given kind.

Burn-rate thresholds use the **same fast/slow split** as WS delivery (14.4× over 1 h, 6× over 6 h); see ADR-0029 §3.2.

---

## 2. Diagnostic commands

### 2.1 Confirm the symptom & isolate the kind

```promql
# p95 by kind over the last 5m — flag the slowest kind
histogram_quantile(0.95,
  sum by (kind, le) (rate(publishing_pipeline_duration_seconds_bucket[5m])))

# Failure rate per kind
sum by (kind) (rate(publishing_events_total{success="false"}[5m]))
  / sum by (kind) (rate(publishing_events_total[5m]))
```

### 2.2 Per-kind latency probes

| Kind | Tool | Container | Quick check |
|---|---|---|---|
| `latex` | `pandoc` + tectonic | `publishing-latex` | `time pandoc -o /tmp/sample.tex sample.md` |
| `epub` | `ebooklib` + pandoc | `publishing-epub-tts` | `time pandoc -o /tmp/sample.epub sample.md` |
| `tts` | `edge-tts` | `publishing-epub-tts` | `time edge-tts --voice en-US-JennyNeural --text "hello" --write-media /tmp/sample.mp3` |

### 2.3 L2 disk IO

```promql
# Persistence p95 — if this has climbed too, the bottleneck is on the L2 side
histogram_quantile(0.95, sum by (le) (rate(l2_persistence_duration_seconds_bucket[5m])))

# Disk pressure on the host
node_filesystem_files{ mountpoint="/workspaces" }  # node-exporter
node_disk_io_time_seconds_total  # if available
```

```bash
# Inside the publishing container
docker exec novel-fusion-publishing-latex bash -c 'iostat -dx 1 3'
docker exec novel-fusion-publishing-latex bash -c 'df -h /workspace'
```

### 2.4 Cover-scheduler interaction

```promql
# Concurrent cover-fetcher calls
rate(cover_fetcher_calls_total[5m])

# Cover cache hit ratio
rate(cover_cache_hits_total[5m]) / rate(cover_fetcher_calls_total[5m])
```

A low cover-cache hit ratio means every chapter pays a network round-trip —
likely a contributor to the slow-burn.

---

## 3. Common root causes (rank-ordered)

1. **`pandoc` cold start** — every invocation of the LaTeX backend shells out to `pandoc`. If the container has a 2nd-gen cold start (no keep-warm pod), p99 climbs on the first call after the idle window. Mitigation: warm the container with a 1-chapter ping every 60 s.
2. **`tectonic` package fetch** — first LaTeX compile downloads packages on demand. Hot loops miss the cache; subsequent calls land in ~6-12 s.
3. **L2 disk pressure** — the publishing pipeline writes intermediate artefacts to L2 (`.novel-fusion/chapters/...`). On `btrfs` with snapshots enabled, the IOPS budget is shared with the publisher. Symptom: `l2_persistence_duration_seconds` p95 climbs in lockstep.
4. **`edge-tts` rate-limit / DNS** — TTS is a network round-trip; transient DNS or rate-limit (Microsoft Edge TTS limits at ~20 RPM per IP) drops to 0 success. Cross-check: `publishing_events_total{kind="tts",success="false"}`.
5. **`ebooklib` XHTML parsing** — long chapters (≥ 30 k words) trigger a quadratic-time parse that exceeds the 5 s EPUB budget. Symptom: p95 climbs on a specific (project_id) bucket only.
6. **Cover cache fill cold** — `cover_fetcher_calls_total - cover_cache_hits_total` is high for the first ~50 chapters of a brand-new novel.

---

## 4. Step-by-step remediation

### 4.1 LaTeX (`latex`) is slow

1. **Check tectonic warm-cache hit ratio.** Inside `publishing-latex`:

   ```bash
   tectonic --print cache
   du -sh ~/.cache/Tectonic
   ```

2. **If cold**: warm the cache by compiling a 1-page fixture; subsequent calls should be < 2 s.
3. **If still slow after cache warm**: check disk pressure (iostat). Bump the worker count or move the publish step off the L2 dataset to a separate volume (mount only `.novel-fusion/build/`, not the whole tree).
4. **Cross-check with `l2_persistence_duration_seconds`** — if that climbed too, escalate per §5 (Tier L2).

### 4.2 EPUB (`epub`) is slow

1. Long chapters → split the chapter commit (Q5 L2 pattern): publish in 5 k word chunks then assemble the EPUB spine.
2. Verify `pandoc` is not falling back to the `--verbose` flag — the slow path emits CPU-bound XSLT.

### 4.3 TTS (`tts`) is slow or failing

1. `docker logs novel-fusion-publishing-epub-tts --since 5m | grep -iE "rate|forbidden|timeout"`.
2. If rate-limited, throttle to < 15 RPM and back off (the queue will accept whatever queue length is needed).
3. If DNS-error, `nslookup` from inside the container; egress might be blocked. Fall back to the bundled `pyttsx3` TTS provider (degraded quality, no network).

### 4.4 All kinds slow simultaneously

This usually indicates **host disk pressure**, not a publishing-bug. Run:

```bash
iostat -dx 1 3
# Look for %util > 90% on the L2 device
```

If true: pause non-critical batch exports (see `fusion-manifest.json` §risk `R-WEB-V22-SLO-001`).

---

## 5. Escalation path

| Tier | When to escalate | Owner |
|---|---|---|
| L1 | Initial P0 | On-call |
| L2 | After 15 m, single kind still slow | Publishing lead |
| L3 | After 30 m, all kinds slow | Platform engineering manager |
| L4 | After 2 h or full budget consumed | Engineering director |

---

## 6. Related references

- ADR-0024 §6 (publishing kinds).
- ADR-0029 §3.2 (burn-rate formula).
- `/dashboards/slo-overview.json` panel 3 (Publishing Pipeline heatmap).
- ADR-0017 (L2 memory / `.novel-fusion/chapters` layout).
