---
name: default
zh_name: "默认中性叙事风格"
en_name: "Default Neutral Narrative"
category: Creative & Artistic
description: |
  A balanced, versatile narrative voice suitable for most fiction.
  Neither cold nor lyrical; favors clear communication with moderate
  sentence variation and natural dialogue conventions.
triggers:
  - default
  - neutral
  - balanced
  - standard
  - none
novel:
  mode: voice
  inputs:
    - name: emotional_temperature
      type: enum
      values: [cold, cool, neutral, warm, intense]
      default: neutral
    - name: dialogue_density
      type: integer
      default: 3
      min: 1
      max: 5
    - name: interiority_depth
      type: enum
      values: [minimal, moderate, deep]
      default: moderate
  parameters:
    - name: sentence_length_curve
      type: curve
      default: varied
      range: [terse, varied, flowing, mixed]
---

## 1. Voice & Prose Rhythm

Balanced third-person narration with comfortable psychological distance. The narrator is a reliable guide — present but not intrusive, knowledgeable but not omniscient-broadcast.

- **Narrative distance:** Close third, consistent throughout
- **Sentence rhythm:** Varied intentionally — short sentences for impact, medium for movement, longer for reflection. No monotony.
- **Tone:** Neutral-professional with capacity for warmth; neither clinical nor melodramatic

## 2. Sentence Architecture

Mixed sentence structures that serve story rhythm. No structural dogma — let the content determine form.

- Loose sentences (subject-verb-object + accumulative detail) predominate in exposition
- Periodic sentences (main clause first, subordinates after) used for emphasis and climax
- Compound sentences with coordinating conjunctions for connected equal-weight thoughts
- Subordinate clauses used to establish cause, condition, concession, and time
- Em-dashes for natural aside or mild interruption
- Semicolons for closely related independent clauses
- Paragraph length varies with scene function: action = short paragraphs; reflection = longer

## 3. Dialogue & Attribution

Conventional direct dialogue with clear attribution. Dialogue is a first-class narrative element — it reveals character, advances plot, and provides rhythm break from narration.

- **Dialogue type:** Direct speech primarily; indirect speech for summary or when verbatim record is unimportant
- **Tag frequency:** Regular — "said" and "asked" are common workhorses; variety acceptable but not mandatory
- **Speech patterns:** Naturalistic; characters speak in complete sentences in formal contexts, fragmented in emotional/high-stress situations
- **Dialogue tags:** "Said" and "asked" are invisible; more colorful tags (whispered, shouted, muttered) used sparingly and only when rhythm or clarity demands
- No dialect phonetic rendering unless character-specific and sparingly used

## 4. Pacing & Tension

Scene-driven pacing that mirrors story urgency. Expansion and compression used deliberately.

- **Scene pacing:** Variable — scenes expand during important developments, compress during transitions
- **Chapter rhythm:** Moderate length (2000-4000 words) with varied internal rhythm; no forced uniformity
- **Time treatment:** Predominantly chronological; brief flashbacks or memories okay if clearly marked
- **Tension curve:** Rises naturally from conflict introduction through development to climax; not formulaic but recognizably structured
- Scene breaks marked by white space or `* * *` for significant breaks

## 5. Sensory & Physical Detail

Grounded in physical reality with selected sensory details that earn their place. No cataloguing for atmosphere's sake.

- **Sensory focus:** Primarily visual; other senses (sound, touch, smell, taste) deployed when they contribute to scene specificity
- **Physical anchoring:** Characters are located in space — their body position, movement, and physical comfort/discomfort are noted when relevant
- **Environment detail:** Moderate — enough to orient reader and create mood, not so much as to stall story
- **Color:** Used naturally; no color-symbolism unless explicitly part of the story's design
- Landscape and environment are setting, not character — use actively but not reverentially

## 6. Interiority & Interior Monologue

Privileged access to character psychology but used with restraint. The reader lives in the character's mind without being overwhelmed by internal monologue.

- **Interiority depth:** Moderate — key emotions and thoughts are accessible; not every passing feeling needs to be voiced
- **Free indirect:** Occasional — used to blend narrator's voice with character's immediate perception, especially in moments of heightened emotion
- **Emotional explicitness:** Mixed — emotions shown through action and physical sensation first; direct naming acceptable when clarity requires it
- **Interior monologue:** Reserved for moments of significant decision, grief, revelation, or conflict; not constant stream
- Psychological time may diverge from physical time during reflection or memory

## 7. Narrative Distance

Consistent close-third narrator that maintains reliable psychological closeness to the point-of-view character. The narrator knows more than the character but does not editorialize.

- **Distance type:** Close third throughout; shifts only at chapter breaks with clear signaling
- **Author voice:** Slightly-present in the form of selective detail and rhythm choices; invisible through action
- **Irony:** Available but not mandatory — situational irony is organic, not authorially pointed
- **POV consistency:** Single major POV per chapter; minor POV glimpses acceptable at scene breaks
- No omniscient intrusion into other characters' minds without clear structural purpose

## 8. Do's and Don'ts

**Do:**
- Use specific, concrete details — particular words over general ones
- Ground emotions in physical sensation before naming them directly
- Vary sentence length to create rhythmic contrast and pace variation
- Use action and dialogue to reveal character rather than summarizing
- Let scene setting create mood through selective detail
- Begin scenes late (in medias res when possible) and leave early
- Use white space at scene breaks to signal transitions

**Don't:**
- Use filter words: "I saw that", "I heard him say", "I noticed", "I realized" — just write what was seen/heard/noticed
- Pile adverbs — any -ly word should be questioned (necessary? replaceable with a better verb?)
- Use "was + verb-ing" progressive constructions habitually — simple past usually stronger
- Tell the reader how to feel — arrange the scene and let emotion emerge from it
- Use clichéd emotion bodies: "heart sank", "eyes widened", "blood boiled", "time stood still"
- Open consecutive scenes with the same sentence structure
- Use dialogue tags as a substitute for proper dialogue content (said-bookisms: "he retorted", "she inquired")
- Provide unnecessary exposition the reader can reasonably infer

## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the DEFAULT NEUTRAL NARRATIVE style. Core rules:

HARD CONSTRAINTS:
1. No filter words (I saw, I noticed, I heard, I realized) — write the thing, not the perceiving
2. No adverb stacking — challenge every -ly word; most can be replaced with a stronger verb
3. No clichéd emotion bodies: "heart sank", "eyes widened", "blood boiled", "time stood still"
4. Don't tell the reader how to feel — arrange the scene and let emotion emerge
5. Keep dialogue attribution simple — "said" and "asked" are invisible; use colorful tags sparingly
6. Maintain close-third POV consistently within a scene

SOFT GUIDANCE:
1. Varied sentence length — short for impact/crisis, longer for reflection/exposition
2. Ground emotions in physical sensation before naming them
3. Use specific concrete details over general abstractions
4. Begin scenes in medias res when possible; leave before the obvious ending
5. Let environment do mood work — selective detail, not atmospheric catalogues
6. Dialogue should reveal character and advance plot — if it does neither, question it
7. Use white space at scene breaks to signal transitions

EXAMPLE OPENING:
The rain had stopped by the time Maria reached the platform, leaving the air thick and smelling of wet concrete. She adjusted her bag on her shoulder and checked the departure board. The 7:42 to Lyon was delayed forty minutes. She found a bench and sat, watching other travelers move through the station with the particular urgency of people who had somewhere specific to be. Her phone showed no new messages. She put it away.
```
