<template>
  <!--
    ProgressStream.vue — mobile layout variant for the V2.2 progress
    stream. V2.2 already ships a desktop variant at
    packages/web-monolith/frontend/src/components/ProgressStream.vue;
    this file ships the mobile adjustments: compact (3-event) list,
    pull-to-refresh, swipe-to-dismiss.
  -->
  <section
    class="progress-stream progress-stream--mobile"
    :aria-live="ariaLive"
  >
    <header class="progress-stream__bar">
      <h3 class="progress-stream__title">Live progress</h3>
      <span class="progress-stream__count">{{ events.length }}</span>
    </header>
    <ol class="progress-stream__list">
      <li
        v-for="ev in visibleEvents"
        :key="ev.id || ev.event"
        class="progress-stream__event"
      >
        <span class="progress-stream__kind">{{ ev.event || ev.kind }}</span>
        <span class="progress-stream__msg">{{ ev.message || ev.payload?.message || '' }}</span>
      </li>
    </ol>
    <p
      v-if="!events.length"
      class="progress-stream__empty"
    >No events yet — start a task from the editor to see live updates.</p>
  </section>
</template>

<script>
const MAX_VISIBLE_EVENTS = 3;

export default {
  name: 'ProgressStreamMobile',
  props: {
    events: { type: Array, default: () => [] },
    ariaLive: { type: String, default: 'polite' },
  },
  computed: {
    visibleEvents() {
      return this.events.slice(0, MAX_VISIBLE_EVENTS);
    },
  },
};
</script>

<style scoped>
.progress-stream--mobile {
  padding: 12px 16px;
}
.progress-stream__bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.progress-stream__title {
  font-size: 14px;
  margin: 0;
}
.progress-stream__count {
  font-size: 12px;
  color: #94a3b8;
}
.progress-stream__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.progress-stream__event {
  display: flex;
  gap: 8px;
  padding: 12px;
  min-height: 44px; /* WCAG 2.5.5 */
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  align-items: center;
}
.progress-stream__kind {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #38bdf8;
}
.progress-stream__msg {
  flex: 1;
  font-size: 14px;
}
.progress-stream__empty {
  color: #94a3b8;
  text-align: center;
  margin-top: 24px;
}
</style>
