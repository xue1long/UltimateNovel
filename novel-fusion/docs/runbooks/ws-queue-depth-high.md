# Runbook · ws-queue-depth-high.md

> **Applies to**: `SloWsQueueDepthFastBurn` (P0), `SloWsQueueDepthSlowBurn` (P1), `WSQueueDepthTooHigh` (V1.9 baseline).
> **SLO source**: `observability/slos.py::SLO_CATALOG.WS_QUEUE_DEPTH` (target 99% / depth < 100 / 30 d).

---

## 1. Trigger condition

This runbook activates when **any** of the following fires:

- `SloWsQueueDepthFastBurn` (P0 page) — 14.4× burn over 1 h.
- `SloWsQueueDepthSlowBurn` (P1 ticket) — 6× burn over 6 h.
- `WSQueueDepthTooHigh` (V1.9 baseline) — any single (project, chapter) bucket > 1000 for 5 m.

The V2.2 SLO sets the threshold at depth < 100 (p99). The V1.9 baseline
catch (1000) is a much looser cutoff — a P0 page from V2.2 implies the
queue has been growing for a long time.

---

## 2. Diagnostic commands

### 2.1 Confirm the symptom

```promql
# Max queue depth per (project_id, chapter_id) over the last 5m
max(ws_queue_depth) by (project_id, chapter_id)

# p99 across all buckets
quantile(0.99, ws_queue_depth)
```

### 2.2 Subscriber count cross-check

```bash
# For a stuck bucket, inspect the actual subscriber set
docker exec novel-fusion-web bash -c '
python -c "
from web_monolith.ws.progress import EventBus
import asyncio
async def count():
    bus = EventBus()
    subs = await bus.subscribers(\"<project_id>\", \"<chapter_id>\")
    print(len(subs))
asyncio.run(count())
"
'
```

### 2.3 Redis pub/sub backpressure

```promql
# Publish rate vs subscribe rate — if they diverge, fan-out is broken
sum(rate(redis_bus_publish_total[5m])) -
  sum(rate(redis_bus_subscribe_total[5m]))

# Cross-check with WS events delivered
sum(rate(ws_events_delivered_total[5m]))
```

```bash
# Slow consumer on Redis side
redis-cli -h redis -p 6379 CLIENT LIST | grep -E "idle=|cmd=subscribe"
redis-cli -h redis -p 6379 PUBSUB CHANNELS '*' | head -20
```

### 2.4 Network path

```bash
# End-to-end latency between web container and Redis
docker exec novel-fusion-web bash -c '
for i in 1 2 3; do
  time redis-cli -h redis -p 6379 ping
done
'
```

---

## 3. Common root causes (rank-ordered)

1. **Dead WebSocket client.** A subscriber that opened a socket but never reads. The queue fills and the gauge climbs. Mitigation: the publisher should `await asyncio.wait_for(consumer.recv(), timeout=2)` and prune slow consumers.
2. **Redis PSUBSCRIBE reconnect storm.** The Redis client tries PSUBSCRIBE in a loop; if it fails to subscribe, the in-memory EventBus fallback queues locally to the slow consumer.
3. **Emit flood.** A bulk publishing operation (e.g. "Export all chapters to PDF") bursts events faster than the slowest subscriber can drain. See `R-WEB-V18-001` for the documented behaviour.
4. **Subprocess pool exhaustion.** A `ThreadPoolExecutor(max_workers=4)` blocked on a slow network call, feeding the queue slower than producers emit.
5. **Project with thousands of stale chapter subscriptions.** Old chapters that nobody should care about still have subscribers. Run the `purge_stale_subscribers` cron (see deployment.md §H.2).

---

## 4. Step-by-step remediation

### 4.1 Fast path (P0 page)

1. Identify the stuck bucket:

   ```promql
   max(ws_queue_depth) by (project_id, chapter_id)
   ```

2. Drop the stale subscribers:

   ```bash
   docker exec novel-fusion-web bash -c '
   python -c "
   import asyncio
   from web_monolith.ws.progress import EventBus
   async def drop():
       bus = EventBus()
       dropped = await bus.drop_slow_subscribers(\"<project_id>\", \"<chapter_id>\", depth_threshold=100)
       print(\"dropped\", dropped)
   asyncio.run(drop())
   "
   '
   ```

3. Confirm the gauge drops within 30 s:

   ```promql
   max(ws_queue_depth{project_id="<project_id>", chapter_id="<chapter_id>"})
   ```

4. **If still high (§3.2 PSUBSCRIBE loop)**:
   - `docker restart novel-fusion-web` to reset the PSUBSCRIBE backoff loop.
5. **If still high (§3.3 emit flood)**:
   - Pause the bulk export job from the UI / API.
   - The fast-burn rules are designed to alarm before the queue saturates; if the publisher is still pumping, escalate to §5 L2.

### 4.2 Slow path (P1 ticket)

1. Run `purge_stale_subscribers` cron to drop chapters with no recent activity.
2. Verify `subscriber_timeout` config (default 90 s) is appropriate; raise to 300 s if a noisy-network environment.

### 4.3 Preventive

- Add a per-bucket `max_queue_depth=1000` fail-safe in `EventBus.publish()` — when the queue is full, drop the oldest event and emit a `ws_queue_overrun_total` counter.

---

## 5. Escalation path

| Tier | When to escalate | Owner |
|---|---|---|
| L1 | Initial P0 | On-call |
| L2 | After 15 m | Web-monolith lead |
| L3 | After 30 m or full budget consumed | Platform engineering manager |
| L4 | After 2 h | Engineering director |

---

## 6. Related references

- ADR-0022 §6.1 (R1 mitigation — unbounded queue).
- ADR-0024 §6 (publishing event volume).
- `/dashboards/slo-overview.json` panel 5.
- `/dashboards/novel-fusion-overview.json` panels "WS Queue Depth" + "WS EventBus Rate".
