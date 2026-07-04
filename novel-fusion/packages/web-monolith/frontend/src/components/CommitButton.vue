<script setup lang="ts">
import { ref } from "vue";
import { commitChapter } from "../api/chapters";

const props = defineProps<{
  projectId: string;
  chapterId: string;
  body: string;
}>();

const status = ref<"idle" | "running" | "ok" | "err">("idle");
const message = ref<string>("");

async function commit() {
  status.value = "running";
  message.value = "";
  try {
    const r = await commitChapter({
      project_id: props.projectId,
      chapter_id: props.chapterId,
      body_md: props.body,
      frontmatter: {},
      active_foreshadows: [],
    });
    status.value = "ok";
    message.value = `Committed ${r.commit_id} (state=${r.state})`;
  } catch (e) {
    status.value = "err";
    message.value = (e as Error).message;
  }
}
</script>

<template>
  <div>
    <button class="btn btn-primary" :disabled="status === 'running'" @click="commit">
      {{ status === "running" ? "Committing…" : "Commit chapter" }}
    </button>
    <span v-if="status === 'ok'" class="success" style="margin-left:8px">{{ message }}</span>
    <span v-if="status === 'err'" class="error" style="margin-left:8px">{{ message }}</span>
  </div>
</template>