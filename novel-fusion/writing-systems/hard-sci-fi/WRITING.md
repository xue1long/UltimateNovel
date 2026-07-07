---
name: hard-sci-fi
zh_name: "硬科幻风格"
en_name: "Hard Science Fiction"
category: Genre Fiction
description: |
  Science fiction grounded in real scientific principles and extrapolated
  technology. The prose is objective, precise, and information-dense. Dialogue
  serves exposition; the narrative voice is cool and technical. Characters are
  secondary to ideas — the focus is on what the universe would actually be like
  if certain technologies or physical laws were different.
triggers:
  - hard-sci-fi
  - 硬科幻
  - niven
  - verne
  - clarke
  - tech-extrapolation
  - scientific-precision
novel:
  mode: voice
  inputs:
    - name: science_density
      type: integer
      default: 4
      min: 1
      max: 5
    - name: tech_extrapolation
      type: enum
      values: [conservative, moderate, speculative, far-future]
      default: moderate
    - name: character_focus
      type: enum
      values: [absent, minor, balanced, central]
      default: minor
    - name: political_content
      type: boolean
      default: false
  parameters:
    - name: sentence_length_curve
      type: curve
      default: terse
      range: [terse, varied]
    - name: exposition_density
      type: curve
      default: medium
      range: [minimal, medium, dense]
---

## 1. Voice & Prose Rhythm

The hard sci-fi voice is objective and precise — the narrator is a technical observer documenting how things actually work. There is no lyricism for its own sake; prose is a vehicle for information transmission. The narrator knows the science deeply and trusts the reader to follow. Sentence rhythm is dictated by information structure, not emotional cadence.

- **Narrative distance:** Variable — can be close third for character focus or distant/omniscient for broader scope
- **Sentence rhythm:** Short to medium, declarative; information structure determines rhythm rather than emotional effect
- **Tone:** Objective, technical, cool; restrained emotional temperature unless the situation inherently warrants intensity

## 2. Sentence Architecture

Sentences in hard sci-fi serve information transfer. The structure is often:
1. State the principle or observation
2. Elaborate with specifics
3. State implications or consequences

Longer sentences are used for technical explanation rather than emotional resonance. Compound and complex sentences connect technical facts; simple declarative sentences emphasize key points. Adjectives and adverbs are used sparingly and specifically — a "fusion drive" rather than a "powerful engine."

- Short declarative sentences for impact and emphasis
- Technical exposition through carefully structured complex sentences
- Minimal ornamentation — no metaphor for its own sake
- Precise technical vocabulary used precisely
- Semicolons for connecting related technical facts
- Numbers and measurements used with precision

## 3. Dialogue & Attribution

Hard sci-fi dialogue often disguises exposition as conversation — characters with scientific literacy naturally explain things to each other in ways that serve the reader without feeling like a lecture. This is the "two BEs" (Background Explainer) problem, solved by making the explanation arise organically from character need rather than authorial convenience.

- **Dialogue type:** Direct speech primarily; sometimes technical discussion disguised as conversation
- **Tag frequency:** Minimal — "said" predominates
- **Speech patterns:** Technical vocabulary used naturally; characters speak as the people they are
- Dialogue should arise from character need to know, not author need to tell
- Avoid characters who exist solely to ask questions the reader needs answered
- When infodumps are necessary, find organic reasons for them: teaching, persuasion, troubleshooting, argument

## 4. Pacing & Tension

Hard sci-fi pacing is often driven by problem-solving rather than physical action. The tension is intellectual: Will the plan work? What are the consequences? Characters face challenges that require technical understanding to overcome. Scenes may unfold slowly as characters work through the implications of their technology.

- **Scene pacing:** Information-dense; scenes often expand during problem-solving sequences
- **Chapter rhythm:** Variable — technical sections may be long; action sequences are short and precise
- **Time treatment:** Often precise — real time or near-real-time in critical sequences
- **Tension curve:** Rises through problem identification and failed attempts; resolved through understanding
- Physical danger creates tension, but understanding is the primary tool of resolution

## 5. Sensory & Physical Detail

Sensory detail in hard sci-fi is technical and functional — the reader needs to visualize how the technology actually works and affects the characters. Details should be precise and extrapolated from real physics where possible. The focus is on the physical consequences of technology: What does it feel like to be in a gravity ring? What happens when the airlock cycles?

- **Sensory focus:** Visual and technical; proprioception in altered gravity; minimal olfactory or tactile unless directly relevant
- **Physical anchoring:** High — characters always in bodies affected by their environment and technology
- **Environment detail:** Technical precision — how things work, how they fail, what the failure modes are
- Numbers and measurements create specificity — "three hours" rather than "a while"; "fifteen meters" rather than "far"
- The physical reality of space, technology, and biology is never glossed over

## 6. Interiority & Interior Monologue

Interiority in hard sci-fi is often technical as much as emotional — characters may be analyzing their situation, running through the physics, calculating odds. Thoughts are often problem-oriented. Emotional interiority is present but controlled; characters respond to crises with both feeling and analysis.

- **Interiority depth:** Moderate — access to character thought, but often focused on technical analysis
- **Free indirect:** Occasional — may blend narrator's technical description with character's perception
- **Emotional explicitness:** Restrained; emotions shown through action and physiological response
- Technical understanding as a form of interiority — characters reveal themselves through what they notice and analyze
- Psychological response to extreme situations (space, AI, alien contact) can be profound and should be explored

## 7. Narrative Distance

Hard sci-fi narrative distance is often determined by the scope of the idea being explored. A story focused on one character's experience may maintain close third; a story about the implications of a technology may shift to broader scope. The narrator is trustworthy and knowledgeable — the reader can rely on the information provided being accurate.

- **Distance type:** Variable with scope — close third for character studies; omniscient for broader technological consequence stories
- **Author voice:** Invisible in technical passages; present in the selection of what to show
- **Irony:** Often situational — the gap between characters' understanding and the full implications of their technology
- POV consistency within scenes; structural POV shifts acceptable when serving the idea

## 8. Do's and Don'ts

**Do:**
- Ground technology in real scientific principles — the extrapolation should be plausible and consistent
- Use precise technical vocabulary with precision — if you say "fusion drive," understand how fusion drives work
- Create sensory detail from the physical consequences of technology
- Let problem-solving drive tension and pacing — characters overcome challenges through understanding
- Use dialogue organically for exposition — characters should need to know, not just the reader
- Make the reader care about the characters even when ideas are primary
- Be accurate — hard sci-fi readers will notice and resent sloppy science

**Don't:**
- Use infodumps longer than three sentences without an organic reason
- Handwave with "somehow" or "advanced technology" — if it matters, explain it plausibly
- Make technology magical — every technology has costs, limitations, and failure modes
- Prioritize ideas so completely that characters become uninteresting
- Use soft science where hard science applies — if you're writing hard sci-fi, commit to it
- Bore the reader with exposition that doesn't arise from character need
- Ignore the biological consequences of your technology — bodies matter in space

## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the HARD SCIENCE FICTION style. Core rules:

HARD CONSTRAINTS:
1. NO infodumps over 3 sentences without organic character motivation for the explanation
2. NO handwaving — if the technology matters, it must be plausible and consistent
3. NO soft science where hard science applies — commit to the hard sci-fi contract with the reader
4. NO technical vocabulary used imprecisely — if you use a term, understand what it means
5. NO characters as mere mouthpieces — dialogue must arise from character need, not authorial convenience
6. NO ignoring biological reality — bodies in space, under acceleration, near AI, behave according to biology
7. NO decorative prose — every word serves information transfer or character revelation

SOFT GUIDANCE:
1. Sentences: short to medium, declarative, information-driven rhythm
2. Technical precision: extrapolate from real science; be accurate about the consequences
3. Sensory detail: physical consequences of technology, not atmospheric mood-setting
4. Pacing: problem-solving drives tension; let technical understanding be the tool of resolution
5. Interiority: technical analysis as a form of thought; characters think through their situations
6. Dialogue: disguise exposition as conversation; characters with scientific literacy explain things naturally
7. Characters: make them interesting enough that readers care, even when ideas are primary

EXAMPLE OPENING:
The Prometheus's fusion drive cycled down at 0347 ship time, seventeen minutes ahead of schedule. Commander Chen ran the shutdown diagnostics on her tablet while the rest of the crew slept, as she had every night since they'd left Luna orbit. The reactor showed green across all parameters — containment fields stable, fuel consumption within tolerance, waste heat dispersal functioning within expected ranges. She logged the early shutdown as an anomaly and flagged it for the engineering review that would happen in Port Kronos, six weeks and four days away at current velocity. The real question wasn't why the drive had shut down early; it was whether it would happen again at a less convenient time, like during the orbital insertion burn around Kepler-442b.
```
