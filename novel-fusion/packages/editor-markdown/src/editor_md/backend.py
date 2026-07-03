"""L6 Editor: Markdown-only backend (neuro-book inspired).

Reads/writes .md files under the project Canon layout.
Compatible with L2 Memory MarkdownCanon format.
"""

from dataclasses import dataclass
from pathlib import Path
from enum import Enum
from typing import Optional


class FileKind(str, Enum):
    SETTING = "设定"
    OUTLINE = "大纲"
    CHAPTER = "正文"
    BENCHMARK = "对标"
    TRACKING = "追踪"


@dataclass
class EditorFile:
    kind: FileKind
    name: str                          # e.g. "world" or "ch_005"
    frontmatter: dict                  # YAML frontmatter
    body: str                          # markdown body
    path: str                          # relative to project root


class MarkdownEditor:
    """Minimal markdown editor for L2 Canon files.

    Usage:
        editor = MarkdownEditor(Path("./my-novel-project"))
        files = editor.list_chapters()
        ch = editor.read(FileKind.CHAPTER, "ch_005")
        editor.write(ch)
    """

    def __init__(self, project_root: Path):
        self.root = project_root
        for kind in FileKind:
            (self.root / kind.value).mkdir(parents=True, exist_ok=True)

    def read(self, kind: FileKind, name: str) -> EditorFile:
        path = self.root / kind.value / f"{name}.md"
        if not path.exists():
            return EditorFile(kind=kind, name=name, frontmatter={},
                              body="", path=str(path.relative_to(self.root)))
        text = path.read_text(encoding="utf-8")
        fm, body = self._parse_frontmatter(text)
        return EditorFile(kind=kind, name=name, frontmatter=fm,
                          body=body, path=str(path.relative_to(self.root)))

    def write(self, f: EditorFile) -> None:
        path = self.root / f.path
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["---"]
        for k, v in f.frontmatter.items():
            lines.append(f"{k}: {v}")
        lines.append("---")
        lines.append("")
        lines.append(f.body)
        path.write_text("\n".join(lines), encoding="utf-8")

    def list_chapters(self) -> list[str]:
        d = self.root / FileKind.CHAPTER.value / "chapters"
        if not d.exists():
            return []
        return sorted([p.stem for p in d.glob("ch_*.md")])

    def list_files(self, kind: FileKind) -> list[str]:
        d = self.root / kind.value
        if not d.exists():
            return []
        return sorted([p.stem for p in d.glob("*.md")])

    @staticmethod
    def _parse_frontmatter(text: str) -> tuple[dict, str]:
        if text.startswith("---"):
            parts = text.split("---", 2)
            if len(parts) >= 3:
                fm = {}
                for line in parts[1].strip().split("\n"):
                    if ":" in line:
                        k, v = line.split(":", 1)
                        fm[k.strip()] = v.strip()
                return fm, parts[2].strip()
        return {}, text.strip()
