# Contributing to novel-fusion

Thanks for your interest in `novel-fusion`. Please read this short guide before opening an issue or pull request.

## 1. Code of conduct

This project adopts a standard respectful-collaboration code of conduct. A formal `CODE_OF_CONDUCT.md` will be added in Phase 1; until then, follow the [Contributor Covenant](https://www.contributor-covenant.org/) spirit in all interactions.

## 2. How to contribute

**Phase 0 (current)**: framework-only. We welcome contributions that:

- Fix typos / clarify language in `docs/` and `*.md` files.
- Improve the Mermaid diagrams under `docs/diagrams/`.
- Add new ADRs under `docs/adr/` that follow the existing template.
- Extend `scripts/check_fusion_manifest.py` with additional rules.

We **do not** accept in Phase 0:

- New business logic in `packages/*/src/`. Those modules ship empty; Phase 1 will add code only after the V1.2 vote lands.
- New runtime dependencies in `pyproject.toml`. (Add a comment in the `# Phase 1 will add` block instead.)
- New top-level directories. The skeleton is locked.

**Phase 1+**: implementation contributions open once the V1.2 decision-circle vote in the parent repo passes. Watch the parent repo's `.workspaces/.../decision-handoff.md` for the trigger.

## 3. License

By contributing, you agree that your contributions will be licensed under the MIT License (see [`LICENSE`](LICENSE)). If you are fusing code from a source project whose license is more restrictive (e.g. GPL, AGPL, custom), flag it in your PR — it will be routed to the maintainers for license audit before merge.

## 4. Style

- **Python**: follow [PEP 8](https://peps.python.org/pep-0008/).
- **Type hints**: required on all new public functions and methods. Internal helpers may use `# type: ignore` with justification.
- **Formatting**: [`black`](https://github.com/psf/black) at 100-column line length.
- **Linting**: [`ruff`](https://github.com/astral-sh/ruff) with the ruleset in `pyproject.toml` (`E, F, I, W, B, UP`).
- **Imports**: absolute imports only; no `from .. import x` across package boundaries until Phase 1.

## 5. Testing

- Framework uses [`pytest`](https://docs.pytest.org/). Run `pytest` from the repo root.
- Test layout mirrors package layout: `packages/<pkg>/src/<pkg>/<module>.py` → `packages/<pkg>/tests/test_<module>.py`.
- Phase 0 ships no tests. Add a test whenever you add a non-doc change.

## 6. Commit messages

We use [Conventional Commits](https://www.conventionalcommits.org/). Format:

```
<type>(<scope>): <short summary>

<body explaining the why, not the what>

<footer referencing ADRs / decision-circle votes>
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `adr`. Scope is usually the touched layer (`l1-data`, `l2-model`, `l3-memory`, `l4-workflow`, `docs`, `scripts`).

Examples:

```
docs(adr): add ADR-011 on memory-backend selection
fix(scripts): check_fusion_manifest rejects missing license field
```

## 7. Decision-circle reference

Major architectural changes (new layer dependency, license reclassification, package promotion) require a decision-circle vote in the parent repo. Before opening a PR that crosses such a boundary, read:

- `../.workspaces/skill-evolution/proactivity/v10_snapshots/decision-handoff.md` (parent repo, path subject to v10 snapshot rotation)

The **V1.2 decision-circle vote** that gates Phase 1 of this repo is **pending** as of the `v0.1.0-frame` commit. Do not start implementation work that depends on a Phase 1 outcome before that vote lands.