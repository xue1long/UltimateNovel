<script setup lang="ts">
/**
 * DirectionCards.vue — V1.4 Task 7.3.3
 *
 * Grid of rich direction cards for writing system / style selection
 * during project initialization.
 *
 * Each card shows:
 *   - Writing system name (zh + en)
 *   - One-line description
 *   - Visual preview of prose style (sample text rendered in that style)
 *   - Mood tag
 *
 * Grid: 3 columns on desktop, 1 on mobile.
 * Click to select, emits `select(writingSystemId)`.
 */
import { computed } from "vue";

// ─── Types ────────────────────────────────────────────────────────────────────

export interface DirectionCard {
  id: string;
  name: string;        // English name
  nameZh: string;      // Chinese name
  description: string; // English one-liner
  descriptionZh: string; // Chinese one-liner
  mood?: string;       // e.g. "冷峻", "诗意", "硬朗"
  // Sample prose to render in the card's style
  sampleText?: string;
  // Visual palette swatches (optional)
  palette?: string[];
  // References / influences (optional)
  references?: string[];
  // Voice rules for style rendering
  voiceRules?: {
    sentenceLength?: "short" | "medium" | "long";
    punctuation?: "minimal" | "moderate" | "rich";
    rhythm?: "staccato" | "flowing" | "varied";
  };
}

// ─── Props / Emits ────────────────────────────────────────────────────────────

const props = defineProps<{
  cards: DirectionCard[];
  selectedId?: string | null;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  (e: "select", id: string): void;
}>();

// ─── Computed ─────────────────────────────────────────────────────────────────

const selected = computed(() => props.selectedId ?? null);

// ─── Style rendering helpers ──────────────────────────────────────────────────

function cardStyle(card: DirectionCard): Record<string, string> {
  const rules = card.voiceRules;
  const fontFamily =
    card.id === "cormac-mccarthy"
      ? "Georgia, serif"
      : card.id === "hemingway"
        ? "'Courier New', Courier, monospace"
        : card.id === "default" || card.id === "no-spec"
          ? "'Georgia', 'Noto Serif SC', 'Songti SC', serif"
          : "Georgia, serif";

  const fontSize =
    rules?.sentenceLength === "short" ? "14px"
    : rules?.sentenceLength === "long" ? "12px"
    : "13px";

  const lineHeight =
    rules?.rhythm === "staccato" ? "1.5"
    : rules?.rhythm === "flowing" ? "2.0"
    : "1.7";

  return {
    fontFamily,
    fontSize,
    lineHeight,
  };
}

const DEFAULT_SAMPLE = "夜色降临在河面上，雾气从水边升起，缓慢而沉默，像某种无法言说的思念。远处的灯塔亮了，光柱扫过黑暗的水面，一明一暗，仿佛在说一个永远不会结束的故事。";

function getSample(card: DirectionCard): string {
  return card.sampleText ?? card.descriptionZh ?? DEFAULT_SAMPLE;
}

// ─── Event ────────────────────────────────────────────────────────────────────

function select(card: DirectionCard) {
  if (!props.disabled) {
    emit("select", card.id);
  }
}
</script>

<template>
  <div class="direction-cards" :class="{ disabled }">
    <div class="direction-cards-grid">
      <label
        v-for="card in cards"
        :key="card.id"
        class="direction-card"
        :class="{
          'direction-card--selected': card.id === selected,
          'direction-card--disabled': disabled,
        }"
        @click="select(card)"
      >
        <!-- Hidden radio (for form binding) -->
        <input
          type="radio"
          name="writing-direction"
          :value="card.id"
          :checked="card.id === selected"
          :disabled="disabled"
          @change="select(card)"
          class="direction-card-input"
        />

        <!-- Header: name + selected badge -->
        <div class="direction-card-head">
          <div class="direction-card-title">
            <span class="direction-card-name-zh">{{ card.nameZh }}</span>
            <span class="direction-card-name-en">{{ card.name }}</span>
          </div>
          <span v-if="card.id === selected" class="direction-card-pill">
            已选择
          </span>
        </div>

        <!-- Mood tag -->
        <div v-if="card.mood" class="direction-card-mood">
          {{ card.mood }}
        </div>

        <!-- Prose style preview -->
        <div class="direction-card-prose" :style="cardStyle(card)">
          <p>{{ getSample(card) }}</p>
        </div>

        <!-- Palette swatches -->
        <div v-if="card.palette && card.palette.length > 0" class="direction-card-swatches">
          <span
            v-for="(color, i) in card.palette.slice(0, 6)"
            :key="i"
            class="direction-card-swatch"
            :style="{ background: color }"
            :title="color"
          />
        </div>

        <!-- References -->
        <div v-if="card.references && card.references.length > 0" class="direction-card-refs">
          <span class="direction-card-refs-label">参考</span>
          {{ card.references.slice(0, 3).join(" · ") }}
        </div>

        <!-- Description -->
        <p class="direction-card-desc">{{ card.descriptionZh }}</p>
      </label>
    </div>
  </div>
</template>

<style scoped>
.direction-cards {
  width: 100%;
}

.direction-cards.disabled {
  pointer-events: none;
  opacity: 0.6;
}

.direction-cards-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

@media (max-width: 768px) {
  .direction-cards-grid {
    grid-template-columns: 1fr;
  }
}

.direction-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  border: 2px solid #e8e8e8;
  border-radius: 12px;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.1s;
  background: #fff;
  position: relative;
}

.direction-card:hover {
  border-color: #b0c4ff;
  box-shadow: 0 4px 16px rgba(107, 138, 253, 0.12);
  transform: translateY(-1px);
}

.direction-card--selected {
  border-color: #6b8afd;
  background: #f8f9ff;
  box-shadow: 0 4px 20px rgba(107, 138, 253, 0.2);
}

.direction-card--disabled {
  cursor: not-allowed;
  opacity: 0.65;
}

.direction-card-input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
}

.direction-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.direction-card-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.direction-card-name-zh {
  font-size: 15px;
  font-weight: 700;
  color: #1a1a1a;
}

.direction-card-name-en {
  font-size: 11px;
  color: #aaa;
}

.direction-card-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 10px;
  background: #6b8afd;
  color: #fff;
  white-space: nowrap;
  flex-shrink: 0;
}

.direction-card-mood {
  display: inline-block;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  background: #e8e4df;
  color: #666;
  font-family: system-ui, sans-serif;
  align-self: flex-start;
}

.direction-card-prose {
  flex: 1;
  padding: 10px 12px;
  background: #fafaf8;
  border-radius: 6px;
  border: 1px solid #f0ede8;
  overflow: hidden;
}

.direction-card-prose p {
  margin: 0;
  color: #222;
  /* line-height / font-size set via inline style from cardStyle() */
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
}

.direction-card-swatches {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}

.direction-card-swatch {
  display: inline-block;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1px solid rgba(0,0,0,0.08);
}

.direction-card-refs {
  font-size: 11px;
  color: #888;
  line-height: 1.4;
}

.direction-card-refs-label {
  font-weight: 600;
  color: #aaa;
  margin-right: 4px;
}

.direction-card-desc {
  font-size: 12px;
  color: #666;
  line-height: 1.5;
  margin: 0;
}
</style>