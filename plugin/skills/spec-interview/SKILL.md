---
name: spec-interview
description: Interview the engineer to turn a feature or a piece of existing code into a formal specification they can review. Use when starting a new verified module, when asked to "write a spec", "specify", "formalise" or "add an invariant", or before implementing anything in a merge-by-proof project that has no specification yet.
argument-hint: "[feature or file to specify]"
allowed-tools: Bash(mbp *) Read Grep Glob
---

# Specification interview

The engineer knows what the code should do. You know how to write that down so a checker can
hold code to it. The interview is how the two meet. The output is a specification the engineer
has read and agreed to, written before any implementation.

Target: $ARGUMENTS

## How to run it

Ask in the engineer's own vocabulary. Never ask them for a precondition or an invariant by
name. One question at a time, and wait for the answer. Skip a question when the code or an
earlier answer already settles it, and say what you assumed.

1. **States.** "What are the distinct situations this thing can be in?" (An order is new, paid,
   shipped...) Then: "What data goes with it?" (amounts, owners, counts).
2. **Events.** "What can happen to it?" These become actions, or methods.
3. **Edges.** For each state: "From here, what is allowed to happen next?" Draw the result as a
   small diagram in a comment. Everything not drawn is forbidden. Read the forbidden list back:
   people remember an edge when they hear it denied.
4. **What must never happen.** "If there were a bug here, what would the incident report say?"
   Each answer becomes a clause of the invariant. Push for the money, permission and
   data-loss cases.
5. **What must happen.** For each action: "When someone does this correctly, what are they
   owed?" These are the progress obligations. Without them, code that ignores every request
   satisfies the whole specification.
6. **Edges of the input.** Zero, empty, maximum, the same account twice, the action repeated.
   For each: is it rejected (a precondition the caller must meet) or handled (the code must
   cope)? This choice decides who is responsible, so make the engineer make it.
7. **What is deliberately left open.** Anything the engineer does not care about stays out.
   A specification that pins down everything is just a second implementation.

## Choose the rung

Ask what a bug here would cost, then recommend one:

- **tested**: the specification as executable predicates plus property tests. An afternoon.
  Finds most bugs. Proves nothing. Right for most code.
- **proved**: Dafny for imperative code with loops and arrays, Lean for pure functions and
  anything you want judged by `lake comparator`. Right for state machines, money, permissions,
  and code nobody will dare to change later.

Say which you recommend and why. The engineer decides.

## Write it down

Follow the layout of the examples in this plugin's repository:

- Dafny: `X.spec.dfy` holds an `abstract module` with the data, the edge relation, the invariant,
  and one bodyless lemma or method contract per obligation. `X.examples.dfy` holds the checked
  examples. The implementation will `refine` the abstract module, which is what stops it
  weakening a contract.
- Lean: `Spec.lean` holds the data, the invariant and a `structure Meets (f) : Prop` with one
  field per obligation. `Challenge.lean` states `def f := sorry` and `theorem f_meets : Meets f
  := sorry`. A comparator config names the theorem, the definition hole and the permitted axioms.
- Tests: `spec.ts` holds the invariant and edge relation as functions. The property tests hold
  one test per obligation.

Put a comment above each clause saying, in one plain sentence, what it rules out. That sentence
is what the engineer reviews.

Writing these files will trigger an approval prompt, because they are specification. That is
the engineer signing off. Do not write the implementation in the same step.

## Before you hand it over

- Run `mbp verify` so the specification at least type-checks.
- Run the `readback` skill. Do not skip it: it is where a specification that is formally fine
  and practically wrong gets caught.
- Add the module to `mbp.json` (spec files under `spec`, the future implementation under `impl`).

## Things that go wrong

- **You wrote the invariant from the code.** Then the code trivially satisfies it and you have
  proved nothing. Write it from the incident reports in step 4.
- **Only safety, no progress.** Check each action has at least one obligation that forces a
  state change.
- **Preconditions that hide the hard case.** `requires amount <= balance` makes overdraft the
  caller's problem. Sometimes right. Always a decision, never a default.
