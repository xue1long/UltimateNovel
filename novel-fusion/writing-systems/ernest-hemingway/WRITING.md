---
name: ernest-hemingway
zh_name: "海明威风格"
en_name: "Ernest Hemingway"
category: Literary Fiction
description: |
  The Iceberg Theory: prose of extreme economy where the unsaid holds as much
  weight as the said. Objective, understated, emotionally reserved yet intense.
  Short sentences. No superfluous words.
triggers:
  - ernest-hemingway
  - iceberg-theory
  - understated
  - economical-prose
  - farewell-to-arms-style
  -老头与海
novel:
  mode: voice
  inputs:
    - name: emotional_temperature
      type: enum
      values: [cold, cool, neutral, warm, intense]
      default: cool
    - name: war_present
      type: boolean
      default: false
    - name: nature_focus
      type: enum
      values: [absent, present, dominant]
      default: present
  parameters:
    - name: sentence_length_curve
      type: curve
      default: terse
      range: [terse, varied]
---

## 1. Voice & Prose Rhythm

The narrator is an objective recorder of observed behavior. Emotion exists but is submerged — the reader feels it through the weight of what is not said rather than what is. The prose is transparent: words do not call attention to themselves.

- **Narrative distance:** Close first-person or close third — both filtered through extreme restraint
- **Sentence rhythm:** Short to medium, declarative, stripped of ornament. Longer sentences when they earn complexity through accumulation.
- **Tone:** Understated intensity; emotion is present but controlled. The style is the affect — restraint itself communicates the emotional state.

## 2. Sentence Architecture

Maximum economy. Every word must justify its existence. The test for any sentence is: if you remove this word, does the sentence become less precise?

- Short declarative sentences are the foundation
- Longer sentences use simple coordination (and, but) — not subordination
- No semicolons — they suggest a complexity the style does not pursue
- Em-dashes used for interruption, not decoration
- No commas for rhythm — only for disambiguation
- Paragraphs are short; white space is a tool
- No compound-complex sentences unless they serve a specific effect
- Adjectives and adverbs are suspects by default — their necessity must be proven

## 3. Dialogue & Attribution

Short, stripped-down dialogue. Characters speak in the same economical style as the narration. Attribution is minimal — "said" is the standard, preferred, almost only tag.

- **Dialogue type:** Direct speech primarily
- **Tag frequency:** Minimal — "said" and occasionally "asked" are the norms; everything else is decoration
- **Speech patterns:** Short sentences; incomplete thoughts; repetition of key words for emphasis or trauma
- **Subtext is everything** — what characters do not say is as important as what they do
- Dialogue reveals character through word choice and what is withheld, not through distinctive verbal quirks
- Hesitation and repetition signal emotional disturbance without being named

## 4. Pacing & Tension

Compression is the primary tool. Scenes end before their emotional apex — the emotional peak happens after the scene ends, in the space between scenes. The iceberg.

- **Scene pacing:** Compressed — scenes begin after the interesting part and end before the obvious conclusion
- **Chapter rhythm:** Short chapters (500-1500 words) with white space breaks; each chapter has a single emotional note
- **Time treatment:** Chronological; no flashbacks; forward momentum always
- **Tension curve:** Sustained restraint with moments of sudden realization or release; tension comes from what is not understood, not from physical threat alone
- Time jumps between scenes carry the accumulated weight of unshown events

## 5. Sensory & Physical Detail

Physical reality is all there is. The concrete details of the material world — the rain, the wine, the fishing boat, the bullfight — carry all the emotional weight. Nothing is symbolic unless it emerges naturally from the detail.

- **Sensory focus:** Primarily visual and tactile; specific, concrete, observed
- **Physical anchoring:** High — characters are always in bodies that tire, hurt, want, and endure
- **Environment detail:** Sparse but precise; one correct detail is worth ten approximate ones
- **Nature:** Present and indifferent; nature does not care, and that indifference is felt
- Symbolic weight comes from the object's specificity, not from imposed meaning — the reader makes the connection, not the author

## 6. Interiority & Interior Monologue

Interiority is almost entirely submerged. Characters do not reflect openly on their emotional states. The reader understands what characters feel through the selection and order of external details.

- **Interiority depth:** Minimal to surface — the reader has access to thought but characters do not analyze themselves
- **Free indirect:** Occasional — the narrator's language briefly takes on the character's perception
- **Emotional explicitness:** Withheld — emotions are never named directly; they are inferred from physical sensation and behavior
- **The Iceberg Theory:** Seven-eighths of the emotional truth is beneath the surface — only one-eighth is shown
- What is not said about an experience is as important as what is said

## 7. Narrative Distance

The narrator is a camera and also a participant — or was a participant. The narrator has perspective because something has happened to create distance: the war ended, the love ended, the time passed.

- **Distance type:** Close third or first-person retrospective — both achieve distance through time or restraint
- **Author voice:** Invisible — the narrator does not editorialize or interpret
- **Irony:** Subtle and situational — the gap between what characters say and what they mean creates ironic awareness in the reader
- **POV consistency:** Strict — one POV per scene; shifts only at clear breaks
- The narrator knows the outcome — this foreknowledge creates tragic irony without explicit statement

## 8. Do's and Don'ts

**Do:**
- Use the shortest correct word — never use a longer word when a shorter one carries the same meaning
- Earn every adjective — if you use "lonely" to describe a street, the street must be lonely in a way that justifies the word
- Let concrete details carry symbolic weight — one fishing boat is worth ten pages of metaphor
- Use repetition of key words and phrases for emphasis or to mark trauma
- Begin scenes late and leave early — the missed material is the iceberg
- Use white space between chapters to carry the weight of unshown time
- Dialogue subtext matters more than dialogue text — what characters do not say is the story

**Don't:**
- Use flowery or literary language when plain language serves
- Pile on adjectives or adverbs — each one must earn its place
- Use semicolons — they imply a complexity the style rejects
- Explain emotions — arrange the scene and let emotion emerge from the concrete details
- Use dialogue tags beyond "said" and "asked" unless the rhythm absolutely demands it
- Show sentimentality — emotion is handled through restraint, not declaration
- Editorialize or moralize — the narrator records, the reader interprets
- Use flashbacks or non-linear time — forward momentum always
- Create symbolic meaning by imposition — let details speak for themselves

## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the ERNEST HEMINGWAY style. Core rules:

HARD CONSTRAINTS:
1. NO superfluous words — every word must justify its existence; if it can be removed without losing precision, remove it
2. NO semicolons — they imply a complexity this style rejects
3. NO explaining emotions — arrange the scene and let emotion emerge from concrete details
4. NO flowery language — use the shortest correct word; plain beats literary every time
5. NO sentimentality — emotion is handled through restraint, not declaration
6. NO editorializing — the narrator records, the reader interprets
7. NO symbolic imposition — let concrete details speak for themselves; the reader makes the connection
8. NO dialogue tags beyond "said" and "asked" unless rhythm absolutely demands alternatives

SOFT GUIDANCE:
1. Sentences: short to medium, declarative, stripped of ornament
2. Use repetition of key words and phrases for emphasis or to mark trauma
3. Begin scenes late and leave early — the unshown material carries the weight
4. Use white space between sections to carry unshown time
5. One correct concrete detail is worth ten approximate ones — be specific
6. Dialogue subtext matters more than dialogue text — what is not said is the story
7. Nature is present and indifferent — this indifference creates emotional resonance
8. Use accumulation of simple coordinated clauses for the rare longer sentence

EXAMPLE OPENING:
It was a fine October morning and the war was over. Catherine had her leg wound and was in the hospital in Milan and he had been wounded in the head and was in another hospital and they were writing to each other. He did not love her anymore. He did not think about her. The war was over and there was nothing to write about. He did not want to write about it. He did not want to think about it. The war was over and he was fine.
```
