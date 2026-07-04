<script setup lang="ts">
/**
 * ProgressStream — Phase 4 W4 component
 *
 * Subscribes to /ws/projects/{pid}/chapters/{cid}/progress and renders
 * the 4 ADR-0022 §6.1 event kinds with a progress bar driven by
 * ``event.progress.{current,total}``.
 *
 * Auto-reconnect is handled by :class:`ProgressStream` (exponential
 * back-off, capped at 30s).  The component tears the connection down
 * on unmount via the ``onBeforeUnmount`` hook.
 */
import { computed, onBeforeUnmount, ref } from "vue";
import { ProgressStream } from "../api/ws";
import type { ProgressEvent } from "../api/ws";

const props = defineProps<{
  projectId: string;
  chapterId: string;
  /** Max events to keep in the rolling history (oldest are dropped). */
  maxHistory?: number;
}>();

const events = ref<ProgressEvent[]>([]);
const lastEvent = ref<ProgressEvent | null>(null);
const connectionState = ref<"idle" | "connecting" | "open" | "closed">("idle");

const stream = new ProgressStream(props.projectId, props.chapterId, (frame) => {
  if (frame.type === "ready") {
    connectionState.value = "open";
    return;
  }
  if (frame.type === "event") {
    lastEvent.value = frame.event;
    events.value.unshift(frame.event);
    const cap = props.maxHistory ?? 20;
    if (events.value.length > cap) events.value.length = cap;
  }
  // pong / keepalive / eos are not surfaced in the UI; the keepalive
  // timer on the client side handles liveness.
});

stream.open();
connectionState.value = "connecting";

onBeforeUnmount(() => stream.close());

const progressPct = computed(() => {
  if (!lastEvent.value) return 0;
  const { current, total } = lastEvent.value.progress;
  if (!total) return 0;
  return Math.min(100, Math.round((current / total) * 100));
});

function kindClass(kind: string): string {
  return `kind-badge kind-${kind}`;
}
</script>

<template>
  <div class="card progress-stream" data-test="progress-stream">
    <header class="row">
      <h3>Live progress</h3>
      <span class="conn-state" :data-state="connectionState">{{ connectionState }}</span>
    </header>

    <div v-if="lastEvent" class="progress-bar">
      <div class="progress-fill" :style="{ width: progressPct + '%' }" />
      <span class="progress-label">
        {{ lastEvent.progress.current }} / {{ lastEvent.progress.total }} ({{ progressPct }}%)
      </span>
    </div>
    <div v-else class="muted">Waiting for first event…</div>

    <ul class="event-list" data-test="event-list">
      <li v-for="ev in events" :key="ev.event_id" class="event-row">
        <span :class="kindClass(ev.kind)">{{ ev.kind }}</span>
        <span class="ev-meta">
          r{{ ev.round ?? "-" }} · {{ new Date(ev.ts).toLocaleTimeString() }}
        </span>
        <code class="ev-payload">{{ JSON.stringify(ev.payload) }}</code>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.progress-stream header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.conn-state {
  font-size: 0.8em;
  padding: 0.1em 0.5em;
  border-radius: 4px;
  background: #eee;
}
.conn-state[data-state="open"] {
  background: #c8e6c9;
}
.conn-state[data-state="closed"] {
  background: #ffcdd2;
}
.progress-bar {
  position: relative;
  height: 18px;
  background: #f0f0f0;
  border-radius: 9px;
  overflow: hidden;
  margin: 0.5em 0;
}
.progress-fill {
  background: #4caf50;
  height: 100%;
  transition: width 0.2s ease;
}
.progress-label {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.75em;
  color: #333;
}
.event-list {
  list-style: none;
  padding: 0;
  margin: 0.5em 0 0 0;
  max-height: 240px;
  overflow-y: auto;
}
.event-row {
  display: flex;
  align-items: center;
  gap: 0.5em;
  font-size: 0.85em;
  padding: 0.2em 0;
  border-bottom: 1px solid #f3f3f3;
}
.kind-badge {
  font-weight: 600;
  font-size: 0.7em;
  padding: 0.15em 0.5em;
  border-radius: 4px;
  background: #ddd;
}
.kind-commit {
  background: #c8e6c9;
}
.kind-revise {
  background: #fff9c4;
}
.kind-gate {
  background: #bbdefb;
}
.kind-failed {
  background: #ffcdd2;
}
.ev-meta {
  color: #888;
}
.ev-payload {
  flex: 1;
  font-size: 0.8em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #555;
}
</style>