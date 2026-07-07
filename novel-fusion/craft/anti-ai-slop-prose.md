# Anti-AI Slop Prose Rules (S01–S14)

Prose equivalent of `craft/anti-ai-slop.md`. These rules distinguish human-written prose from default LLM output in fiction. They are designed to be checkable via regex/pattern matching with minimal false positives.

---

## P0 Rules — Must-Fix, Auto-Detectable

These represent the strongest AI tells and should block publication.

---

### S01: 副词堆砌 — Adverb Overload in Dialogue Tags

**Pattern:** `-ly` adverbs directly attached to `said`/`asked`/`replied`/`whispered` in dialogue tags.

**AI tell:** LLMs default to `said quickly`, `replied angrily`, `asked nervously` — a crutch that tells instead of shows. Human dialogue tags tend to be spare or use beats instead.

**Examples:**
- `said quietly` → `said` (bare)
- `replied angrily` → action beat: `His hands clenched.`
- `asked nervously` → `asked` (bare) or an action showing the nerves

**Detection:** `\b(said|asked|replied|whispered|shouted|exclaimed|muttered|added)\s+\w+ly\b`

**Fix:** Strip the adverb. Use an action beat before or after the line to convey tone.

---

### S02: 弱动词 — Weak / Progressive Verbs

**Pattern:** `was walking`, `were running`, `had been thinking`, `seemed to`, `appeared to`, `would eventually`, `would slowly`

**AI tell:** LLMs default to progressive/habitual constructions that flatten energy. Human prose uses concrete, decisive verbs.

**Examples:**
- `He was walking down the street.` → `He walked down the street.`
- `She seemed to understand.` → `She understood.` (or `She nodded.`)
- `They had been waiting for hours.` → `They waited for hours.`

**Detection:** `\b(was|were|had|would)\s+(\w+ing|eventually\s+|slowly\s+)` and `\b(seemed|appeared)\s+to\b`

**Fix:** Replace with the simple past form. If the progressive is intentional (habit, ongoing background action), justify it structurally.

---

### S03: Filter Words — Filter-Word Perception Intrusion

**Pattern:** `I saw that`, `I heard him say`, `I noticed`, `I realized`, `I felt that`, `I watched as` directly entering perception.

**AI tell:** LLMs route experience through a narrating consciousness that announces its own perception. Human prose typically goes straight to the perception — the reader sees the thing, not the narrator announcing the seeing.

**Examples:**
- `I saw that the door was open.` → `The door was open.`
- `I heard her say something.` → `Something.`
- `I noticed a cold draft.` → `A cold draft hit him.`

**Detection:** `\bI\s+(saw|heard|noticed|realized|watched|felt\s+that|felt\s+as\s+if)\s+`

**Fix:** Remove the filter subject. Let the thing be perceived directly.

---

### S04: 套路反应 — Cliché Reactions

**Pattern:** Overused physical reactions: `heart sank`, `eyes widened`, `blood boiled`, `time stood still`, `breath caught`, `stomach churned`, `palms grew sweaty`

**AI tell:** These are LLM defaults for emotional signaling. Readers have seen them thousands of times. They are the prose equivalent of stock photography.

**Examples:**
- `His heart sank.` → `His chest tightened.`
- `Time stood still.` → specific subjective time distortion (clock ticked normally, but his own pulse seemed to stop)
- `Her eyes widened.` → `Her eyes opened wide.` or better — show WHY the eyes widened

**Detection:** `\b(heart\s+sank|eyes\s+widened|blood\s+boiled|time\s+stood\s+still|breath\s+caught|stomach\s+churned|palms\s+grew\s+sweaty)\b`

**Fix:** Find a more specific, character-specific physical reaction, or use external observation of behavior instead.

---

### S05: 说明而非展示 — Telling Instead of Showing

**Pattern:** Direct emotion statements: `He was angry.`, `She felt scared.`, `They were confused.`, `He was nervous.`

**AI tell:** LLMs state the emotion directly rather than dramatizing it. Human prose dramatizes by showing behavior and physical symptoms, letting the reader infer the emotion.

**Examples:**
- `He was angry.` → `He threw the folder on the table.`
- `She felt scared.` → `She pressed herself against the wall.`
- `They were confused.` → `They looked at each other, then at the map, then back.`

**Detection:** `\bHe\s+was\s+(angry|furious|scared|nervous|anxious|upset|confused)\b`, `\bShe\s+felt\s+(scared|afraid|nervous|anxious|panicked)\b`, `\bThey\s+were\s+(confused|scared|nervous)\b`

**Fix:** Replace the emotion statement with observable behavior or physical sensation.

---

### S06: 无锚点情感 — Unanchored Abstract Emotions

**Pattern:** Abstract emotion nouns (sadness, fear, joy, anger, despair, panic) appearing without sensory or physical anchoring in the same sentence or adjacent sentence.

**AI tell:** LLMs name the emotion without embodying it. Human prose grounds emotion in the body or in sensory detail — the reader feels the emotion, not just the label.

**Examples:**
- `A wave of fear washed over her.` → anchored (body)
- `Fear gripped her.` → anchored (body)
- `Fear.` → unanchored if it stands alone
- `She felt a deep sadness.` → unanchored

**Detection:** `\b(fear|sadness|joy|anger|despair|panic|anxiety|dread)\b` not followed within 30 chars by sensory word (`body|skin|chest|stomach|heart|breath|hand|muscle|grip|wave|flush|shiver`)

**Fix:** Add a physical anchor or sensory detail to the emotion statement.

---

### S07: 机械连接 — Mechanical Paragraph Connectors

**Pattern:** 3 or more consecutive paragraphs starting with `Then` / `After that` / `Next` / `Following this` / `Subsequently`

**AI tell:** LLMs structure temporal sequence mechanically with connective adverbs. Human prose uses scene cuts, action, dialogue, or internal thought to carry the reader forward — not connective tissue between every paragraph.

**Examples:**
- `Then he opened the door.` → `He opened the door.`
- `After that, they left.` → scene break or new subject
- `Next, she turned to face him.` → specific action leading directly into the next beat

**Detection:** Count consecutive paragraphs (blocks separated by blank lines) starting with `\b(Then|After\s+that|Next|Following\s+this|Subsequently)\b` — flag if count >= 3

**Fix:** Vary paragraph openings. Use action, dialogue, or sensory detail to carry the sequence. Occasionally drop the connector entirely — a new paragraph can imply "then" without stating it.

---

## P1 Rules — Should-Fix, Auto-Detectable

These are strong indicators of AI prose but may have legitimate exceptions.

---

### S08: 副词密度 — Adverb Density >5%

**Pattern:** Ratio of `-ly` adverbs to total words exceeds 5%.

**AI tell:** AI prose tends to adverb-heavy descriptions as a cheap substitute for precise verbs. Human prose typically runs 2–3% `-ly` adverbs.

**Detection:** Count words matching `\b\w+ly\b` / total word count > 0.05

**Fix:** Audit each `-ly` word. Most can be eliminated by choosing a stronger verb.

---

### S09: 句式单一 — Monotonous Sentence Structure

**Pattern:** 10+ consecutive sentences with identical opening structure (e.g., all starting with `[PROPER_NOUN] [VERBED]`).

**AI tell:** LLMs tend to lock into a rhythm. Human prose varies — sometimes a character walks in, sometimes a sound intrudes, sometimes the weather sets the scene before the character appears.

**Detection:** Break text into sentences. For each sentence, extract the first clause up to the first comma or verb. If 10+ consecutive sentences share the same pattern, flag.

**Fix:** Vary sentence openings. Use fragments, dialogue, action beats, subordinate clauses, and different subject positions.

---

### S10: 对话标签单调 — Dialogue Tag Monotony

**Pattern:** >60% of dialogue tags are bare `said`.

**AI tell:** LLMs rarely use varied tags — they default to `said` because it is neutral and unobtrusive. Human dialogue varies tags to signal tone, volume, and manner.

**Detection:** Count all dialogue tags (words before `said`/`asked`/etc. in `"..." tag pattern). Count `said` specifically. Flag if `said / total > 0.6` and total tags >= 5.

**Fix:** Use varied tags: `asked`, `replied`, `muttered`, `snapped`, `whispered`, `laughed`, `growled`, `echoed`, or no tag at all (action beats are often better than any tag).

---

### S11: 介词短语堆砌 — Nested Prepositional Phrase Chains

**Pattern:** 3+ levels of nested prepositional phrases in a single sentence fragment.

**AI tell:** LLMs sometimes generate sentences that read like dependency trees. The result is a sentence that is grammatically correct but cognitively dense — hard to parse in one reading.

**Examples:**
- `The report on the policy regarding the use of the funds for the project was completed.` → 5 levels
- `He stood at the edge of the cliff above the valley beyond the forest.` → 4 levels

**Detection:** Count prepositional phrase boundaries `\b(in|on|at|by|for|with|to|from|of|about|through|over|under|beneath)\b` chains >= 3 in a single sentence clause

**Fix:** Break the sentence. Move some prepositional content to a new sentence, or replace one level with a shorter modifier.

---

## P2 Rules — Nice to Fix

These indicate possible AI prose but have more legitimate exceptions.

---

### S12: 被动语态滥用 — Passive Voice >15%

**Pattern:** Ratio of passive voice constructions to total sentences exceeds 15%.

**AI tell:** LLMs generate more passive constructions than human prose on average. Passive voice is not wrong — but overuse is an AI tell.

**Detection:** Count sentences matching `\b\w+ed\b` where the subject receives the action (requires more than simple regex — context-aware detection). Simplified: count `\b\w+ed\s+(by|with|to)\b` constructions.

**Fix:** Convert passive to active where possible. `The door was opened by him.` → `He opened the door.`

---

### S13: 抽象名词过多 — High Conceptual Noun Density

**Pattern:** Ratio of abstract nouns (concepts, feelings, -tion/-ness words) to total content words exceeds 40%.

**AI tell:** AI prose over-abstracts. It talks about concepts (progress, realization, understanding, relationship, situation) rather than concrete particulars.

**Detection:** Identify words matching `\b\w+(tion|ness|ment|ance|ence|ity)\b` that refer to abstractions (not -tion words that are concrete like "fiction", "portion"). Flag if density > 40%.

**Fix:** Replace abstract nouns with concrete nouns or specific instances.

---

### S14: 章节等长 — Chapter Length Too Uniform

**Pattern:** All chapters in a project are within 5% of the same word count.

**AI tell:** AI models tend to generate chapters of similar length. Human novels have varying chapter lengths — climaxes tend to be longer, transitional chapters shorter.

**Detection:** Calculate word count per chapter. If coefficient of variation (stddev/mean) < 0.05 across all chapters, flag.

**Fix:** This is a project-level check. Vary chapter lengths intentionally — let narrative structure determine length, not a template.

---

## Implementation Note

Rules S01–S07 are implemented as auto-detectable checkers in `packages/quality-gate/src/rules/prose_style.py`. They accept prose text and return a list of violations with line numbers and descriptions, compatible with the quality-gate system.

Rules S08–S14 require more complex text analysis (word counts, sentence structure analysis, project-level aggregation) and are marked as deferred to a future phase.
