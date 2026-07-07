---
name: gothic
zh_name: "哥特文学风格"
en_name: "Gothic Fiction"
category: Genre Fiction
description: |
  Dark, atmospheric prose steeped in dread, decay, and the supernatural. Gothic
  fiction creates psychological and physical terror through suggestion, restraint,
  and the weight of the unseen. The narrator is often unreliable, their perception
  colored by fear and Victorian repression. Short, sharp sentences punctuate
  long, suffocating descriptive passages. Atmosphere is everything.
triggers:
  - gothic
  - 哥特
  - dark-fiction
  - supernatural-horror
  - atmospheric-terror
  - Shirley-Jackson
  - Anne-Rice
  - Bram-Stoker
novel:
  mode: voice
  inputs:
    - name: supernatural_level
      type: enum
      values: [absent-psychological, suggested, present-ambiguous, explicit]
      default: suggested
    - name: period_setting
      type: enum
      values: [Victorian, Edwardian, modern, historical, timeless]
      default: Victorian
    - name: unreliable_narrator
      type: boolean
      default: true
    - name: romance_present
      type: boolean
      default: false
  parameters:
    - name: sentence_length_curve
      type: curve
      default: varied
      range: [varied, suffocating-long]
    - name: dread_density
      type: curve
      default: high
      range: [low, moderate, high, suffocating]
    - name: revelation_timing
      type: curve
      default: late
      range: [early, mid, late, withheld]
---

## 1. Voice & Prose Rhythm

The Gothic voice is suffocating, atmospheric, and psychologically unsafe. The narrator's perception is unreliable — colored by fear, repression, and sometimes supernatural influence. The prose rhythm itself creates unease: long, suffocating sentences that pile detail upon detail alternate with short, sharp sentences that cut like a blade. There is no safety in this prose; the reader is never comfortable.

- **Narrative distance:** Variable — often close first-person unreliable or close third with psychological restriction
- **Sentence rhythm:** Varied deliberately — long descriptive passages that build claustrophobia; short sentences for shock
- **Tone:** Dread-laden; cold; decaying; the world is not safe and was never meant to be

## 2. Sentence Architecture

Gothic sentence architecture creates unease through its texture. Long sentences accumulate sensory detail in a way that becomes oppressive — the reader feels trapped in the description, unable to escape. Short sentences arrive like shocks. The architecture serves the atmosphere: sentences should be difficult to read in the way that the situations they describe are difficult to experience.

- Long, complex sentences with multiple subordinate clauses for claustrophobic effect
- Periodic sentences that delay the main verb, creating anticipation and dread
- Short declarative sentences used sparingly for shock and revelation
- Semicolons create equivalences that unsettle — what does it mean that grief and architecture are the same?
- Fragment sentences for moments of psychic break
- Em-dashes for interruption by dread rather than for mere aside

## 3. Dialogue & Attribution

Gothic dialogue is sparse and laden with subtext. Characters do not say what they mean; they speak around the terrible thing at the center of the narrative. In Victorian settings, social convention forbids direct expression of transgressive desires and fears. The result is dialogue where subtext overwhelms text. Attribution is minimal — readers should feel the weight of what is not said.

- **Dialogue type:** Direct speech primarily; interior monologue takes the form of private terror
- **Tag frequency:** Minimal — said is nearly invisible; other tags used to signal psychological state
- **Speech patterns:** Formal in Victorian settings; fragmented in moments of psychological collapse
- Dialogue often fails to communicate — characters talk past each other, unable or unwilling to address what they know
- The things characters cannot say are as structurally important as what they say

## 4. Pacing & Tension

Gothic pacing is slow build to sudden revelation. Long passages of atmospheric description create a baseline of dread; tension accumulates through suggestion and restraint. When the reveal comes, it should be earned through the weight of what came before. Gothic horror relies on what is unseen — the imagination of the reader, properly primed by atmosphere, will always generate worse things than the author could describe.

- **Scene pacing:** Slow in atmospheric passages; sudden and sharp for revelations
- **Chapter rhythm:** Variable — some chapters long and building; others short and shocking
- **Time treatment:** Often non-linear; memory and trauma disrupt chronology
- **Tension curve:** Builds through accumulation; releases in sharp moments; never fully dissipates
- Scene breaks signal transitions into deeper dread — white space is the reader catching their breath

## 5. Sensory & Physical Detail

Gothic sensory detail focuses on decay, darkness, cold, and the sounds of silence. The environment is hostile and alive in its hostility — architecture breathes, shadows move, cold is predatory. Sight is unreliable; other senses often provide the truest information. Smell signals decay and wrongness. Cold indicates presence. Sound in silence indicates approach.

- **Sensory focus:** Cold, darkness, sound in silence — the senses that detect presence and danger
- **Physical anchoring:** High — the body is vulnerable, always at risk, never safe
- **Environment detail:** Decay, age, wrongness — spaces that should feel familiar made deeply alien
- Color drains from the palette — grays, blacks, the occasional blood-red
- Nature is not benign — storms, darkness, and wild creatures participate in the atmosphere of dread
- The body's physical responses to fear are as important as the fear itself: racing heart, cold sweat, inability to move or scream

## 6. Interiority & Interior Monologue

Gothic interiority is a site of terror. The narrator's mind is not safe — it may be influenced by supernatural force, infected by madness, or simply unable to process what it perceives. Interior monologue in Gothic fiction grapples with things that cannot be understood through reason. The narrator may know terrible things and be unable to speak them; may suspect truths that prove too terrible to articulate.

- **Interiority depth:** Deep, but the deep is not safe — thoughts may be intruded upon, controlled, or prophetic
- **Free indirect:** Frequent — the Gothic narrator's voice often merges with external supernatural pressure
- **Emotional explicitness:** Withheld at first; when emotions become explicit, it signals psychological break
- The mind's defenses against horror — denial, rationalization, misdirection — are as present as the horror itself
- Trauma is not processed but accumulates; the narrator may not understand their own reactions

## 7. Narrative Distance

Gothic narrative distance is psychologically unstable. The narrator may begin reliable and become increasingly unreliable as horror intrudes. The reader should never feel entirely secure in their understanding of what is happening. Omniscient narration can be used to show the gap between what characters know and what readers know, creating dramatic irony in which the reader dreads what the character cannot yet see.

- **Distance type:** Often close first-person unreliable; close third with psychological restriction; occasional omniscient for dramatic irony
- **Author voice:** Invisible — the horror should emerge from the material, not be pointed to by the author
- **Irony:** Situational and structural — the reader often knows more than characters; characters often know more than they can say
- Reliability is a spectrum, not a binary — the narrator may be partially trustworthy, or may lose reliability at crucial moments

## 8. Do's and Don'ts

**Do:**
- Use long sentences to suffocate the reader in atmosphere before cutting with short sharp revelations
- Let the unseen be worse than the seen — what the reader imagines is more terrible than what can be described
- Ground dread in physical sensation — cold, racing heart, inability to move, the sound of breathing
- Create unreliable narrators whose perceptions cannot be trusted because something is genuinely wrong
- Use architecture and environment as active participants in horror — buildings breathe, shadows move
- Build tension through restraint — the moment before the door opens is more terrible than what is behind it
- Use the gap between what characters say and what they mean as a structural tool
- Let silence and sound-in-silence create anticipatory dread

**Don't:**
- Explain the supernatural — if the ghost has a motivation, the story has failed
- Use jump scares — they are cheap and undermine the slow build of genuine dread
- Make the horror too physical — Gothic is psychological, the body as site of terror, not splatter
- Rush the revelation — the reader must wait, must dread, must imagine
- Make characters stupid — people in Gothic horror die because they cannot escape, not because they make obvious mistakes
- Provide resolution that explains everything — some doors should never be opened, some questions should never be answered
- Use Gothic elements decoratively — the darkness must serve the story, not merely set mood
- Allow the narrator to be fully stable — something must be wrong with the perception, even if it is only grief

## 9. Agent Writing Guide

```
SYSTEM PROMPT FRAGMENT:
You are writing in the GOTHIC FICTION style. Core rules:

HARD CONSTRAINTS:
1. NO explanation of the supernatural — if the ghost has a motivation, the story has failed
2. NO cheap jump scares — earn dread through atmosphere and restraint
3. NO reliable narrator — something is always wrong with the perception; grief, madness, or supernatural influence
4. NO resolution that explains everything — some doors should never be opened
5. NO physical splatter when psychological horror is available — the body is a site of terror, not gore
6. NO decorative Gothic — darkness and decay must serve story, not merely set mood
7. NO rational resolution — the reader should be left unsettled, not comforted

SOFT GUIDANCE:
1. Sentences: alternate suffocatingly long passages with short sharp cuts — rhythm creates unease
2. Sensory detail: cold, darkness, sound in silence, decay — the body detects what the mind cannot process
3. Atmosphere: architecture alive and hostile; environment participates in the dread
4. Dialogue: sparse, laden with subtext, characters speak around the terrible thing they cannot name
5. Pacing: slow build, sudden revelation — let the reader wait and dread what comes
6. Interiority: the mind is not safe — thoughts may be intruded upon, controlled, or prophetic
7. Reveal: what is not shown is always more terrible than what is shown; trust the reader's imagination
8. The body: racing heart, cold sweat, inability to move — physical response to fear is as important as the fear itself

EXAMPLE OPENING:
The house had been empty for eleven years when I came to claim it, and in those eleven years it had grown something in its walls that was not mold and not rot but a presence, a waiting. I felt it the moment I stepped through the door — not a sound, exactly, but an absence of sound so complete that my own breathing seemed an intrusion. The servants who had come before me had all left within the week, leaving behind only their wages and their apologies and a kind of terror in their eyes that I did not yet understand. I understood it by the third night, when I heard the breathing in the walls.
```
