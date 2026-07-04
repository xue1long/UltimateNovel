<script setup lang="ts">
import { onBeforeUnmount, watch } from "vue";
import { useEditor, EditorContent } from "@tiptap/vue-3";
import StarterKit from "@tiptap/starter-kit";
import Link from "@tiptap/extension-link";
import Placeholder from "@tiptap/extension-placeholder";

// Props: modelValue is a Tiptap JSON document (or empty string for new chapter).
const props = defineProps<{
  modelValue: any;
  editable?: boolean;
  placeholder?: string;
}>();
const emit = defineEmits<{
  (e: "update:modelValue", value: any): void;
}>();

const editor = useEditor({
  content: props.modelValue || { type: "doc", content: [{ type: "paragraph" }] },
  editable: props.editable !== false,
  extensions: [
    StarterKit.configure({
      heading: { levels: [1, 2, 3] },
    }),
    Link.configure({
      openOnClick: false,
      autolink: true,
    }),
    Placeholder.configure({
      placeholder: props.placeholder || "Start writing your chapter...",
    }),
  ],
  onUpdate: ({ editor }) => {
    emit("update:modelValue", editor.getJSON());
  },
});

// Keep editor content in sync with parent (e.g. when loading a saved chapter).
watch(
  () => props.modelValue,
  (val) => {
    if (!editor.value) return;
    const current = editor.value.getJSON();
    if (JSON.stringify(current) !== JSON.stringify(val)) {
      editor.value.commands.setContent(val || { type: "doc", content: [{ type: "paragraph" }] }, false);
    }
  },
);

// React to editable prop changes (preview mode toggle).
watch(
  () => props.editable,
  (val) => {
    if (!editor.value) return;
    editor.value.setEditable(val !== false);
  },
);

onBeforeUnmount(() => {
  editor.value?.destroy();
});

function setLink() {
  if (!editor.value) return;
  const prev = editor.value.getAttributes("link").href || "";
  const url = window.prompt("Link URL", prev);
  if (url === null) return;
  if (url === "") {
    editor.value.chain().focus().extendMarkRange("link").unsetLink().run();
    return;
  }
  editor.value.chain().focus().extendMarkRange("link").setLink({ href: url }).run();
}
</script>

<template>
  <div class="card tiptap-wrapper">
    <h3>Editor</h3>
    <!-- Toolbar (visible only when editable) -->
    <div v-if="editor && editable !== false" class="tiptap-toolbar">
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('bold') }"
        @click="editor.chain().focus().toggleBold().run()"
      >B</button>
      <button
        type="button"
        class="btn em"
        :class="{ active: editor.isActive('italic') }"
        @click="editor.chain().focus().toggleItalic().run()"
      >I</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('heading', { level: 1 }) }"
        @click="editor.chain().focus().toggleHeading({ level: 1 }).run()"
      >H1</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('heading', { level: 2 }) }"
        @click="editor.chain().focus().toggleHeading({ level: 2 }).run()"
      >H2</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('bulletList') }"
        @click="editor.chain().focus().toggleBulletList().run()"
      >List</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('link') }"
        @click="setLink"
      >Link</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('blockquote') }"
        @click="editor.chain().focus().toggleBlockquote().run()"
      >Quote</button>
      <button
        type="button"
        class="btn"
        :class="{ active: editor.isActive('codeBlock') }"
        @click="editor.chain().focus().toggleCodeBlock().run()"
      >&lt;/&gt;</button>
    </div>
    <EditorContent :editor="editor" class="tiptap-content" />
  </div>
</template>

<style scoped>
.tiptap-wrapper { padding: 12px; }
.tiptap-toolbar {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  margin-bottom: 8px;
  border-bottom: 1px solid #e5e7eb;
}
.tiptap-toolbar .btn { min-width: 36px; padding: 4px 8px; font-size: 13px; }
.tiptap-toolbar .btn.em { font-style: italic; }
.tiptap-toolbar .btn.active { background: #2563eb; color: #fff; border-color: #2563eb; }
.tiptap-content :deep(.ProseMirror) {
  min-height: 320px;
  padding: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 4px;
  background: #fff;
  font-size: 14px;
  line-height: 1.5;
}
.tiptap-content :deep(.ProseMirror:focus) { outline: 2px solid #2563eb; outline-offset: -2px; }
.tiptap-content :deep(.ProseMirror p.is-editor-empty:first-child::before) {
  content: attr(data-placeholder);
  float: left;
  color: #9ca3af;
  pointer-events: none;
  height: 0;
}
.tiptap-content :deep(h1) { font-size: 1.8em; margin: 0.5em 0; }
.tiptap-content :deep(h2) { font-size: 1.4em; margin: 0.5em 0; }
.tiptap-content :deep(h3) { font-size: 1.2em; margin: 0.5em 0; }
.tiptap-content :deep(blockquote) {
  border-left: 3px solid #d1d5db;
  padding-left: 12px;
  color: #4b5563;
}
.tiptap-content :deep(pre) {
  background: #f3f4f6;
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.tiptap-content :deep(code) {
  background: #f3f4f6;
  padding: 1px 4px;
  border-radius: 3px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.tiptap-content :deep(a) { color: #2563eb; text-decoration: underline; }
.tiptap-content :deep(ul), .tiptap-content :deep(ol) { padding-left: 24px; }
.tiptap-content :deep(hr) { border: none; border-top: 1px solid #e5e7eb; margin: 1em 0; }
</style>