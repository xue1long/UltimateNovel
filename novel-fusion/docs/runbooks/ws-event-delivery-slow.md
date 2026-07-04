# Runbook · ws-event-delivery-slow.md

> **Applies to**: `SloWsEventDeliveryFastBurn` (P0 page), `SloWsEventDeliverySlowBurn` (P1 ticket), `RedisBusDisconnected` (V1.9 P0 baseline).
> **SLO source**: `observability/slos.py::SLO_CATALOG.WS_EVENT_DELIVERY` (target 99.5% / ≤ 200 ms / 30 d).

---

## 1. Trigger condition

This runbook activates when **any** of the following fires:

- `SloWsEventDeliveryFastBurn` (P0, 14.4× over 1 h, sustained 2 m) — page on-call immediately.
- `SloWsEventDeliverySlowBurn` (P1, 6× over 6 h, sustained 5 m) — ticket within 1 h.
- `RedisBusDisconnected` (V1.9 baseline, P0, 1 m) — derived signal that the bus itself is offline.

A "burn" means the proportion of WS events delivered inside 200 ms has dropped
below the budget's allowed share. The fast-burn rule exhausts the entire
30-day budget in roughly 1 hour; the slow-burn rule exhausts it in ~6 h if
left unchecked (Google SRE Workbook §5 burn-rate formula).

---

## 2. Diagnostic commands

### 2.1 Confirm the symptom

```promql
# p99 delivery latency over the last 5m vs SLO threshold
histogram_quantile(0.99,
  sum by (le) (rate(ws_event_delivery_latency_seconds_bucket[5m])))

# SLO budget remaining — fraction over the 30d window
1 -
  (sum_over_time(ws_event_delivery_latency_seconds_bucket{le="0.2"}[30d])
   / sum_over_time(ws_event_delivery_latency_seconds_count[30d]))
  / 0.995
```

### 2.2 Is Redis the culprit?

```promql
# Redis publish rate over the last 5m
sum(rate(redis_bus_publish_total[5m]))

# Cross-check with WS emit rate — if emit > publish, the bus is buffering locally
sum(rate(ws_events_emitted_total[5m])) - sum(rate(redis_bus_publish_total[5m]))
```

```bash
# Inside the novel-fusion-redis container
docker logs novel-fusion-redis --since 10m | grep -E "OOM|READONLY|MASTERDOWN"
redis-cli -h redis -p 6379 ping
redis-cli -h redis -p 6379 dbsize
```

### 2.3 Is the EventBus queue backing up?

```promql
# Per-(project, chapter) queue depth
max(ws_queue_depth) by (project_id, chapter_id)

# Rate of growth — gauge delta
deriv(ws_queue_depth[10m])
```

### 2.4 Network / multi-worker fan-out

```promql
# Subscribers vs publishes (if publish>subscriber_count, fan-out is broken)
sum(ws_events_emitted_total) by (job)
count(ws_events_delivered_total{kind="chapter-rendered"}) by (target)
```

```bash
# Tail the FastAPI / WS logs for errors in the last 10m
docker logs novel-fusion-web --since 10m | grep -iE "WebSocket|Disconnect|TimeoutError"
```

---

## 3. Common root causes (rank-ordered)

1. **`novel-fusion-redis` is down or partitioned.** Symptom: `redis_bus_publish_total` flat while `ws_events_emitted_total` climbs. Quick check: `docker ps | grep redis`. Check broker OOM (`- READONLY` errors) and DNS (`nslookup redis` inside the web container).
2. **Slow WebSocket client / dead subscriber.** Symptom: `ws_queue_depth{project_id,chapter_id}` rises for one bucket only. Mitigation: drop the subscriber (close the WS) — the queue will drain.
3. **Emit flood from publishing pipeline.** Symptom: `publishing_events_total{kind=pdf,success=true}` rate > 1/s concurrently with delivery p99 climb. Likely a bulk-export triggered by the user.
4. **Cross-worker Redis PSUBSCRIBE reconnect loop.** Symptom: `redis_bus_subscribe_total` rate near zero on at least one worker while publishes are normal. Inspect PSUBSCRIBE backoff logs.
5. **Network MTU / TLS overhead between regions.** Symptom: p99 climb is small (< 2× baseline) but sustained. Check `traceroute` and `mtr` between the web container and the Redis broker.
6. **`METRICS_TOKEN` flap** — a misconfigured Prometheus scrape dropping observations produces a misleadingly low delivery latency. Cross-check `up{job="web-monolith"} == 1` in Grafana.

---

## 4. Step-by-step remediation

### 4.1 Fast path (page responder)

1. **Page acknowledged → check PagerDuty incident state** and tag the incident with `slo_ws_event_delivery`.
2. **Open Grafana "SLO Overview" dashboard** → "Burn Rate Alerts" panel → look for the first time the 1 h burn crossed 14.4×.
3. **Run §2.1 first** to confirm symptom.
4. **If Redis is down (§2.2 + §3.1)**: `docker restart novel-fusion-redis`. Confirm with `redis-cli ping` returning `PONG`. The web container's PSUBSCRIBE loop auto-reconnects with exponential backoff (1 s → 30 s). Wait ~30 s and re-check §2.1.
5. **If a single queue is stuck (§3.2)**: identify the (project_id, chapter_id) bucket, dispatch a small script to `await ws_bus.drop_subscriber(project_id, chapter_id)`. Confirm gauge drops below 10 within 30 s.
6. **If cross-worker fan-out is broken (§3.4)**: `docker restart novel-fusion-web`. Confirm `redis_bus_subscribe_total` resumes incrementing on every worker.
7. **If still degraded after 15 minutes**: escalate per §5.

### 4.2 Slow path (1 h ticket)

Repeat §2 every 15 m. If burn rate stays above 6× for 6 h, escalate to §5 — the slow-burn has graduated to a sustained outage that consumes the entire 30-day budget.

### 4.3 Post-incident

- File a postmortem within 48 h using the standard V2.2 template.
- Append the SLO budget burned to the postmortem — `PromQL` snippet:

  ```promql
  1 -
    sum_over_time(ws_event_delivery_latency_seconds_bucket{le="0.2"}[30d])
    / sum_over_time(ws_event_delivery_latency_seconds_count[30d])
  ```

- If any of the §3 root causes repeats within 30 d, file a V2.2+ plan item to harden it.

---

## 5. Escalation path

| Tier | When to escalate | Owner |
|---|---|---|
| L1 (page responder) | Initial P0 page | On-call engineer (rotates weekly) |
| L2 | After 15 m with no recovery | Service owner — web-monolith lead |
| L3 | After 30 m or budget > 50% consumed | Platform engineering manager |
| L4 (post-mortem) | After 2 h or full budget consumed | Engineering director + product owner |

If the alarm has fired and the budget is **fully exhausted**, the V2.2 risk scenario
`R-WEB-V22-SLO-001` triggers a release freeze — see `fusion-manifest.json` §risk.
**Stop all non-critical merges** until the SLO is back inside the budget.

---

## 6. Related references

- ADR-0029 §3.2 (SLO burn-rate alerts).
- ADR-0024 §6 (publishing event volume + queue depth).
- `/dashboards/slo-overview.json` panels 1, 2, 6.
- `/dashboards/alerts.yml` group `novel-fusion-v2.2-slo-burn-rates`.
