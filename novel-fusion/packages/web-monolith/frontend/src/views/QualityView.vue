<script setup lang="ts">
import { ref } from "vue";
import { useRoute } from "vue-router";
import QualityVerdict from "../components/QualityVerdict.vue";
import { reviewChapter } from "../api/quality";
import type { QualityVerdict as Verdict } from "../api/client";

const route = useRoute();
const chapterId = ref<string>((route.query.chapter_id as string) || "ch_001");
const body = ref("# Demo\n\nA chapter with words words words words words.");
const verdict = ref<Verdict | null>(null);
const error = ref<string | null>(null);

async function run() {
  error.value = null;
  verdict.value = null;
  try {
    verdict.value = await reviewChapter({
      chapter_id: chapterId.value,
      body_md: body.value,
    });
  } catch (e) {
    error.value = (e as Error).message;
  }
}
</script>

<template>
  <div>
    <h2>Quality Review</h2>
    <div class="card">
      <div class="row">
        <input v-model="chapterId" placeholder="chapter id" />
        <button class="btn btn-primary" @click="run">Review</button>
      </div>
      <textarea v-model="body" rows="6" style="width: 100%; margin-top: 8px"></textarea>
    </div>
    <div v-if="error" class="error">{{ error }}</div>
    <QualityVerdict v-if="verdict" :verdict="verdict" />
  </div>
</template>