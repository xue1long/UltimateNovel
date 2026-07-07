<script setup lang="ts">
import { onMounted, ref, computed } from "vue";
import { useRouter } from "vue-router";
import { useChaptersStore } from "../stores/chapters";
import ProgressStream from "../components/ProgressStream.vue";

const props = defineProps<{ id: string }>();
const store = useChaptersStore();
const router = useRouter();
const newChapterId = ref("");
const newTitle = ref("");

// Phase 4 W4 — chapter selector drives the WS subscription.  When no
// chapter is selected the ProgressStream stays unmounted (no leak).
const selectedChapterId = ref<string | null>(null);
const selectedChapter = computed(() =>
  store.chapters.find((c) => c.chapter_id === selectedChapterId.value) ?? null,
);

onMounted(() => store.fetchForProject(props.id));

async function createChapter() {
  if (!newChapterId.value.trim()) return;
  const c = await store.create({
    project_id: props.id,
    chapter_id: newChapterId.value,
    title: newTitle.value || newChapterId.value,
    body_md: `# ${newTitle.value || newChapterId.value}\n\nStart writing...`,
  });
  if (c) {
    router.push(`/chapters/${c.chapter_id}?project_id=${props.id}`);
  }
}
</script>

<template>
  <div>
    <h2>Project: {{ id }}
      <!-- Task 5.5 — Analytics Dashboard -->
      <RouterLink :to="`/projects/${id}/analytics`" class="btn" style="margin-left:16px">分析仪表板</RouterLink>
    </h2>
    <div class="card">
      <h3>New chapter</h3>
      <div class="row">
        <input v-model="newChapterId" placeholder="ch_001" />
        <input v-model="newTitle" placeholder="Title" />
        <button class="btn btn-primary" @click="createChapter">Create</button>
      </div>
    </div>
    <div class="card">
      <h3>Chapters</h3>
      <div v-if="store.chapters.length === 0" class="muted">No chapters yet.</div>
      <div v-for="c in store.chapters" :key="c.chapter_id" class="list-row">
        <div>
          <strong>{{ c.title }}</strong>
          <span class="muted"> · {{ c.chapter_id }} · {{ c.state }} · {{ c.word_count }} words</span>
        </div>
        <div class="row">
          <button class="btn" :class="{ selected: c.chapter_id === selectedChapterId }"
                  @click="selectedChapterId = (selectedChapterId === c.chapter_id ? null : c.chapter_id)">
            {{ selectedChapterId === c.chapter_id ? "Unwatch" : "Watch" }}
          </button>
          <button class="btn" @click="router.push(`/chapters/${c.chapter_id}?project_id=${id}`)">
            Edit
          </button>
        </div>
      </div>
    </div>

    <!-- Phase 4 W4 — Live progress panel for the selected chapter. -->
    <ProgressStream
      v-if="selectedChapterId"
      :project-id="id"
      :chapter-id="selectedChapterId"
    />
  </div>
</template>

<style scoped>
.btn.selected {
  background: #1976d2;
  color: #fff;
}
</style>