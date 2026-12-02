---
name: explain-failure
description: Explain a failed verification, proof or property test as a concrete story the engineer can follow, and work out whether the code, the proof or the specification is at fault. Use when `mbp verify` fails, when a hook reports "does not verify", or when asked "why does this fail", "what is the counterexample" or "what is Dafny / Lean complaining about".
argument-hint: "[module name]"
allowed-tools: Bash(mbp *) Read Grep Glob
---

# Explain a failure

A verifier message names an obligation and a line. An engineer needs a story: start here, do
this, end up there, and that is not allowed. Your job is the translation, and then the diagnosis.

    mbp explain $ARGUMENTS

prints each failure with its kind, the line of code, the clause of the specification, and a
counterexample when the checker gives one. Add `--json` for the structured form.

## Tell it as a trace

For each failure, in this order:

1. **The rule, in words.** Read the specification clause the failure points at and state it as
   the engineer would: "a shipped order must have been paid in full".
2. **The story.** From the counterexample: "Take a new order for 1 with nothing paid. Send
   `Ship`. The code moves it to shipped. Nothing was paid." Use the actual values.
3. **Where it goes wrong.** The line of the implementation that takes the wrong step.

Keep the three apart. The engineer should be able to disagree with any one of them.

## Check the counterexample before you repeat it

Dafny counterexamples come from the solver's internal model and are sometimes wrong or
incomplete. Datatype fields may be printed in a different order from the declaration. The
report marks them `NOT yet confirmed`. Before you tell anyone "here is the bug":

- Substitute the values into the code by hand and follow the path. Does the story hold?
- Better, make the checker confirm it: write a tiny lemma or test that pins those exact inputs
  and asserts the bad outcome. If it verifies, the counterexample is real.

Counterexamples from a property test are different: the test ran the code on that input. They
are real, and the report gives the seed to replay them.

A timeout is not a counterexample. It means "too hard as written", not "false".

## Decide which of three things is wrong

- **The code.** The story describes behaviour nobody wants. Fix the implementation.
- **The proof.** The code is right and the story is impossible in practice, but the checker
  cannot see why. Typical for loops: the counterexample shows a state "after some loop
  iterations" that the loop could never reach, such as a running total of 1 after zero
  iterations. The checker forgets everything about a loop except its invariants, so that state
  is allowed until an invariant excludes it. Strengthen the invariant or add the missing lemma.
  Do not change what is being proved.
- **The specification.** The story describes behaviour the engineer does want, and the
  specification forbids it. Or the reverse. Stop. This is not yours to fix. Show the engineer
  the story and the clause and ask which is right.

How to tell the first two apart: ask whether the counterexample's starting state is reachable
by real execution. If yes, the code is wrong. If only the checker's imagination reaches it, the
proof is missing something.

## What each kind of failure usually means

| Kind | Usual cause |
|---|---|
| postcondition | wrong code on one path, or a loop invariant too weak to imply it |
| invariant-entry | variables initialised wrongly before the loop |
| invariant-maintenance | wrong body, or an invariant that is true but cannot re-establish itself |
| precondition | a call made without first establishing what the callee needs |
| unproved-claim | an obligation from the specification left without a body |
| refinement | the implementation tried to change its own contract |
| unsolved-goals | the Lean proof stopped early: the goal shown is what remains |
| false-claim | the statement itself is false: no proof exists |
| statement-mismatch | the theorem proved is not the theorem in the challenge file |
| forbidden-axiom | the proof assumes something it was meant to prove |

## What you may not do

Do not make the failure disappear by weakening the claim: no `assume`, no `sorry`, no
`{:axiom}`, no deleting the obligation, no editing the specification to match the code. If you
cannot prove it, the useful output is the story and your diagnosis.
