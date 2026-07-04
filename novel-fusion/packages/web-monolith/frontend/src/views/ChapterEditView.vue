<script setup lang="ts">
import { onMounted, ref, computed, watch } from "vue";
import { useRoute } from "vue-router";
import MarkdownEditor from "../components/MarkdownEditor.vue";
import MarkdownPreview from "../components/MarkdownPreview.vue";
import CommitButton from "../components/CommitButton.vue";
import AgentCard from "../components/AgentCard.vue";
import { useChaptersStore } from "../stores/chapters";
import { useAgentsStore } from "../stores/agents";

const props = defineProps<{ id: string }>();
const route = useRoute();
const store = useChaptersStore();
const agents = useAgentsStore();

// `doc` holds the Tiptap JSON document. The Tiptap editor emits new JSON on
// every update, which we forward to the commit button and preview pane.
const doc = ref<any>({ type: "doc", content: [{ type: "paragraph" }] });
const projectId = ref<string>((route.query.project_id as string) || "default");
const previewMode = ref<boolean>(false);

const agentResults = ref<Record<string, unknown>>({});
const agentLoading = ref<string | null>(null);

// `plainText` is recomputed from the doc so the word/char counts and the
// commit body_md field stay meaningful even though the canonical content
// is now Tiptap JSON. We approximate by concatenating all `text` leaves.
const plainText = computed(() => {
  const parts: string[] = [];
  function walk(node: any) {
    if (!node) return;
    if (node.type === "text" && typeof node.text === "string") {
      parts.push(node.text);
    }
    if (Array.isArray(node.content)) {
      for (const c of node.content) walk(c);
    }
    if (node.type === "paragraph" || node.type === "heading" || node.type === "listItem" ||
        node.type === "codeBlock" || node.type === "blockquote") {
      parts.push("\n");
    }
  }
  walk(doc.value);
  return parts.join("");
});

const wordCount = computed(() =>
  plainText.value.trim().split(/\s+/).filter(Boolean).length,
);
const charCount = computed(() => plainText.value.length);

onMounted(async () => {
  await agents.fetchAll();
  const c = await store.getOne(projectId.value, props.id);
  if (c) {
    // W2 stored chapters as plain markdown text in `body_md`. For W3 we
    // wrap that string in a paragraph so the Tiptap editor has something
    // to render; canonical JSON docs will arrive in future commits.
    if (c.body_md && c.body_md.trim()) {
      doc.value = {
        type: "doc",
        content: [{ type: "paragraph", content: [{ type: "text", text: c.body_md }] }],
      };
    } else {
      doc.value = { type: "doc", content: [{ type: "paragraph" }] };
    }
  }
});

async function runAgent(name: string) {
  agentLoading.value = name;
  try {
    const r = await agents.invoke(name, plainText.value);
    agentResults.value = { ...agentResults.value, [name]: r };
  } finally {
    agentLoading.value = null;
  }
}

// Reset preview mode if the doc becomes empty (no-op safety).
watch(doc, () => { /* trigger reactivity */ });
</script>

<template>
  <div>
    <h2>Chapter: {{ id }}</h2>
    <div class="muted">
      Project: {{ projectId }} · Words: {{ wordCount }} · Chars: {{ charCount }} · Format: Tiptap JSON
    </div>

    <!-- Single editor instance; toggled between edit / preview by editable prop -->
    <MarkdownEditor v-model="doc" :editable="!previewMode" />

    <div class="row" style="margin: 12px 0; gap: 12px;">
      <button class="btn" @click="previewMode = !previewMode">
        {{ previewMode ? "Edit" : "Preview" }}
      </button>
      <CommitButton :project-id="projectId" :chapter-id="id" :body="plainText" />
      <RouterLink :to="`/quality?chapter_id=${id}`" class="btn">Quality review</RouterLink>
    </div>

    <MarkdownPreview
      v-if="previewMode"
      :doc="doc"
      :chapter-id="id"
      :project-id="projectId"
    />

    <h3>L4 Agents</h3>
    <div class="card">
      <div v-for="a in agents.agents" :key="a.name" style="margin-bottom: 12px">
        <AgentCard :agent="a" :loading="agentLoading === a.name" :result="agentResults[a.name]"
                   @invoke="runAgent(a.name)" />
      </div>
    </div>
  </div>
</template>