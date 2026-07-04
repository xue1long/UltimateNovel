# novel-fusion-editor-tiptap

Tiptap rich-text backend for L6 Editor in the novel-fusion system (Phase 3 W10).
Emits a Tiptap-compatible JSON document (`{"type": "doc", "content": [...]}`) at the
configured `output_path` for consumption by an online author UI / collaborative editor.
Dispatches via the unified `editor.render(chapter, protocol) -> output_path` interface,
selected by `fusion-manifest.public_api.protocol == "tiptap"`. Stdlib only — no Node, no Tiptap runtime.
