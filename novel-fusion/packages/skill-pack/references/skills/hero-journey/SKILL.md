---
name: hero-journey
zh_name: "英雄之旅"
en_name: "Hero's Journey / Monomyth"
description: |
  The monomyth structure as defined by Joseph Campbell: Departure ·
  Initiation · Return. A protagonist is called to adventure, undergoes
  transformation, and returns changed. Trigger keywords: 英雄之旅, hero
  journey, monomyth, Campbell, transformation, call to adventure.
triggers:
  - hero-journey
  - 英雄之旅
  - monomyth
  - Campbell
  - call-to-adventure
  - transformation
novel:
  mode: structure
  inputs:
    - name: departure_type
      type: enum
      values: [refusal, reluctant, eager]
      default: reluctant
    - name: mentor_present
      type: boolean
      default: true
    - name: threshold_type
      type: enum
      values: [physical, psychological, both]
      default: both
    - name: ordeal_count
      type: integer
      default: 1
      min: 1
      max: 5
    - name: return_type
      type: enum
      values: [full-return, partial-return, no-return]
      default: full-return
    - name: supernatural_aid
      type: boolean
      default: true
    - name: threshold_count
      type: integer
      default: 3
      min: 1
      max: 7
  parameters:
    - name: atonement_depth
      type: curve
      default: moderate
      range: [absent, surface, moderate, deep, total]
  craft:
    requires:
      - dialogue-attribution
      - pacing
      - anti-ai-slop-prose
      - interiority
  writing_system:
    requires: false
    sections:
      - voice
      - pacing
      - interiority
      - narrative-distance
---

## The Hero's Journey (Monomyth)

The Hero's Journey, or monomyth, is a universal pattern of narrative structure identified by Joseph Campbell across world mythology. The journey consists of three main stages—Departure, Initiation, and Return—with multiple substages within each.

### Stage 1: Departure

The hero begins in the ordinary world but receives a call to adventure. Initial refusal of the call may occur before an encounter with a mentor figure who provides guidance and courage.

Key substages:
- **Ordinary World**: The hero's starting condition, often a state of imbalance or lack
- **Call to Adventure**: A challenge, quest, or disruption arrives
- **Refusal of the Call**: The hero's initial resistance due to fear or obligation
- **Meeting the Mentor**: A wise figure provides guidance, training, or supernatural aid
- **Crossing the Threshold**: The hero commits to the adventure and enters the special world
- **Threshold Guardians**: Initial challenges that test the hero's commitment

### Stage 2: Initiation

The hero undergoes a series of trials in the special world, faces the supreme ordeal, achieves a reward, and begins the road back. This is the stage of transformation where the hero is tested and changed.

Key substages:
- **Tests and Allies**: The hero faces challenges, makes friends, and confronts enemies
- **Approach to the Inmost Cave**: The hero prepares for the central ordeal
- **The Ordeal**: The hero faces their greatest fear or challenge—death and rebirth symbolism
- **Reward**: The hero achieves the goal or Elixir
- **The Road Back**: The hero begins the return but faces new complications
- **Resurrection**: A final test where the hero must use everything learned
- **Return with the Elixir**: The hero returns transformed, bearing a gift to benefit the ordinary world

### Stage 3: Return

The hero completes the circular path and returns to the ordinary world, bringing the gift or knowledge gained. The return may be complete, partial, or refused.

### Writing Applications

The hero's journey template is versatile across genres. Fantasy and science fiction often employ it literally; literary fiction may use it psychologically. The key is ensuring each substage contributes to the hero's transformation rather than merely ticking boxes.
