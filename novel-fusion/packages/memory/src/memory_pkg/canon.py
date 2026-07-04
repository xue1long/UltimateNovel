"""L2 five-tier memory — Markdown Canon projection (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- Read/write Markdown files with YAML frontmatter
- Categories: 设定/ 大纲/ 正文/ 对标/ 追踪/
- Each file is a single Markdown document with YAML frontmatter
- Frontmatter parsed with stdlib (no PyYAML dependency required)
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

__version__ = "1.0.0"


CATEGORIES: tuple[str, ...] = ("设定", "大纲", "正文", "对标", "追踪")


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter from a Markdown document.

    Frontmatter format:
        ---
        key: value
        key2: value2
        ---
        body...

    We implement a minimal YAML-like parser using stdlib only (no PyYAML).
    Supports: strings, integers, floats, booleans, lists, nested dicts (1 level).

    Args:
        text: The full document text

    Returns:
        (frontmatter_dict, body_str)
    """
    # Match frontmatter at the start of the file
    pattern = re.compile(
        r"\A---\s*\n(.*?)\n---\s*\n?(.*)",
        re.DOTALL,
    )
    m = pattern.match(text)
    if not m:
        return {}, text

    fm_text = m.group(1)
    body = m.group(2)
    frontmatter = _parse_simple_yaml(fm_text)
    return frontmatter, body


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Parse a simple subset of YAML.

    Supports:
        - key: value
        - key: 'quoted string' or "double quoted"
        - key: [a, b, c]  (inline list)
        - key: 123 (int)
        - key: 1.5 (float)
        - key: true / false
        - key:  (null)

    Args:
        text: YAML text (without the surrounding ---)

    Returns:
        dict: Parsed key-value pairs
    """
    result: dict[str, Any] = {}
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        result[key] = _coerce_yaml_value(value)
    return result


def _coerce_yaml_value(value: str) -> Any:
    """Coerce a YAML string value to its native Python type."""
    if value == "" or value.lower() in ("null", "~"):
        return None
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    # Inline list: [a, b, c]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_coerce_yaml_value(item.strip()) for item in inner.split(",")]
    # Quoted strings
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    # Numbers
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        pass
    return value


def _dump_frontmatter(frontmatter: dict[str, Any]) -> str:
    """Dump a dict as YAML frontmatter text (without --- markers)."""
    lines: list[str] = []
    for key, value in frontmatter.items():
        if isinstance(value, list):
            # Inline list
            inner = ", ".join(_yaml_repr(v) for v in value)
            lines.append(f"{key}: [{inner}]")
        else:
            lines.append(f"{key}: {_yaml_repr(value)}")
    return "\n".join(lines)


def _yaml_repr(value: Any) -> str:
    """Render a Python value as a YAML scalar string."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        # Quote if contains special characters
        if any(c in value for c in [":", "#", "[", "]", "{", "}", ",", "\n", '"']):
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            return f'"{escaped}"'
        return value
    return str(value)


class MarkdownCanon:
    """Markdown Canon projection under 设定/ 大纲/ 正文/ 对标/ 追踪/.

    Read/write files matching the project layout convention.
    Each file is a single Markdown document with YAML frontmatter.

    Attributes:
        project_root: Root of the novel-fusion project
    """

    def __init__(self, project_root: Path) -> None:
        self.project_root = Path(project_root)

    def _category_dir(self, category: str) -> Path:
        """Get the directory path for a given category.

        Raises:
            ValueError: If category is not one of the 5 supported
        """
        if category not in CATEGORIES:
            raise ValueError(
                f"Unknown category '{category}'. Must be one of {CATEGORIES}"
            )
        return self.project_root / category

    def list_files(self, category: str) -> list[Path]:
        """List all Markdown files in a category directory.

        Args:
            category: One of {设定, 大纲, 正文, 对标, 追踪}

        Returns:
            list[Path]: List of .md file paths in the category (sorted)
        """
        cat_dir = self._category_dir(category)
        if not cat_dir.exists():
            return []
        # Recursive to support 正文/chapters/*.md structure
        return sorted(cat_dir.rglob("*.md"))

    def list_names(self, category: str) -> list[str]:
        """List relative file paths (POSIX) for all Markdown files in a category.

        Args:
            category: One of {设定, 大纲, 正文, 对标, 追踪}

        Returns:
            list[str]: Relative paths like 'world.md' or 'chapters/ch_001.md'
        """
        files = self.list_files(category)
        cat_dir = self._category_dir(category)
        return [str(f.relative_to(cat_dir)).replace("\\", "/") for f in files]

    def read(self, category: str, name: str) -> tuple[dict[str, Any], str]:
        """Read a Markdown file and return (frontmatter, body).

        Args:
            category: One of {设定, 大纲, 正文, 对标, 追踪}
            name: File name relative to the category (e.g. 'world.md' or 'chapters/ch_001.md')

        Returns:
            (frontmatter_dict, body_str)

        Raises:
            FileNotFoundError: If the file doesn't exist
        """
        file_path = self._category_dir(category) / name
        if not file_path.exists():
            raise FileNotFoundError(f"Canon file not found: {file_path}")
        with file_path.open("r", encoding="utf-8") as f:
            text = f.read()
        return _parse_frontmatter(text)

    def write(
        self,
        category: str,
        name: str,
        frontmatter: dict[str, Any] | None = None,
        body: str = "",
    ) -> None:
        """Write a Markdown file with frontmatter.

        Args:
            category: One of {设定, 大纲, 正文, 对标, 追踪}
            name: File name relative to the category
            frontmatter: Dict of frontmatter values (None = empty frontmatter)
            body: Markdown body content
        """
        file_path = self._category_dir(category) / name
        file_path.parent.mkdir(parents=True, exist_ok=True)

        fm = frontmatter or {}
        fm_text = _dump_frontmatter(fm)

        # Build the full document
        if fm_text:
            doc = f"---\n{fm_text}\n---\n\n{body}"
        else:
            doc = body

        # Atomic write: write to temp file then rename
        import os
        import tempfile

        dir_path = file_path.parent
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{file_path.name}.",
            suffix=".tmp",
            dir=str(dir_path),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(doc)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp_path, file_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
