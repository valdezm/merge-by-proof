# merge-by-proof

Code merges because a checker proves it meets a specification, not because someone read the
diff. What a person reviews is the specification: a few lines saying what the code must do.

This repository is a working toolkit for developing that way with a coding agent such as
Claude Code, and for teaching engineers to do it:

- a **Claude Code plugin** (hooks, skills and a small CLI called `mbp`);
- **verified examples** in Dafny and Lean, plus the same specification as property tests;
- **exercises** that teach loop invariants, with the agent coaching instead of answering;
- a **CI action** that reports, for each change, whether the proofs cover it.

## The idea

A program moves from state to state. A specification says which states are acceptable. A
proof shows no step can leave them.

| You already know | The same thing, verified |
|---|---|
| A state machine: `(state, input) → state` | the transition function |
| A reducer: `(state, action) → state` | the transition function |
| "The store is always valid" | an invariant: `{Inv} step {Inv}` |
| A precondition and a postcondition | a Hoare triple: `{P} code {Q}` |
| "It works for any sequence of actions" | induction over the sequence |

A coding agent is good at proposing code and proofs and bad at being certain. A proof checker
is the opposite. Put them in a loop and the agent no longer needs to be right the first time.
What nobody can check is whether the specification is what you wanted, so that is where the
engineer's attention goes. [docs/model.md](docs/model.md) has the long version, including
where the three notations differ.

## Who does what

| | Owns | Cannot |
|---|---|---|
| **Engineer** | the specification and the decision to change it | be skipped: an agent edit to a specification asks first |
| **Agent** | the implementation and the proofs | weaken a specification, assume a result, or end a turn on unverified work without saying so |
| **Checker** | the verdict | be argued with |

## What is in the box

| Tool | What it does | Where |
|---|---|---|
| Spec interview | turns what the engineer knows into a specification, in their words | `/merge-by-proof:spec-interview` |
| Readback | reads the specification back as *requires / forbids / permits*, each claim checked | `/merge-by-proof:readback`, `mbp readback` |
| Failure explainer | turns a verifier error into "start here, do this, end up there" | `/merge-by-proof:explain-failure`, `mbp explain` |
| Proving loop | propose, check, repair, with an honest way to stop | `/merge-by-proof:prove`, the hooks |
| Trust ledger | proved, tested or unchecked, and whether a change needs review | `/merge-by-proof:ledger`, `mbp ledger` |
| Teaching mode | coaches an engineer through exercises without giving answers | `/merge-by-proof:teach` |
| Adoption guide | first module in an existing repository | `/merge-by-proof:adopt` |

The hooks, on Claude Code's events:

| Event | What happens |
|---|---|
| `SessionStart` | the agent is told the rules and which files are specification |
| `PreToolUse` | an edit to a specification asks the engineer; `{:axiom}`, `axiom`, `{:verify false}` and similar are refused; a shell command that would modify a specification asks |
| `PostToolUse` | the module that changed is checked, and failures come back with a counterexample |
| `Stop` | the turn cannot end while a module it changed is unverified, unless the agent writes `MBP-UNRESOLVED: <module>: <reason>` |

## The ladder

Not everything deserves a proof. Each module sits on one rung, and the ledger says which.

| Rung | Checker | A pass means | Cost |
|---|---|---|---|
| **tested** | property tests against the specification as code | "we did not find a bug" | an afternoon |
| **proved** | Dafny or Lean | "there is no bug of this kind" | learning a verifier |

The order lifecycle is written on every rung so you can compare line for line:
[TypeScript](examples/property/order-reducer/src/spec.ts),
[Dafny](examples/dafny/order_lifecycle/Order.spec.dfy),
[Lean](examples/lean/MergeByProof/Orders/Spec.lean).

## Try it

**Watch a session.** In [the demo](demo/README.md) an engineer and an agent build a todo
app: the interview, a first attempt the checker rejects, three shortcuts the hooks stop, a
specification change, and a merge nobody reviews. [The transcript](demo/TRANSCRIPT.md) is
the whole session, and `python3 demo/replay.py` plays it again.

**Use the plugin** in Claude Code:

```
claude plugin marketplace add valdezm/merge-by-proof
claude plugin install merge-by-proof@merge-by-proof
```

It stays silent in any repository without an `mbp.json`. To start in your own repository run
`/merge-by-proof:adopt`.

**Read the examples.** Start with [the Dafny order lifecycle](examples/dafny/order_lifecycle):
the [specification](examples/dafny/order_lifecycle/Order.spec.dfy), its
[readback](examples/dafny/order_lifecycle/READBACK.md), then the
[implementation](examples/dafny/order_lifecycle/Order.impl.dfy), which is short because the
verifier does the case analysis: every proof in it is an empty pair of braces.

**Do the exercises.** With [Dafny](https://dafny.org) installed:

```
dafny verify examples/dafny/exercises/ex1_sum_to.dfy
```

It fails. Finding out why is the exercise. `/merge-by-proof:teach` will coach you, and a hook
stops the agent from writing the answer into the file.

**Run the checks.** `mbp` is plain Python with no dependencies:

```
plugin/bin/mbp doctor      # what is installed, is the config valid
plugin/bin/mbp verify      # run every module's checker
plugin/bin/mbp ledger      # the verdict for the current change
```

## Examples

| Example | Shows | Dafny | Lean |
|---|---|---|---|
| Order lifecycle | a state machine with data: edges, invariant, progress | [dir](examples/dafny/order_lifecycle) | [dir](examples/lean/MergeByProof/Orders) |
| Account ledger | imperative code, `modifies`, a loop invariant, conservation | [dir](examples/dafny/account_ledger) | [dir](examples/lean/MergeByProof/Ledger) |
| Traffic light | a truly finite machine, proved by checking every state | [dir](examples/dafny/traffic_light) | [file](examples/lean/MergeByProof/TrafficLight.lean) |
| Binary search | the classic loop invariant | [dir](examples/dafny/binary_search) | |
| The model | triples, machines and the induction behind every invariant | | [file](examples/lean/MergeByProof/Model.lean) |
| Three ways to cheat | proofs that build and prove nothing, and what catches them | | [dir](examples/lean/MergeByProof/Negative) |

## When does a change skip review?

`mbp ledger` gives one of four verdicts:

- **ELIGIBLE**: everything verifies, no specification or checking configuration changed, and
  every changed file is the implementation of a proved module. The proofs are the review.
- **REVIEW REQUIRED**: everything verifies, but something is outside what the proofs cover.
  The ledger lists what to look at. A changed specification is the usual reason, and reading
  that diff is the review.
- **BLOCKED**: something does not verify.
- **UNVERIFIED**: a checker was missing where the ledger ran. Not a pass.

So the pull request does not disappear. It shrinks to the part a tool cannot check. Whether
eligible changes merge automatically is your team's decision; see
[docs/trust.md](docs/trust.md).

## What this does not give you

- **A correct specification.** A proof shows the code matches the specification. If the
  specification is wrong, the code is provably wrong. The readback exists to catch this, and
  it relies on a person reading it.
- **Coverage of everything.** Only code inside a module is checked. I/O, wiring, performance
  and concurrency are outside these examples.
- **A security boundary in the hooks.** Hooks guide an honest agent. A shell command can
  always be phrased so a pattern misses it. The guarantee comes from CI running the same checks
  from a clean checkout, and from CODEOWNERS on the specification files.
- **An infallible checker.** The Dafny verifier, its SMT solver and the Lean kernel are
  trusted. The ledger names their versions.

## Status

Checked in CI on every push, with pinned toolchains (Dafny 4.11.0, Lean 4.36.0):

- every Dafny and Lean example verifies, and the Lean solutions are judged by
  `lake comparator` inside its sandbox;
- eighteen deliberate mutations of the examples, and three hand-written cheats, are each
  rejected ([tests/negative/run.py](tests/negative/run.py));
- the toolkit's own tests run against output captured from the real tools.

The plugin passes `claude plugin validate` and installs from this repository as a marketplace
(checked with Claude Code 2.1.334).

Not yet observed: the hooks firing inside a live Claude Code session. They are tested by
feeding the handlers the JSON the hooks reference documents and checking the JSON they return.
Run `/hooks` after installing to confirm they are registered, and see
[docs/claude-code.md](docs/claude-code.md).

The [todo-app demo](demo/README.md) is driven the same way. Its replay passed with Dafny
4.11.0 on a CI runner on 2 December 2026. On every push the tests replay it without a
checker, which covers the hook decisions and none of the proofs. Running it with Dafny is
not yet a CI step.

## Documents

- [docs/model.md](docs/model.md): the formal model, and where the analogy stops
- [docs/workflow.md](docs/workflow.md): a change from request to merge
- [demo/README.md](demo/README.md): that workflow played out on a todo app, with a transcript
- [docs/failures.md](docs/failures.md): three real failures and how to read them
- [docs/claude-code.md](docs/claude-code.md): plugin, hooks, Code Mode
- [docs/configuration.md](docs/configuration.md): `mbp.json` and the CLI
- [docs/trust.md](docs/trust.md): what a pass means and what it rests on
- [docs/screening.md](docs/screening.md): using a fast decision model such as Jev for triage
