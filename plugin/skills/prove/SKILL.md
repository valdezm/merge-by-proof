---
name: prove
description: Implement code against an existing specification and get it accepted by the checker, using a propose, verify, repair loop. Use when asked to implement, fix or change code in a merge-by-proof module, to "make it verify", or to "prove" an obligation. Covers Dafny, Lean and property-tested modules, and how to run the loop in Code Mode.
argument-hint: "[module name]"
allowed-tools: Bash(mbp *) Read Grep Glob Edit Write
---

# Implement against a specification

The specification is fixed. You supply the implementation and whatever proof the checker needs.
You do not have to be right the first time, because the checker tells you when you are wrong.
You do have to be honest about the result.

Module: $ARGUMENTS

## Before writing anything

1. `mbp classify <files>` to see which files are specification (hands off) and which are yours.
2. Read the specification and its readback. If there is no readback, or `mbp readback` says it
   is stale, stop and run the `readback` skill first: you cannot implement what nobody has
   agreed on.
3. List the obligations. In Dafny these are the bodyless lemmas and method contracts in the
   abstract module. In Lean, the fields of `Meets` and the theorems in the challenge file.

## The loop

1. **Propose** the smallest implementation that could be right. Then the proof.
2. **Check.** Hooks run the checker after each edit and hand back failures. You can also run
   `mbp verify <module>`, or `mbp explain <module>` for counterexamples.
3. **Read the failure before changing anything.** Use the `explain-failure` skill's three-way
   split: is the code wrong, is the proof missing something, or is the specification wrong?
4. **Repair** the one thing the failure identified. Change one thing at a time. A proof that
   passes after five simultaneous changes teaches you nothing about which one mattered.
5. Repeat until `mbp verify <module>` passes with no placeholders.

Budget: if the same obligation has failed about five times with different attempts, stop
guessing. Either the approach is wrong or the specification is. Go to "When you are stuck".

## Finding loop invariants

The checker forgets everything about a loop except what the invariants say. Three reliable moves:

- Take each postcondition and replace "the whole input" with "the part processed so far".
  `t == Sum(a[..])` becomes `t == Sum(a[..i])`.
- Add the bounds on every loop variable: `0 <= i <= a.Length`.
- If maintenance fails, the invariant is probably true but not inductive. Read the
  counterexample: it shows a state the invariant allows and the loop cannot reach. Add the fact
  that rules that state out.

For recursion and for reducers the same job is called generalising the induction hypothesis:
state the lemma for every accumulator or every starting state, not only the initial one.

## While you work

- `assume` and `sorry` are fine as scaffolding. They let you check the shape of a proof before
  filling it in. The stop hook will not let the turn end while any remain.
- `{:axiom}`, `{:verify false}`, `decreases *`, `axiom`, `native_decide` are refused outright.
- Proof-only helpers (lemmas, ghost variables, auxiliary definitions) belong in the
  implementation file. Add as many as you need. The specification does not need to know.

## In Code Mode

With Code Mode on, run the loop as one script so that failed attempts do not fill the
conversation: apply an edit, run the checker, and return only the verdict and what is still
failing. A sketch, in the style of the example in the Code Mode documentation (check the helper
names against your version):

```javascript
const out = await $`mbp verify ${moduleName} --json --no-cache`.nothrow().text();
const [result] = JSON.parse(out);
({ status: result.status, failures: result.failures.map(f => [f.kind, f.file, f.line, f.message]) });
```

`mbp verify` exits non-zero when a module fails, so the script must not treat that as a crash.

The guards still apply inside a script. Each tool call it makes passes through the same
`PreToolUse` hook under the tool's usual name, so an edit to a specification still asks the
engineer and a refused construct is still refused. After the script ends, the `PostToolUse`
hook checks any module whose files changed, and the stop hook checks again at the end of the
turn. Long proof searches can run as background code.

Do not write a script that tries candidate edits to a specification file.

## When you are stuck

Say so, precisely. It is a good outcome: a stuck proof is often the first sign the
specification is wrong.

- State which obligation is unproved and the smallest counterexample or stuck goal you have.
- State your diagnosis: code, proof, or specification.
- If you think the specification is wrong, show the engineer the clause and the story. Propose
  the change. Do not make it.
- End your reply with one line per affected module:

      MBP-UNRESOLVED: <module>: <what is unproved and why>

  That line is what lets the turn end with unverified work, and it is what the engineer will
  search for later. Without it the stop hook sends you back.

## What done means

`mbp verify <module>` passes, `mbp scan` is clean, and you have not touched a specification
file. Then run `mbp ledger` and report its verdict as it stands. If it says review is required,
say why. Do not describe work as verified when the ledger does not.
