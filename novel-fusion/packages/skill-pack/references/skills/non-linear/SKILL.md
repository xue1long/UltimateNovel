---
name: non-linear-structure
zh_name: "非线性叙事"
en_name: "Non-Linear Narrative Structure"
description: |
  Narrative structures that deviate from chronological order: in medias res,
  flashback, flash-forward, braided timelines, and fragmented chronology.
  Trigger keywords: 非线性, non-linear, in-medias-res, flashback, flash-forward,
  braided, fragmented, discontinuous time.
triggers:
  - non-linear
  - 非线性
  - in-medias-res
  - flashback
  - flash-forward
  - braided
  - fragmented
  - discontinuous
novel:
  mode: structure
  inputs:
    - name: structure_type
      type: enum
      values: [in-medias-res, flashback-only, flash-forward-only, braided, fragmented, circular]
      default: in-medias-res
    - name: timeline_count
      type: integer
      default: 2
      min: 2
      max: 5
    - name: reveal_order
      type: enum
      values: [chronological, reverse, scrambled, strategic]
      default: strategic
    - name: anchor_present
      type: boolean
      default: true
    - name: misdirection_level
      type: enum
      values: [none, mild, moderate, severe]
      default: mild
    - name: reader_anchoring
      type: integer
      default: 3
      min: 1
      max: 5
  parameters:
    - name: temporal_gap_size
      type: curve
      default: moderate
      range: [small, moderate, large, extreme]
    - name: transition_clarity
      type: curve
      default: clear
      range: [seamless, clear, gradual, abrupt]
  craft:
    requires:
      - dialogue-attribution
      - pacing
      - anti-ai-slop-prose
      - pov-consistency
  writing_system:
    requires: false
    sections:
      - voice
      - pacing
      - narrative-distance
---

## Non-Linear Narrative Structure

Non-linear narrative deliberately disrupts chronological order to create specific effects: suspense through delayed revelation, thematic resonance through juxtaposition, and psychological authenticity in how humans actually remember and anticipate.

### Common Non-Linear Techniques

**In Medias Res**: The story opens in the middle of the action, with the reader dropped into a crisis or pivotal moment. Chronological context is provided later, creating immediate engagement through uncertainty about how the situation developed.

**Flashback**: A scene interrupts the present narrative to show an earlier event. Flashbacks can be single or multiple, brief or extensive. They reveal backstory, explain motivation, or provide counterpoint to present events.

**Flash-Forward**: Less common than flashback; a scene projects into future events. Creates anticipatory tension or ironic contrast between expectation and reality.

**Braided/Nested Timelines**: Multiple timelines run in parallel, often alternating chapter by chapter. The reader must construct chronological order while appreciating thematic connections between periods.

**Fragmented Chronology**: Events are presented out of order, forcing the reader to reassemble the story like a puzzle. Creates engagement through active reader participation.

**Circular Structure**: The narrative ends where it began, often with new understanding. Creates a sense of completeness and thematic return.

### Craft Considerations

Non-linear structure requires careful reader anchoring. Techniques include:
- Clear spatial or character anchors that remain consistent across timelines
- Distinct voice or tone shifts between time periods
- Consistent thread markers (objects, phrases, images) that recur across timelines
- Strategic exposition to prevent reader confusion from becoming frustration

The technique should serve thematic purpose: temporal disruption can mirror psychological states (trauma, memory, anticipation), reinforce theme through juxtaposition, or create suspense through selective revelation.
