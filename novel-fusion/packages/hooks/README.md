# novel-fusion-hooks

4-event hook registry for the novel-fusion workflow (Phase 3 W12,
oh-story-claudecode style).

Events:
- `session-start`               — L3 enters `init`
- `pre-compact`                 — before context compression (L1 cost > soft cap)
- `pre-write`                   — before L4 Writer
- `guard-outline-before-prose`  — after L4 Architect, before L4 Writer

Each event module exposes ``register(callback)``. The package exposes
``HOOKS`` (the registry) and ``fire(event, ctx)`` (the dispatcher).
