# The model

Three notations that engineers meet separately describe the same thing. This page says what
they share, proves nothing itself (the Lean file does that), and is careful about where the
resemblance ends.

## What they share

| | Before | Step | After |
|---|---|---|---|
| Finite automaton | state `q` | input symbol `σ` | state `δ(q, σ)` |
| Reducer | store `state` | dispatched `action` | `reducer(state, action)` |
| Hoare triple | any state satisfying `P` | command `C` | a state satisfying `Q` |

Each is a transition from one state to the next. The triple, written `{P} C {Q}`, reads: if
`C` starts in a state where `P` holds, it ends in a state where `Q` holds.

[`examples/lean/MergeByProof/Model.lean`](../examples/lean/MergeByProof/Model.lean) writes
this down for the deterministic case in about a hundred lines:

- `Triple P c Q` is `∀ s, P s → Q (c s)`.
- `Machine` is an initial state and a `step : state → input → state`.
- `Invariant` says every step is a triple `{Inv} step a {Inv}`.
- `invariant_run` proves that if one step preserves `Inv`, any list of steps does.

That last theorem is the whole subject. "The order is always legal", "the store is always
valid" and "the loop invariant holds on exit" are all that one induction.

## Where they differ

The resemblance is real and it is not an identity. The differences are what make verification
harder than drawing a state diagram.

**Sets of states instead of states.** An automaton lists its states. A triple describes a set
of states with a formula, which is how it can talk about integers, arrays and heaps, where
listing is impossible. The traffic light example has nine states and is proved by trying all
nine. The order lifecycle has an amount in it, so no list will do and the invariant is a
formula. Most real code is the second kind.

**Loops.** A reducer is one total function. A method with a loop is not: the checker does not
run the loop, it replaces it with whatever the loop invariant says. Forget an invariant and the
checker "forgets" everything the loop did. Exercise 1 shows this: the body is correct, and
without `invariant s == SumUpTo(i)` the checker imagines `s == 1` after zero iterations.

**Termination.** A triple of the usual kind promises the postcondition *if* the code finishes.
Dafny also demands a `decreases` measure so that it does finish. `decreases *` gives that up,
which is why the scan refuses it.

**Memory.** Imperative code changes things in place. A contract has to say what it may touch
(`modifies`) and may refer to earlier values (`old(...)`). A reducer never needs either.

**What is asked.** Automata theory mostly asks which input strings are accepted. Verification
mostly asks which states are reachable. `accepts_iff_triple` in the Lean file shows the first
is a special case of the second.

**Nondeterminism and concurrency.** Nothing in this repository models either. Both exist in
real systems and both need more machinery than is here.

## Refinement, or why the implementation cannot move the goalposts

The rule of consequence (`Triple.consequence` in the Lean file) says a triple survives a
stronger precondition and a weaker postcondition. Turned around, it says what an
implementation may do to a contract it inherits: demand *less* of callers and promise *more*.
Never the reverse.

Both checkers enforce this mechanically, which is what lets the specification live in a
protected file:

- **Dafny.** The specification is an `abstract module` with bodyless lemmas and method
  contracts. The implementation is `module Impl refines Spec`. Dafny rejects a refinement that
  adds a precondition (`a refining method is not allowed to add preconditions`), and reports an
  inherited obligation left without a body. The protected examples file imports the
  implementation *as* a refinement of the specification, so an implementation that stops
  refining fails to resolve.
- **Lean.** The specification's statement lives in a protected challenge file with `sorry` for
  holes. `lake comparator` checks that the solution proves the same statement, fills only the
  declared definition holes, uses only the permitted axioms, and is accepted by the kernel.

[`examples/lean/MergeByProof/Negative`](../examples/lean/MergeByProof/Negative) has three
solutions that build without error and prove nothing. The comparator rejects each.

## Why an agent and a checker fit together

A language model proposes plausible text. A checker accepts or rejects with certainty and
often says why. In a loop, the model's unreliability costs time instead of correctness: a wrong
proposal is rejected and tried again.

Two limits on that picture:

- The checker is certain *relative to the specification*. It cannot tell you the specification
  is the right one. Nor can the model.
- Models are uneven at the hard part, which is inventing invariants and lemmas. The loop makes
  failure safe, not rare. That is why `MBP-UNRESOLVED` exists: a proof the agent cannot find is
  information, and often the first sign of a wrong specification.

## Further reading

- C. A. R. Hoare, "An Axiomatic Basis for Computer Programming" (1969), where the triple comes from.
- The Dafny reference manual, on refinement and loop invariants: <https://dafny.org>.
- The Lean language reference: <https://lean-lang.org/doc/reference/latest/>. Since 4.35 it
  includes `vcgen`, an experimental verification condition generator that brings contracts and
  loop invariants to Lean's own imperative `do` notation. It is not used here because it is
  still marked experimental.
