---
name: three-act-structure
zh_name: "三幕式结构"
en_name: "Three-Act Structure"
description: |
  Classic three-act narrative structure: Setup · Confrontation · Resolution.
  The foundational dramatic architecture used across genres.
  Trigger keywords: 三幕式, three act, classic structure, setup-confrontation-resolution.
triggers:
  - three-act
  - 三幕式
  - classic-structure
  - setup-confrontation-resolution
novel:
  mode: structure
  inputs:
    - name: genre
      type: enum
      values: [literary, sci-fi, fantasy, thriller, romance, horror, mystery, western]
      default: literary
      required: true
    - name: protagonist_count
      type: integer
      default: 1
      min: 1
      max: 5
    - name: has_subplot
      type: boolean
      default: false
    - name: target_length
      type: enum
      values: [short-story, novella, novel, epic]
      default: novel
    - name: subplot_count
      type: integer
      default: 0
      min: 0
      max: 3
    - name: chapter_count
      type: integer
      default: 20
      min: 3
      max: 100
    - name: act_two_split
      type: enum
      values: [none, midpoint, dark-night]
      default: midpoint
  parameters:
    - name: tension_curve
      type: curve
      default: pyramid
      range: [pyramid, rising, episodic, double, flat]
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
      - interiority
---

## Three-Act Structure

The three-act structure is the foundational dramatic architecture of Western narrative, dividing a story into three distinct movements that mirror the natural arc of disruption and resolution.

### Act One: Setup (approximately 25%)

The opening movement establishes the ordinary world, introduces the protagonist, and ends with an inciting incident that disrupts the status quo. The Setup introduces the protagonist's character, relationships, and the world they inhabit. By the end of Act One, the protagonist has entered the new situation and committed to action.

Key structural beats:
- **Ordinary World**: The protagonist's normal life before the story begins
- **Catalyst**: An event that disrupts the ordinary world
- **Debate**: The protagonist's internal struggle with whether to act
- **Break into Two**: The protagonist commits to the new situation

### Act Two: Confrontation (approximately 50%)

The middle act follows the protagonist's struggle against opposing forces. This is the longest act and is divided into two halves by a midpoint reversal. The first half sees the protagonist gaining allies and facing initial successes; the second half brings escalating complications and mounting pressure.

Key structural beats:
- **Fun and Games**: The protagonist tests their abilities in the new world
- **Midpoint**: A major reversal that raises the stakes
- **Bad Guys Close In**: External and internal pressures mount
- **All Is Lost**: A low point or false defeat
- **Dark Night of the Soul**: The protagonist's moment of despair

### Act Three: Resolution (approximately 25%)

The final act brings the story to its climax and denouement. The protagonist faces the central conflict and either achieves their goal or fails. The Resolution reestablishes a new equilibrium.

Key structural beats:
- **Break into Three**: The protagonist finds the solution or courage to act
- **Finale**: The climax where the central conflict reaches its peak
- **Final Solution**: The protagonist takes decisive action
- **New Equilibrium**: A new normal is established

### Craft Applications

The three-act structure can be applied across all fiction genres, though the specific content of each beat varies by genre expectation. Literary fiction may emphasize interiority within each beat; genre fiction may accelerate certain beats while elongating others based on reader expectation.
