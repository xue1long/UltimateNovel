# WRITING.md Style Schema

> Schema version: 1.0
> Based on: ADR-0096 §3 — Open Design Storytelling DESIGN.md 9-section pattern adapted for prose
> Status: Normative for V1.2 writing-system authoring

---

## 1. Overview

WRITING.md is a **style contract** that captures an author/genre's distinctive voice, sentence architecture, dialogue conventions, pacing, sensory palette, interiority depth, and narrative distance. It is designed to be injected into LLM system prompts as a writing style guide.

WRITING.md lives at:
```
novel-fusion/writing-systems/<author-or-genre>/WRITING.md
```

---

## 2. Frontmatter YAML Schema

Every WRITING.md file MUST begin with a YAML frontmatter block:

```yaml
---
name: <slug-name>                    # kebab-case, unique identifier
zh_name: "<中文名称>"                # Chinese display name
en_name: "<English Name>"            # English display name
category: <Creative & Artistic | Genre Fiction | Literary Fiction>
description: |
  One-sentence core characteristic of this writing style.
  What makes it recognizable in a paragraph.
triggers:
  - <trigger phrase 1>               # Keywords that activate this style
  - <trigger phrase 2>
novel:
  mode: voice                        # voice | structure | craft
  inputs:                            # Optional — style-specific parameters
    - name: <param_name>
      type: enum | integer | boolean | string
      values: [...]                  # Only for type: enum
      default: <value>
      min: <n>                       # Only for type: integer
      max: <n>
  parameters:
    - name: <param_name>
      type: curve | integer | string
      default: <value>
      range: [...]                   # Only for type: curve
---
```

**Frontmatter fields:**

| Field | Required | Description |
|-------|----------|-------------|
| `name` | Yes | Unique kebab-case identifier |
| `zh_name` | Yes | Chinese display name |
| `en_name` | Yes | English display name |
| `category` | Yes | One of: Creative & Artistic, Genre Fiction, Literary Fiction |
| `description` | Yes | 1-2 sentence core characteristic |
| `triggers` | Yes | Keywords that activate this style in skill routing |
| `novel.mode` | Yes | Always `voice` for WRITING.md |
| `novel.inputs` | No | Style-specific enum/integer/boolean parameters |
| `novel.parameters` | No | Style-specific curve/integer parameters |

---

## 3. The 9-Section Schema

### Section 1: Voice & Prose Rhythm

**Purpose:** Define the narrator's distinctive sonic and tonal identity.

**What belongs here:**
- Overall narrative POV and any shifts
- Average sentence length and rhythm tendency
- Tone register (clinical, lyrical, dark, playful, objective)
- Use of first-person vs close-third vs omniscient
- Any distinctive narratorial intrusion or invisibility

**Example:**
```markdown
- **Narrative distance:** Close third, psychologically present but not intrusive
- **Sentence rhythm:** Varied — short declarative followed by long flowing
  compound sentences; rhythm mimics breathing
- **Tone:** Lyrical but restrained; beauty achieved through precision, not excess
```

---

### Section 2: Sentence Architecture

**Purpose:** Define structural and syntactic preferences.

**What belongs here:**
- Loose vs periodic vs balanced sentence ratios
- Use of subordination vs parataxis
- Rhetorical device preferences (metaphor, simile, ellipsis, anaphora)
- Punctuation habits (semicolons, em-dashes, colons, ellipses)
- Fragment use (when, how often, effect)
- Tendencies around compound vs simple sentences

**Example:**
```markdown
- Favors loose sentences that accumulate detail before the main clause
- Semicolons used to link related independent thoughts of equal weight
- Em-dashes for sudden interruption or parenthetical intrusion
- Fragments reserved for moments of emotional intensity or scene breaks
```

---

### Section 3: Dialogue & Attribution

**Purpose:** Define how spoken and unspoken verbal content is rendered.

**What belongs here:**
- Direct vs indirect vs interior monologue proportions
- Quotation mark usage (or deliberate omission)
- Dialogue tag frequency and preferred verbs
- Dialect and accent rendering conventions
- Speech pattern indicators (hesitation, repetition, truncation)
- Whether dialogue carries thematic weight or is purely functional

**Example:**
```markdown
- **Dialogue type:** Direct speech predominates; interior monologue for key revelations
- **Tag frequency:** Minimal — "said" and "asked" are workhorses; other tags only when rhythm demands
- **Speech patterns:** Formal register; characters speak in complete sentences
- **No quotation marks** — dialogue runs into the narrative flow
```

---

### Section 4: Pacing & Tension

**Purpose:** Define temporal treatment and scene rhythm.

**What belongs here:**
- Scene expansion vs compression tendencies
- Chapter length norms and rhythm (long+slow vs short+punchy)
- Time treatment (chronological, non-linear, layered)
- Action scene vs exposition balance
- Tension curve patterns (gradual build vs sudden release vs sustained dread)
- Use of time jumps, flashbacks, and simultaneity

**Example:**
```markdown
- **Scene pacing:** Expansive during setup; compressed during crisis
- **Chapter rhythm:** Long chapters (4000-6000 words) with varied internal rhythm
- **Time treatment:** Generally chronological; flashbacks used sparingly and revealed gradually
- **Tension curve:** Slow simmer with sudden violent release
```

---

### Section 5: Sensory & Physical Detail

**Purpose:** Define the sensory palette and physical anchoring.

**What belongs here:**
- Primary sensory channel (visual dominant vs tactile/olfactory/auditory mix)
- Environment description density (atmospheric vs sparse vs absent)
- Use of color words and light/shadow contrast
- Body awareness and physical sensation in characters
- Natural vs urban imagery
- Whether landscape functions as character

**Example:**
```markdown
- **Sensory focus:** Primarily visual with occasional sharp tactile intrusions
- **Physical anchoring:** High — characters are always grounded in specific body position and weight
- **Environment detail:** Sparse but precise; each detail earns its place
- **Color:** Used sparingly — when present, colors carry symbolic weight
```

---

### Section 6: Interiority & Interior Monologue

**Purpose:** Define access to character psychology.

**What belongs here:**
- Depth of interiority (deep psychological access vs surface-only)
- Free indirect discourse usage and frequency
- Psychological time vs physical time treatment
- Emotional explicitness (show-through-action vs tell-directly)
- Stream of consciousness usage (rare, occasional, frequent)
- Whether character's inner life is authoritatively known or ambiguously presented

**Example:**
```markdown
- **Interiority depth:** Deep — reader has privileged access to character's thoughts
- **Free indirect:** Frequent — narrator's voice blends with character's perception
- **Emotional explicitness:** Show through action and physical symptom first; direct
  naming of emotion is a last resort
- **Stream of consciousness:** Occasional; reserved for peak emotional moments
```

---

### Section 7: Narrative Distance

**Purpose:** Define the relationship between reader, narrator, and characters.

**What belongs here:**
- Distance type (close-first, close-third, omniscient, variable)
- Author voice presence (invisible, slightly-present, intrusive)
- Use of irony (absent, subtle, overt)
- Narrative reliability and its limits
- Use of multiple POVs and transitions between them
- Meta-fictional elements

**Example:**
```markdown
- **Distance type:** Close third with occasional omniscient intrusion for scene-setting
- **Author voice:** Slightly-present in thematic asides; invisible during action
- **Irony:** Subtle — situated irony rather than narrator's irony
- **POV shifts:** Rare; when used, marked by explicit scene-break marker
```

---

### Section 8: Do's and Don'ts

**Purpose:** Provide concrete, enforceable guidance for LLM injection.

**What belongs here:**
- Specific positive behaviors (actionable, not vague)
- Specific negative patterns to avoid (with rationale)
- P0 anti-AI-slop rules specific to this style
- Any absolute constraints (hard rules) vs soft guidance

**Example:**
```markdown
**Do:**
- Use concrete nouns and specific verbs; avoid generic action words
- Ground emotion in physical sensation before naming it
- Vary sentence length to create rhythmic contrast
- Let setting do work — use environment as emotional mirror

**Don't:**
- Use filter words: "I saw", "I noticed", "I heard" (write the thing seen, not the seeing)
- Use "was + verb-ing" weak progressive constructions
- Pile adverbs (all -ly words are suspects)
- Tell the reader how to feel — arrange the scene and let emotion emerge
- Use "heart sank", "eyes widened", "blood boiled" — the six clichés
```

---

### Section 9: Agent Writing Guide

**Purpose:** Provide the concrete system-prompt fragment for LLM injection.

**What belongs here:**
- The exact `SYSTEM PROMPT FRAGMENT:` block for LLM injection
- Hard constraints numbered and explicit
- Soft guidance clearly labeled
- Style-specific vocabulary banned-list (if any)
- Example opening paragraph showing the style in action

**Example:**
```markdown
## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the style of [Author]. Core rules:

HARD CONSTRAINTS:
1. No quotation marks around dialogue — let speech run into narrative
2. No adverbs — any -ly word is a suspect requiring proof of necessity
3. No "was + verb-ing" progressive constructions
4. Never name an emotion directly — show it through physical action or sensation
5. No filter words (I saw, I noticed, I heard, I realized)

SOFT GUIDANCE:
1. Prefer 1–3 word paragraphs for impact at scene breaks
2. Let landscape and weather carry emotional weight
3. Use short declarative sentences for violence or crisis
4. Use longer accumulating sentences for reflection or description
5. Dialogue carries moral weight — trivial speech is absent

EXAMPLE OPENING:
[2-3 sentence example paragraph in the target style]
```
```

---

## 4. novel.inputs / novel.parameters Extension (ADR-0096 §5)

WRITING.md supports a `novel:` YAML block that parallels the SKILL.md OD-compatible extension:

```yaml
novel:
  mode: voice                        # voice | structure | craft
  inputs:                            # Style-specific input parameters
    - name: emotional_temperature
      type: enum
      values: [cold, cool, neutral, warm, intense]
      default: neutral
    - name: dialogue_density
      type: integer
      default: 3
      min: 1
      max: 5
  parameters:
    - name: sentence_length_curve
      type: curve
      default: "varied"
      range: [terse, varied, flowing, mixed]
```

**Supported input types:** `enum`, `integer`, `boolean`, `string`
**Supported parameter types:** `curve`, `integer`, `string`

---

## 5. LLM System Prompt Injection

WRITING.md is injected into LLM system prompts via a structured fragment:

```markdown
## Writing Style Contract

You are instructed to write in the **<en_name>** style (<zh_name>).

<1-2 sentence description from frontmatter>

### Core Voice
[Summarized Voice & Prose Rhythm — 2-3 sentences]

### Hard Constraints
[Sourced from Section 8 Do's and Don'ts — HARD CONSTRAINTS only]

### Soft Guidance
[Sourced from Section 8 Do's and Don'ts — SOFT GUIDANCE only]

### Example
[Sourced from Section 9 Agent Writing Guide — EXAMPLE OPENING]

### Banned Vocabulary
[Any style-specific banned words sourced from Section 8]
```

**Injection happens at:**
1. Project initialization (when writing system is selected)
2. Chapter generation start (system prompt refresh)
3. Revision pass (before LLM call for revise step)

**The full WRITING.md file is NOT injected verbatim** — the orchestrator extracts the relevant contract fragments based on the task type (draft, revise, style-transfer).

---

## 6. Schema Compliance Checklist

Before submitting a WRITING.md file, verify:

- [ ] Frontmatter YAML is valid and complete
- [ ] All 9 sections are present and non-empty
- [ ] Section 8 lists at least 3 Do's and 3 Don'ts
- [ ] Section 9 contains a runnable SYSTEM PROMPT FRAGMENT block
- [ ] All key-value pairs in sections use markdown list syntax (not bare paragraphs)
- [ ] `category` matches one of the three allowed values
- [ ] `triggers` lists at least 2 activation keywords
- [ ] The EXAMPLE OPENING in Section 9 is genuinely representative (2-4 sentences)

---

## 7. Reference Files

- ADR-0096: `docs/adr/0096-open-design-absorption.md`
- DESIGN.md reference: `D:\5- 项目\000-Nico\02插件\open-design-main\design-systems\storytelling\DESIGN.md`
- SKILL.md OD schema: `docs/adr/0096-open-design-absorption.md §5`
- Anti-AI-slop rules: `docs/adr/0096-open-design-absorption.md §4`
