<template>
  <!--
    MobileShell.vue — bottom navigation bar with three tabs
    (Editor / Chapters / Settings). Mirrors the bottom of `mobile.html`
    but uses Vue Router (V2.2 standard) so the same history API
    behaviour works inside the Tauri webview.
  -->
  <nav class="mobile-shell__nav" role="tablist" aria-label="Primary">
    <router-link
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="mobile-shell__tab"
      :class="{ 'is-active': isActive(tab.to) }"
      role="tab"
      :aria-selected="isActive(tab.to).toString()"
      :data-tab="tab.id"
    >
      <span class="mobile-shell__tab-label">{{ tab.label }}</span>
    </router-link>
  </nav>
</template>

<script>
export default {
  name: 'MobileShell',
  data() {
    return {
      tabs: [
        { id: 'editor',   label: 'Editor',   to: '/mobile/editor' },
        { id: 'chapters', label: 'Chapters', to: '/mobile/chapters' },
        { id: 'settings', label: 'Settings', to: '/mobile/settings' },
      ],
    };
  },
  methods: {
    isActive(route) {
      return this.$route.path === route;
    },
  },
};
</script>

<style scoped>
.mobile-shell__nav {
  display: flex;
  justify-content: space-around;
  align-items: center;
  padding: 8px 0;
  padding-bottom: calc(env(safe-area-inset-bottom) + 8px);
  background: #1f2937;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.mobile-shell__tab {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  /* WCAG 2.5.5: 44-px min tap target. */
  min-width: 44px;
  min-height: 44px;
  padding: 12px 16px;
  border-radius: 12px;
  text-decoration: none;
  color: #94a3b8;
  font-size: 14px;
  font-weight: 500;
}
.mobile-shell__tab.is-active {
  color: #38bdf8;
  background: rgba(56, 189, 248, 0.08);
}
</style>
