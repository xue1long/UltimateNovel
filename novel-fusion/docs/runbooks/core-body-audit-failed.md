# Runbook · core-body-audit-failed.md

> **CRITICAL — P0 PAGE.** This runbook governs the binary-isolation invariant for `core_body`. Even one violation blocks releases.
> **Applies to**: `SloCoreBodyAuditFastBurn` (P0).
> **SLO source**: `observability/slos.py::SLO_CATALOG.CORE_BODY_AUDIT` (target 100% / 0 violations / 30 d).

---

## 1. Trigger condition

This runbook activates when **any** of the following fires:

- `SloCoreBodyAuditFastBurn` (P0, immediate page) — `core_body_audit_violations_total` increased in the last 1 h.
- A pre-write hook (`scripts/pre_write_hook.py`) rejects a commit with a `FORBIDDEN_PATTERNS` match.

`core_body` is the V0 invariant — it must NEVER appear in any shipped
binary, document, manifest, or telemetry payload.  The V2.2 SLO promotes
this invariant from a CI hook to a continuous page-on-incident rule.

---

## 2. Diagnostic commands

### 2.1 Confirm the symptom

```bash
# Find which artefact is leaking
grep -rn "core_body" .novel-fusion/ packages/ dist/ build/ 2>/dev/null | head -50

# Narrow to the latest release
git log --all --diff-filter=A -- '*.md' -- '*.json' -- '*.py' | head -20
```

### 2.2 Audit emitter inspection

```bash
# Read the audit log for the violation
sqlite3 ~/.novel-fusion/audit.db 'SELECT id, ts, payload FROM audit_events WHERE action = '\''QUOTA_EXCEEDED'\'' OR json_extract(payload, '\''$.forbidden_pattern'\'') IS NOT NULL ORDER BY ts DESC LIMIT 20'
```

### 2.3 Affected artefact identification

```bash
# Pre-write hook reports the file & line — find it.
git log --pretty=format:'%H %s' -S 'core_body' | head -20

# If the violation is in a release manifest, double-check the signing key.
cat dist/novel-fusion.sha256
sha256sum dist/novel-fusion.bin
```

### 2.4 Roll-back candidates

```bash
git tag -l | sort -V | tail -20
ls .workspaces/skill-evolution/proactivity/v10_snapshots/ 2>/dev/null
```

---

## 3. Common root causes (rank-ordered)

1. **Developer / contributor pasted a `core_body` paragraph into a doc, README, or example.** Most likely root cause. Likely files: `*.md` docs, `examples/*.py`, fixture JSON.
2. **L1/L2 adapter re-emits a forbidden payload into audit / log / WS event.** LLM-driven text generation can leak context. Cross-check `audit_events.payload` for `core_body` substrings.
3. **A test fixture contains `core_body` by design** and was committed to a release-candidate tree. Cross-check `tests/__fixtures__/` for unintended promotion.
4. **Editor / IDE autocomplete suggestion** — pasting a snippet from a doc that included `core_body`. Confirm by checking the file's authorship (author email + recent PR).
5. **Compiled binary embeds a forbidden string from a doc.** Even though the source never contains it, the bytewise grep may match a UTF-16 encoding trick or a zipped docx inside the binary.

---

## 4. Step-by-step remediation

### 4.1 IMMEDIATE (within 5 minutes of page)

1. **Acknowledge the page** in PagerDuty, tag `core_body_breach`.
2. **Halt the current release pipeline.** The CI gate that ships manifests should be paused via the deployment.md §H.4 process.
3. **Identify the artefact** (§2.3). The pre-write hook output names the file + line; cross-check with the audit store (§2.2).
4. **If in source / docs**: revert the offending commit:

   ```bash
   git revert <commit_sha> --no-edit
   git push origin HEAD:hotfix/core-body-revert
   ```

5. **If in a shipped binary**: trigger the V2.0 multiregion rollback procedure (deployment.md §H.5):
   - Push a new release with the previous (clean) binary;
   - Bump the manifest version so all clients fall back;
   - Open an incident channel.
6. **If in a test fixture that should never have been promoted**: remove the fixture, add it to the `.gitignore`'s `release-exclude` pattern (see `scripts/release_publish.py`).
7. **Run `scripts/pre_write_hook.py` against the entire tree** to confirm the violation is gone:

   ```bash
   PYTHONIOENCODING=utf-8 python scripts/pre_write_hook.py --path .
   ```

### 4.2 Within 24 hours

1. **Postmortem** — file within 48 h. Identify:
   - Which PR introduced the string?
   - Why did CI hooks miss it?
   - What was the impact surface (manifest, binary, doc)?
2. **Add a regression test** that greps `core_body` from `tests/test_core_body_audit.py` (if missing, create it).
3. **Tighten pre-write hook** — add the offending file extension to the pre-commit block list.
4. **Re-audit all shipped manifests** with `scripts/release_publish.py --verify-only --regions us-east-1 eu-west-1 ap-northeast-1`.

### 4.3 Within 7 days

1. **Publish a V2.2.1 hotfix** containing:
   - The reverted content,
   - A regression test,
   - The tightened pre-write hook.
2. **Customer communication** if any released binary contains `core_body` — coordinate with product owner.

---

## 5. Escalation path

| Tier | When to escalate | Owner |
|---|---|---|
| L1 (page) | Initial P0 — response within 5 min | On-call (mandatory) |
| L2 | If rollback is needed | Release manager + web-monolith lead |
| L3 | Within 1 h regardless | Engineering director + product owner |
| L4 (postmortem) | Within 48 h | Engineering director |

Because this invariant is V0 / pre-existing, even one violation is
considered an engineering-grade emergency — **do not delay the page**.

---

## 6. Related references

- ADR-000 (V0 invariant — `core_body` isolation).
- ADR-0029 §3.4 (audit-promoted invariant).
- `scripts/pre_write_hook.py` (the CI gate enforcing the invariant).
- ADR-0022 §7 (release pipeline integrity).
- `/dashboards/slo-overview.json` panel 1 ("SLO Compliance" gauge for `CORE_BODY_AUDIT`).
