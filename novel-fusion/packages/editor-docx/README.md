# novel-fusion-editor-docx

DOCX + Word comments backend for L6 Editor in the novel-fusion system (Phase 3 W10).
Produces a publishable Office Open XML `.docx` file at the configured `output_path`,
with optional `word/comments.xml` for editor marginalia. Dispatches via the unified
`editor.render(chapter, protocol) -> output_path` interface, selected by
`fusion-manifest.public_api.protocol == "docx"`. Stdlib only — no `python-docx`,
no `lxml`; the OOXML is hand-assembled with `zipfile`. This makes the implementation
portable and license-clean (no third-party dependencies), per ADR-0003 §5.2.
