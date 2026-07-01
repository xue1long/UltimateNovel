#!/usr/bin/env node
// patch_rewriter.mjs — Executor Fallback Patch Rewriter (Pattern B)
// Author: Skill Evolution Studio
// Version: 1.0.0 (2026-07-01)
// Contract: shared/executor.fallback_patch_rewriter.md
//
// Purpose: When `git apply` fails on a payload.patch, this CLI tool
// auto-diagnoses common patch corruption patterns and rewrites the
// patch to be git-apply-compatible. See contract §2 for algorithm.
//
// Usage:
//   node scripts/patch_rewriter.mjs --input <patch> --output <patch.fixed> [--git-apply-check] [--mode <auto|diagnose|rewrite-b1|rewrite-b2|rewrite-b3>]
//
// Exit codes:
//   0 = success (rewriters applied, optional git apply --check passed)
//   1 = patch is already valid (no rewriters needed)
//   2 = git apply --check still failed after rewrite (fallback to Pattern A)
//   3 = argument error

import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { resolve as pathResolve, basename, dirname, extname } from 'node:path';
import { execFileSync } from 'node:child_process';
import { platform } from 'node:os';

// ----------------------- arg parser (no deps) -----------------------
function parseArgs(argv) {
  const args = { mode: 'auto' };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = argv[i + 1];
    switch (a) {
      case '--input':
      case '-i':
        args.input = next;
        i++;
        break;
      case '--output':
      case '-o':
        args.output = next;
        i++;
        break;
      case '--mode':
      case '-m':
        args.mode = next;
        i++;
        break;
      case '--git-apply-check':
      case '-c':
        args.gitApplyCheck = true;
        break;
      case '--help':
      case '-h':
        args.help = true;
        break;
      case '--version':
      case '-V':
        args.version = true;
        break;
      default:
        args._unknown = a;
        break;
    }
  }
  return args;
}

function printHelp() {
  const msg = `
patch_rewriter.mjs — Executor Fallback Patch Rewriter (v1.0.0)
Contract: shared/executor.fallback_patch_rewriter.md

USAGE:
  node scripts/patch_rewriter.mjs --input <patch> [--output <out>] [options]

OPTIONS:
  -i, --input <path>             Input patch file (required)
  -o, --output <path>            Output fixed patch file (default: <input>.fixed)
  -m, --mode <mode>              One of: auto (default), diagnose, rewrite-b1, rewrite-b2, rewrite-b3
  -c, --git-apply-check          Run 'git apply --check' on the rewritten patch
  -V, --version                  Print version and exit
  -h, --help                     Print this help

EXIT CODES:
  0 = success
  1 = patch already valid (no rewriters needed)
  2 = git apply --check still failed after rewrite
  3 = argument error
`;
  process.stdout.write(msg);
}

// ----------------------- diagnose -----------------------
function diagnose(patch) {
  return {
    hasDiffGitHeader:   /^diff --git/m.test(patch),
    hasAtAtRanges:      /^@@ /m.test(patch),
    hasTrailingNewline: patch.endsWith('\n'),
    hasMinusPlus:       /^---|\+\+\+/m.test(patch),
    fileCount:          (patch.match(/^diff --git/gm) || []).length,
  };
}

// ----------------------- B-1: insert diff --git header -----------------------
function rewriteB1(patch) {
  // Step 1: for each "--- a/<p>\n+++ b/<p>" pair, prepend "diff --git a/<p> b/<p>"
  //         (skip if a "diff --git" line already precedes the pair)
  let out = patch.replace(
    /(^diff --git a\/([^\n]+) b\/([^\n]+)\n)?--- a\/([^\n]+)\n\+\+\+ b\/([^\n]+)/gm,
    (m, existing, ap, bp, fa, fb) => {
      const pathA = ap || fa;
      const pathB = bp || fb;
      if (existing) {
        return m;
      }
      return `diff --git a/${pathA} b/${pathB}\n--- a/${pathA}\n+++ b/${pathB}`;
    }
  );

  // Step 2: handle "new file" hunks (--- /dev/null\n+++ b/<path>) — they
  //         may or may not already have a diff --git header. We unify the
  //         treatment: ensure each "new file" block starts with a
  //         "diff --git a/<p> b/<p>\nnew file mode 100644" header.
  out = out.replace(
    /(^diff --git a\/([^\n]+) b\/\2\n(?:new file mode 100644\n)?)?--- \/dev\/null\n\+\+\+ b\/([^\n]+)/gm,
    (m, existing, ap, bpath) => {
      const p = ap || bpath;
      if (existing) {
        // already has diff --git; just make sure new file mode is present
        if (/new file mode 100644/.test(existing)) {
          return m;
        }
        return `diff --git a/${p} b/${p}\nnew file mode 100644\n--- /dev/null\n+++ b/${p}`;
      }
      return `diff --git a/${p} b/${p}\nnew file mode 100644\n--- /dev/null\n+++ b/${p}`;
    }
  );

  return out;
}

// ----------------------- B-2: ensure @@ hunk headers -----------------------
// Heuristic v1.0.0: if the hunk block exists with valid @@ headers, leave alone.
// If a file block is missing @@ headers, insert a synthesised "@@ -1,N +1,M @@"
// where N = context+removed lines, M = context+added lines, computed by scanning
// until the next "diff --git" or end of patch.
//
// This is intentionally simple — full anchor-aware synthesis is a v1.1.0
// extension (see contract §6.2 #1).
function rewriteB2(patch) {
  // Split into file blocks. A file block starts at "diff --git" or at the
  // "--- a/..." line (when the patch is corrupted and B-1 hasn't run yet).
  const lines = patch.split('\n');
  const blocks = [];
  let cur = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^diff --git /.test(line)) {
      if (cur) blocks.push(cur);
      cur = { start: i, lines: [line] };
    } else if (cur) {
      cur.lines.push(line);
    } else {
      // Patch begins without any file block header. Treat orphan hunks as a single block.
      if (/^--- |^\+\+\+ /.test(line)) {
        if (!cur) cur = { start: i, lines: [] };
        cur.lines.push(line);
      }
    }
  }
  if (cur) blocks.push(cur);

  const rebuilt = [];
  for (const blk of blocks) {
    const blkText = blk.lines.join('\n');
    const hasAt = /^@@ /m.test(blkText);
    if (hasAt) {
      rebuilt.push(blkText);
      continue;
    }
    // Insert a synthesised @@ header right after "+++ b/<path>" line.
    // Count + and - lines (excluding +++ / --- header lines).
    let addN = 0;
    let delN = 0;
    for (const l of blk.lines) {
      if (l.startsWith('+') && !l.startsWith('+++')) addN++;
      else if (l.startsWith('-') && !l.startsWith('---')) delN++;
    }
    // Heuristic: assume small change, treat as @@ -1,N +1,M @@
    // N = number of "old" lines (context + deletions) = delN + ctx lines
    // M = number of "new" lines (context + additions) = addN + ctx lines
    // Without a reliable context count, use addN / delN only.
    const N = Math.max(delN, 1);
    const M = Math.max(addN, 1);
    const header = `@@ -1,${N} +1,${M} @@`;

    // Find insertion point: right after the "+++ b/<path>" line if present,
    // otherwise right after "--- a/<path>" line.
    const out = [];
    let inserted = false;
    for (const l of blk.lines) {
      out.push(l);
      if (!inserted && /^\+\+\+ b\//.test(l)) {
        out.push(header);
        inserted = true;
      }
    }
    if (!inserted) {
      // No +++ line found: prepend header.
      out.unshift(header);
    }
    rebuilt.push(out.join('\n'));
  }
  return rebuilt.join('\n');
}

// ----------------------- B-3: trailing newline -----------------------
function rewriteB3(patch) {
  if (!patch.endsWith('\n')) return patch + '\n';
  return patch;
}

// ----------------------- git apply --check (cross-platform) -----------------------
function runGitApplyCheck(patchPath) {
  try {
    // Use execFileSync to avoid shell quoting issues on Windows + POSIX.
    execFileSync('git', ['apply', '--check', patchPath], { stdio: 'pipe' });
    return { passed: true, stderr: '' };
  } catch (e) {
    return {
      passed: false,
      stderr: (e.stderr ? e.stderr.toString() : String(e.message || e)).trim()
    };
  }
}

// ----------------------- sha256 helper -----------------------
import { createHash } from 'node:crypto';
function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

// ----------------------- main -----------------------
function main() {
  const args = parseArgs(process.argv);

  if (args.help) {
    printHelp();
    return 0;
  }
  if (args.version) {
    process.stdout.write('patch_rewriter.mjs v1.0.0\n');
    return 0;
  }

  if (args._unknown) {
    process.stderr.write(`[patch_rewriter] unknown argument: ${args._unknown}\n`);
    process.stderr.write(`Run with --help for usage.\n`);
    return 3;
  }
  if (!args.input) {
    process.stderr.write(`[patch_rewriter] --input <path> is required\n`);
    return 3;
  }

  const inputPath = pathResolve(args.input);
  if (!existsSync(inputPath)) {
    process.stderr.write(`[patch_rewriter] input file not found: ${inputPath}\n`);
    return 3;
  }

  const validModes = new Set(['auto', 'diagnose', 'rewrite-b1', 'rewrite-b2', 'rewrite-b3']);
  if (!validModes.has(args.mode)) {
    process.stderr.write(`[patch_rewriter] invalid --mode: ${args.mode}\n`);
    return 3;
  }

  // Default output: <input>.fixed.patch or <input>.fixed (preserve original ext)
  const inputBase = basename(inputPath, extname(inputPath));
  const inputExt = extname(inputPath) || '.patch';
  const inputDir = dirname(inputPath);
  const defaultOutput = pathResolve(inputDir, `${inputBase}.fixed${inputExt}`);
  const outputPath = args.output ? pathResolve(args.output) : defaultOutput;

  const t0 = Date.now();
  const inputBuf = readFileSync(inputPath);
  const inputText = inputBuf.toString('utf8');
  const inputSizeBytes = Buffer.byteLength(inputBuf, 'utf8');

  const diagnosis = diagnose(inputText);
  const rewritersApplied = [];
  const rewritersSkipped = [];
  const warnings = [];
  let outputText = inputText;

  if (args.mode === 'diagnose') {
    // diagnose-only path: do not modify the patch, but still report
    outputText = inputText;
  } else if (args.mode === 'auto') {
    if (!diagnosis.hasDiffGitHeader && diagnosis.hasMinusPlus) {
      outputText = rewriteB1(outputText);
      rewritersApplied.push('B-1');
    } else {
      rewritersSkipped.push('B-1');
    }
    if (!diagnosis.hasAtAtRanges) {
      outputText = rewriteB2(outputText);
      rewritersApplied.push('B-2');
      warnings.push('B-2 used heuristic hunk ranges; verify anchor lines in real apply');
    } else {
      rewritersSkipped.push('B-2');
    }
    if (!diagnosis.hasTrailingNewline) {
      outputText = rewriteB3(outputText);
      rewritersApplied.push('B-3');
    } else {
      rewritersSkipped.push('B-3');
    }
  } else if (args.mode === 'rewrite-b1') {
    outputText = rewriteB1(outputText);
    rewritersApplied.push('B-1');
  } else if (args.mode === 'rewrite-b2') {
    outputText = rewriteB2(outputText);
    rewritersApplied.push('B-2');
    warnings.push('B-2 used heuristic hunk ranges; verify anchor lines in real apply');
  } else if (args.mode === 'rewrite-b3') {
    outputText = rewriteB3(outputText);
    rewritersApplied.push('B-3');
  }

  // Re-diagnose the (possibly rewritten) patch.
  const finalDiagnosis = diagnose(outputText);

  // Only write the output if the user actually asked for a rewrite (i.e. not
  // pure diagnose mode) AND the file is going to be different.
  let outputSizeBytes = inputSizeBytes;
  if (args.mode !== 'diagnose') {
    const outBuf = Buffer.from(outputText, 'utf8');
    outputSizeBytes = Buffer.byteLength(outBuf, 'utf8');
    writeFileSync(outputPath, outBuf);
  }

  // Optional git apply --check
  let gitApplyCheckPassed = null;
  let gitApplyCheckStderr = '';
  let checkedPath = null;
  if (args.gitApplyCheck) {
    // For diagnose mode we cannot check the input (it may be invalid by design).
    checkedPath = args.mode === 'diagnose' ? inputPath : outputPath;
    const res = runGitApplyCheck(checkedPath);
    gitApplyCheckPassed = res.passed;
    gitApplyCheckStderr = res.stderr;
  }

  const elapsed = Date.now() - t0;

  const report = {
    schema_version: 'rewriter_report_v1',
    tool: 'patch_rewriter.mjs',
    tool_version: '1.0.0',
    input_path: inputPath,
    output_path: args.mode === 'diagnose' ? null : outputPath,
    diagnosis: finalDiagnosis,
    diagnosis_original: diagnosis,
    rewriters_applied: rewritersApplied,
    rewriters_skipped: rewritersSkipped,
    git_apply_check_passed: gitApplyCheckPassed,
    git_apply_check_path: checkedPath,
    git_apply_check_stderr: gitApplyCheckStderr,
    input_size_bytes: inputSizeBytes,
    fixed_size_bytes: outputSizeBytes,
    warnings,
    elapsed_ms: elapsed,
    input_sha256: sha256(inputBuf),
    output_sha256: args.mode === 'diagnose' ? null : sha256(Buffer.from(outputText, 'utf8')),
    platform: platform(),
    node_version: process.version,
  };

  process.stdout.write(JSON.stringify(report, null, 2) + '\n');

  // Decide exit code.
  if (args.mode === 'diagnose') {
    // diagnose mode: never exit non-zero on corruption (the corruption is the point)
    return 0;
  }
  if (args.gitApplyCheck && gitApplyCheckPassed === false) {
    return 2;
  }
  if (rewritersApplied.length === 0) {
    return 1; // patch was already valid; nothing to do
  }
  return 0;
}

const code = main();
process.exit(code);
