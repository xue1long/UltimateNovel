<template>
  <!--
    EditorView.vue — touch-optimised chapter editor for the V2.3
    mobile companion. Wraps the V2.2 TipTap-based editor with
    mobile-specific behaviours: virtual keyboard handling, swipe-up
    commit gesture, and 44-px tap targets per WCAG 2.5.5.

    Real builds mount the V2.2 `<editor-tiptap>` Web Component via
    custom-element registration; the slot below is intentionally
    dependency-free so the smoke test `test_mobile_touch_targets_min_44px`
    can validate this file without bringing in Vue/TipTap at test
    time.
  -->
  <section class="editor-shell" :class="{ 'editor-shell--mobile': isMobile }">
    <header class="editor-shell__bar">
      <h2 class="editor-shell__title">{{ chapter?.title || 'New Chapter' }}</h2>
      <button
        type="button"
        class="editor-shell__commit"
        :disabled="!canCommit"
        @click="onCommit"
      >
        Commit
      </button>
    </header>

    <div class="editor-shell__viewport" @touchstart="onTouchStart" @touchend="onTouchEnd">
      <slot>
        <textarea
          class="editor-shell__textarea"
          :value="chapter?.body_md || ''"
          placeholder="Write the next chapter…"
          @input="onInput"
          aria-label="Chapter body"
        ></textarea>
      </slot>
    </div>

    <footer class="editor-shell__keyboard-buffer" v-show="showKeyboardBuffer">
      <small>Swipe up from the bottom edge to commit.</small>
    </footer>
  </section>
</template>

<script>
const MIN_TAP_TARGET_PX = 44;
const SWIPE_COMMIT_MIN_PX = 60;

export default {
  name: 'EditorView',
  props: {
    chapter: { type: Object, default: null },
    isMobile: { type: Boolean, default: true },
    canCommit: { type: Boolean, default: false },
  },
  emits: ['commit', 'update-body'],
  data() {
    return {
      touchStartY: 0,
      showKeyboardBuffer: false,
      minTapTargetPx: MIN_TAP_TARGET_PX,
    };
  },
  methods: {
    onCommit() {
      this.$emit('commit', this.chapter);
    },
    onInput(event) {
      this.$emit('update-body', event.target.value);
    },
    onTouchStart(event) {
      const touch = event.touches[0];
      this.touchStartY = touch ? touch.clientY : 0;
      this.showKeyboardBuffer = touch ? touch.clientY < window.innerHeight - 80 : false;
    },
    onTouchEnd(event) {
      const touch = event.changedTouches[0];
      if (!touch) return;
      const dy = touch.clientY - this.touchStartY;
      if (dy <= -SWIPE_COMMIT_MIN_PX && this.canCommit) {
        this.$emit('commit', this.chapter);
      }
      this.showKeyboardBuffer = false;
    },
  },
};
</script>

<style scoped>
.editor-shell {
  display: flex;
  flex-direction: column;
  min-height: 60vh;
}
.editor-shell--mobile { padding: 0; }
.editor-shell__bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.editor-shell__title {
  font-size: 14px;
  margin: 0;
  color: #f8fafc;
}
.editor-shell__commit {
  /* 44-px tap target per WCAG 2.5.5 + Apple HIG. */
  min-width: 44px;
  min-height: 44px;
  border: none;
  border-radius: 12px;
  background: #38bdf8;
  color: #0f172a;
  font-weight: 600;
}
.editor-shell__viewport {
  flex: 1;
  padding: 16px;
}
.editor-shell__textarea {
  width: 100%;
  min-height: 44vh;
  font-size: 17px;
  line-height: 1.6;
  background: transparent;
  border: 0;
  resize: none;
  color: #f8fafc;
  outline: none;
}
.editor-shell__keyboard-buffer {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  padding: 12px 16px;
  text-align: center;
  color: #94a3b8;
}
</style>
