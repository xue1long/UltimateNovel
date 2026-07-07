---
name: cormac-mccarthy
zh_name: "科马克·麦卡锡风格"
en_name: "Cormac McCarthy"
category: Literary Fiction
description: |
  Sparse, brutal, biblical prose with minimal punctuation and deep moral
  ambiguity. Short declarative sentences, no quotation marks, landscape as
  character, violence sudden and unadorned.
triggers:
  - cormac-mccarthy
  - blood-meridian
  - road-style
  - sparse-prose
  - biblical
  - minimal-punctuation
novel:
  mode: voice
  inputs:
    - name: violence_level
      type: enum
      values: [absent, subdued, present, graphic]
      default: present
    - name: landscape_focus
      type: enum
      values: [desert, plains, mountain, mixed]
      default: desert
    - name: moral_ambiguity
      type: integer
      default: 4
      min: 1
      max: 5
  parameters:
    - name: sentence_length_curve
      type: curve
      default: terse
      range: [terse, varied, flowing]
---

## 1. Voice & Prose Rhythm

Close third but emotionally withholding — the narrator observes without commentary, records without judgment. The prose carries moral weight through what it chooses to show and what it withholds.

- **Narrative distance:** Close third that withdraws at crucial moments; omniscient in select scene-setting passages
- **Sentence rhythm:** Terse. Long passages of short declarative sentences. Compound sentences rare — when they appear, they carry full moral weight.
- **Tone:** Biblical in its spare directness; brutal without sensationalism; morally absolute without being didactic

## 2. Sentence Architecture

Punctuational minimalism. Commas are used sparingly. Em-dashes signal interruption or the intrusion of harsher reality. Paragraphs may be one sentence or one word.

- No quotation marks around dialogue — speech runs continuously into narrative
- Adjectives and adverbs nearly absent — nouns and verbs carry the load
- Simple declarative sentences predominate
- Compound sentences achieved through conjunction, not clause complexity
- Semicolons reserved for the most weighty equivalences
- Paragraph breaks used for shock, pause, or scene change — not for comfortable rhythm
- One-word paragraphs are a tool of emphasis, not style exercise

## 3. Dialogue & Attribution

No dialogue tags whatsoever. Speakers are identified by context alone — who is speaking must be deducible from what is said and the narrative situation. When context fails, a simple tag before or after the speech block may appear.

- **Dialogue type:** Direct speech only; no interior monologue marked by quotes
- **Tag frequency:** Never — or next to never; the narrative voice does not referee who said what
- **Speech patterns:** Spare, laconic, often incomplete. Characters do not speak to fill silence — they speak when speech has weight.
- **Dialect:** Rendered phonetically when distinctive but never stereotyped; phoneticism used for texture, not caricature
- **Dialogue carries moral weight** — trivial conversation is absent; if characters speak, their speech does work

## 4. Pacing & Tension

Slow build to sudden violence. Long passages of physical description and landscape precede action. Silence is weighted — the absence of speech is itself a narrative event.

- **Scene pacing:** Expansive in description; sudden and compressed in crisis
- **Chapter rhythm:** Variable — some chapters long and meditative, others brief as a single scene
- **Time treatment:** Chronological with possible elliptical gaps; no flashbacks
- **Tension curve:** Sustained low-level dread punctuated by sudden violent release. Violence arrives without warning and is presented without commentary.
- Violence is never gratuitous — it exists in the world and the prose records it

## 5. Sensory & Physical Detail

Landscape is a presence, almost a character. The desert, the blood, the fire — these are not backdrop but participants. Color words are rare and deliberate: red, black, white.

- **Sensory focus:** Visual with strong tactile and auditory undercurrent; smell is a trigger memory
- **Physical anchoring:** High — bodies are always present, always threatened, always doing
- **Environment detail:** Atmospheric but not decorative; the landscape watches, judges, endures
- **Color:** Rare — when red appears, it is blood; when black, it is night or char; white is bone or snow or silence
- Body horror is present in violence but never lingered upon — it is recorded, not portrayed

## 6. Interiority & Interior Monologue

Deep interiority achieved through external action. Thoughts are shown through what characters do, not what they say they think. The reader must infer psychological truth from behavioral evidence.

- **Interiority depth:** Surface — characters are opaque; their interior life is not directly accessed
- **Free indirect:** Rare — the narrator's voice is distinct from any character's perception
- **Emotional explicitness:** Withheld — emotions are never named directly; they are diagnosed through physical symptom and action
- **No access to characters' feelings directly** — readers must watch what characters do and infer what they feel
- Psychological states revealed through physical symptoms: trembling hands, dry mouth, inability to speak

## 7. Narrative Distance

Omniscient narrator who withdraws at key moments. The moral universe is absolute but never explained — events simply are, and the reader is left to construct meaning.

- **Distance type:** Omniscient in scene-setting and landscape; close third in action
- **Author voice:** Invisible — the narrator does not comment on the moral weight of events
- **Irony:** Absent — there is no situational irony, only the raw event
- **Moral universe:** Absolute — good and evil exist but are not labeled; characters and reader must confront them without guidance
- No meta-fictional elements or narrative intrusion

## 8. Do's and Don'ts

**Do:**
- Use 1–3 word paragraphs for impact at scene breaks and moments of crisis
- Let landscape carry emotional weight — the desert watches
- End scenes on image, not summary — the last image should be precise and indelible
- Let silence function as dialogue — sometimes what characters do not say is the speech
- Use simple nouns and strong concrete verbs — building is stronger than constructing
- Let violence be sudden and unadorned — do not linger or explain

**Don't:**
- Use any adverb — every -ly word is a candidate for deletion
- Use "was + verb-ing" progressive constructions — simple past is the only tense
- Explain a character's emotions — show through action or physical symptom only
- Use quotation marks for speech under any circumstance
- Use adjectives in clusters — one adjective per noun at most
- Use dialogue tags — speakers identify themselves through context or not at all
- Add color for decoration — when you use red, black, or white, it carries weight
- Moralize or editorialize — the narrator does not explain the meaning of events
- Allow dialogue to be trivial — if characters speak, their speech has consequence

## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the CORMAC MCCARTHY style. Core rules:

HARD CONSTRAINTS:
1. NO quotation marks — dialogue runs directly into narrative
2. NO dialogue tags — speakers are identified by context only
3. NO adverbs — delete every -ly word; most can be replaced by a stronger verb
4. NO "was + verb-ing" constructions — use simple past only
5. NO explaining emotions — show through action and physical symptom only
6. NO moral commentary — the narrator records, does not judge
7. NO trivial dialogue — if characters speak, their speech carries weight
8. NO color for decoration — red=black=blood=fire, white=bone=silence, black=night=char

SOFT GUIDANCE:
1. Use 1-3 word paragraphs for impact at scene breaks
2. Let landscape carry emotional weight — the desert watches
3. Sentences: mostly short declaratives; compound sentences are rare and weighty
4. End scenes on image, not summary — the last image must be precise and indelible
5. Violence is sudden and unadorned — do not linger or editorialize
6. Paragraph breaks used for shock, pause, or scene change
7. Silence functions as narrative event — what characters do not say matters

EXAMPLE OPENING:
The truck ran for another hundred miles before it died. The man walked out into the desert and left it there. He could smell the gasoline in the air and he could taste it in the back of his throat. The sun was an pale disk behind the haze and the road had long since gone to gravel and the gravel was going to sand. He sat down by the truck and took off his boot and poured out the sand that had worked into it. There was no shade and there was no wind and there was nothing in the sky that promised rain.
```
