---
name: readback
description: Read a formal specification back to the engineer in plain language as what it requires, forbids and permits, with every claim backed by a checked example. Use after writing or changing a specification, when a readback is reported stale, or when asked "what does this spec actually say" or "is this spec right".
argument-hint: "[module name]"
allowed-tools: Bash(mbp *) Read Grep Glob
---

# Readback

A proof shows the code matches the specification. Nothing shows the specification matches what
the engineer meant, except the engineer reading it. Most engineers cannot yet read the notation,
so you read it back, and you make the checker vouch for your reading.

Module: $ARGUMENTS

## Produce three lists

Read every specification file of the module (`mbp classify <path>` tells you which files those
are). Then write `READBACK.md` beside them with three sections.

**Requires.** What every correct implementation must do. One sentence per obligation, in the
engineer's words, with a concrete instance: "Paying the full price on a new order marks it
paid: a 100 order paid 100 becomes paid."

**Forbids.** What no correct implementation can ever do. Phrase each as the incident it
prevents: "An order is never shipped unless it has been paid in full, whatever sequence of
actions arrives."

**Permits.** What the specification leaves open, shown by what the current implementation
actually does: "A partial payment is ignored: paying 40 on a 100 order changes nothing." This
is the list to read most carefully. Every surprise in it is a missing rule.

## Every claim cites a check

A readback that is only prose can be wrong in the same way the specification can. So each
bullet ends with `Checked by` and the name of something the checker runs:

- Dafny: a lemma or method in the examples file. Claims in Requires and Forbids go in an
  `abstract module` that imports the specification abstractly (`import M : Spec`), so they hold
  for every implementation. Claims in Permits go in a module that imports the implementation.
- Lean: a theorem, or an `example` given a name.
- Tests: the title of a test.

Write the example first, get it to pass, then write the sentence. If you cannot make the
checker agree with a sentence, the sentence is wrong or the specification is, and that is the
finding to report.

`mbp readback` fails on any cited name that does not exist.

## Check for a specification that says nothing

Before you finish, try to break it:

- **The do-nothing test.** Would an implementation that ignores every input satisfy every
  obligation? If so there are no progress obligations. Say so.
- **The absurd-precondition test.** Is any precondition impossible to satisfy? Then everything
  after it is vacuously true.
- **The unused-clause test.** For each clause of the invariant, name a concrete state it rules
  out. If you cannot, it is redundant or mistyped.

Report what you find under a heading `Open questions`. These are questions for the engineer,
not decisions for you.

## Stamp it

The readback carries the hash of the specification it describes, so the tooling can tell when
one has changed without the other:

    mbp spec-hash <module>

Put the result on a line `spec-sha256: <hash>` near the top. Compute it last, after the
examples file is final, because the examples are part of what is hashed.

Editing `READBACK.md` asks the engineer for approval. That approval is the sign-off: they are
agreeing that this is what they want the code held to.

## Then walk them through it

Do not hand over a file and stop. Say the Forbids list aloud, shortest first. Then the Permits
list, and ask of each item: "is that what you want?" Change the specification only on a clear
answer.
