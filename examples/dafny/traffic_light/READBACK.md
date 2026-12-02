# Readback: traffic light controller (Dafny)

spec-sha256: `fa4a7398c49f88639ef335b5fa0d4f4eb0fbb469631b34828cc970a1ecdf02b4`

What `Traffic.spec.dfy` says, in plain language. Every claim names what checks it.

## Requires

- Starting from north-south green, both directions get a green within four ticks.
  Checked by `EveryoneGetsAGreen`.

## Forbids

- Both directions moving at once, after any number of ticks.
  Checked by `Forbids_BothDirectionsMoving`, which rests on `TickKeepsSafe` and `SafeForever`.
- A light going from green straight to red. Checked by `Forbids_GreenStraightToRed` and
  `GreenGoesThroughYellow`.

## Permits

- The cycle used here: green, yellow, red in one direction, then the other, repeating every
  four ticks. Checked by `Permits_TheFourStepCycle`.
- A state that should never occur, such as green in both directions, goes to all-red on the
  next tick. Checked by `Permits_GlitchStatesFailSafe`.

## Open questions

- A tick has no duration. How long a green lasts is outside this specification.
- Progress is only stated from the initial state. A controller could satisfy this and still
  stay all-red forever after a glitch. This implementation does not, but nothing forces that.
- Pedestrian phases, sensors and turn signals are not modelled.
