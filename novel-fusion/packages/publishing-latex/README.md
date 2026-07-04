# novel-fusion-publishing-latex

**Layer 8** of the 8-layer novel-fusion architecture. Pandoc + xelatex
publishing pipeline that reads a project's chapters from the V1.6 L2
persistent adapter and renders them to PDF/TeX under `<project>/出版/`.

## Status

- **Phase**: 5 W3-W5 (5 of 5 templates + multi-volume + bib + index + E2E)
- **Module ID**: `publishing-latex`
- **Version**: `0.5.0-frame`
- **License**: MIT

## What's in W3-W5

| Feature | Public symbol | Lines |
|---|---|---|
| 5 LaTeX templates | `templates/novel-{classic,webmodern}.tex` + `templates/{short-story,anthology,academic-paper}.tex` | 5 files |
| Multi-volume stitcher | `multi_volume_publish(project_root, volume_specs)` | `src/publishing_latex/multi_volume.py` |
| BibTeX resolver | `resolve_bibliography(bib_path, citations)` | `src/publishing_latex/bib.py` |
| Chapter index builder | `build_index(chapters, output)` | `src/publishing_latex/index.py` |
| E2E tests | 3 tests in `tests/test_e2e.py` (skip if pandoc missing) | 3 tests |

## Quick start

```bash
cd novel-fusion
pip install -e packages/publishing-latex
PYTHONPATH=packages/publishing-latex/src pytest packages/publishing-latex/tests/ -v

# 1. Single-template publish
PYTHONPATH=packages/publishing-latex/src python -m publishing_latex.pipeline \
    --project /path/to/novel-fusion-project --format pdf

# 2. Multi-volume publish (3 volumes)
PYTHONPATH=packages/publishing-latex/src python -c "
from publishing_latex import multi_volume_publish
multi_volume_publish(
    '/path/to/project',
    [
        {'volume_name': 'vol-1-opening', 'start_chapter': 1, 'end_chapter': 10},
        {'volume_name': 'vol-2-conflict', 'start_chapter': 11, 'end_chapter': 20},
        {'volume_name': 'vol-3-ending',   'start_chapter': 21, 'end_chapter': 30},
    ],
)
"

# 3. Bibliography resolution
PYTHONPATH=packages/publishing-latex/src python -c "
from publishing_latex import resolve_bibliography
refs = resolve_bibliography(
    'tests/fixtures/sample.bib',
    citations=['key2024novel', 'key2023handbook'],
)
for k, v in refs.items():
    print(k, '->', v)
"

# 4. Chapter index
PYTHONPATH=packages/publishing-latex/src python -c "
from pathlib import Path
from publishing_latex import build_index
chapters = sorted(Path('tests/fixtures/chapters-for-index').glob('*.md'))
build_index(chapters, Path('/tmp/index.md'))
"
```

## Templates (5 of 5)

| Template | Documentclass | Use case |
|---|---|---|
| `novel-classic.tex` | `memoir` (W1) | Traditional novel typesetting (title page + serif body) |
| `novel-webmodern.tex` | `article` (W3) | Web-style single-column, Helvetica sans-serif, 1.4x leading |
| `short-story.tex` | `article` (W3) | Minimal — no chapter breaks, 1.5x line spacing |
| `anthology.tex` | `memoir` (W3) | Multi-story volume with TOC at depth 1 |
| `academic-paper.tex` | `article` (W3) | `\maketitle` + abstract + `\thanks` footnotes + `\thebibliography` |

## Integration with V1.6

- **Reads** from `<project>/正文/chapters/` — the directory the V1.6
  L2 `memory_pkg` writes when `upsert_chapter()` is called. Chapter
  filenames follow the V1.6 commit order (`01-开篇.md`, `02-冲突.md`,
  ...) so lexicographic sort == narrative order.
- **Writes** to:
  - `<project>/出版/pdf/` (single-volume `pipeline.publish()`)
  - `<project>/出版/multi/<volume_name>/` (multi-volume)
- **Multi-volume** partitions chapters by 1-based indices and reuses
  the W1 `pandoc.compile` for each chapter — no new subprocess logic.
- **Bibliography** is read from a user-supplied `.bib` and resolved
  via `pybtex` when available (stricter) or via stdlib regex fallback
  (always works).
- **Index** scans chapter markdown files for CJK person/place names
  using suffix-based heuristic regex; first-seen-chapter-wins.

## Constraints

- Python 3.11+; pydantic ≥ 2.6; pyyaml ≥ 6.0. **No pypandoc.**
- `pybtex` is **optional** — the bib resolver falls back to a
  hand-rolled regex parser when pybtex is missing.
- Pandoc binary is optional at install time; `is_available()` is the
  L5 quality gate and surfaces `PandocNotInstalledError` if missing.
- E2E tests skip gracefully when the `pandoc` binary isn't installed
  locally (CI / dev boxes).
- `core_body` is forbidden — `scripts/pre_write_hook.py` blocks any
  protected term from landing in this package.

## Layout

```
packages/publishing-latex/
├── pyproject.toml
├── fusion-manifest.json
├── README.md
├── src/publishing_latex/
│   ├── __init__.py        # re-exports all 5 modules
│   ├── pandoc.py          # W1: subprocess wrapper + PandocNotInstalledError
│   ├── pipeline.py        # W1: publish() + CLI main()
│   ├── multi_volume.py    # W4: multi_volume_publish() + VolumeSpec
│   ├── bib.py             # W4: resolve_bibliography() + BibParseError
│   └── index.py           # W4: build_index() + CJK name regex
├── templates/
│   ├── novel-classic.tex      # W1
│   ├── novel-webmodern.tex    # W3
│   ├── short-story.tex        # W3
│   ├── anthology.tex          # W3
│   └── academic-paper.tex     # W3
└── tests/
    ├── test_pandoc.py         # W1: 4 tests
    ├── test_pipeline.py       # W1: 4 tests
    ├── test_templates.py      # W3: 5 tests
    ├── test_multi_volume.py   # W4: 6 tests (multi_volume + bib + index)
    ├── test_e2e.py            # W5: 3 tests (real pandoc when available)
    └── fixtures/
        ├── sample-chapter.md
        ├── sample.bib
        ├── chapters-for-index/{01-开篇.md,02-冲突.md}
        └── three-chapter-novel/{01-开篇.md,02-冲突.md,03-终章.md}
```