# novel-fusion-editor-markdown

Markdown-only backend for L6 Editor in the novel-fusion system.

Reads and writes `.md` files under the Canon project layout
(`设定/`, `大纲/`, `正文/chapters/`, `对标/`, `追踪/`).
Compatible with L2 Memory `MarkdownCanon` format (YAML frontmatter + markdown body).

- No rich text, no Tiptap, no DOCX.
- No external dependencies — stdlib only.
- Git-friendly plaintext.

## Usage

```python
from editor_md import MarkdownEditor, FileKind
from pathlib import Path

editor = MarkdownEditor(Path("./my-novel-project"))
ch = editor.read(FileKind.CHAPTER, "ch_005")
editor.write(ch)
```
