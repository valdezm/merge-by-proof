# A change, from request to merge

What each party does at each step, and which part of the toolkit is involved.
[The demo](../demo/README.md) plays these steps out on a todo app, with the real output of
each hook and of the checker.

## 1. The engineer says what they want

In ordinary language. If the module has no specification yet, the agent runs the
**spec interview**: states, events, allowed transitions, what must never happen, what must
happen, and what is deliberately left open.

## 2. The specification is written, and read back

The agent writes the specification. Each write to a specification file raises an approval
prompt, so nothing lands unseen.

Then the **readback**: the specification in plain language as *requires*, *forbids* and
*permits*, each claim tied to a lemma, theorem or test the checker runs. The engineer reads
the *permits* list hardest, since every surprise there is a missing rule. Approving the
readback is the sign-off.

Nothing has been implemented yet. This is the step that replaces most of code review.

## 3. The agent implements against it

The **proving loop**:

1. propose an implementation and a proof;
2. the `PostToolUse` hook runs the module's checker and returns any failure, with a
   counterexample when the checker has one;
3. the agent reads the failure, decides whether the code, the proof or the specification is at
   fault, and repairs the one thing identified.

While this runs:

- `assume` and `sorry` are allowed as scaffolding;
- `{:axiom}`, `{:verify false}`, `decreases *`, `axiom`, `native_decide` and similar are refused
  at the edit, because none has an honest use in a finished proof;
- an edit to a specification file asks the engineer, with the reason shown.

## 4. The turn ends, one of two ways

**Verified.** Every module the turn touched passes, with no placeholders. The stop hook lets
the turn end.

**Stuck, and said so.** The agent could not prove something, or thinks the specification is
wrong. It ends its reply with

    MBP-UNRESOLVED: <module>: <what is unproved and why>

and the stop hook lets the turn end. Without that line the hook sends the agent back to work.
The line is greppable on purpose: it is the record that unverified work exists.

What the hook prevents is the third way: stopping with "done" while something is unproved.

## 5. The engineer looks at what a tool cannot check

`mbp ledger`, or the CI comment, gives the verdict.

- **ELIGIBLE**: the change is entirely inside proved modules and no specification changed.
  There is nothing for a person to check that the checker has not.
- **REVIEW REQUIRED**: the ledger lists why. The engineer reviews those items. For a
  specification change, that means reading the specification diff and the readback.
- **BLOCKED**: back to step 3.

## 6. CI repeats everything from a clean checkout

Same checkers, pinned versions, no cache, and the Lean judge in its sandbox. CI also runs the
negative tests, which mutate the examples and require each mutation to be rejected. The CI
verdict is the one that counts.

## Where the five tools sit

```
engineer ── spec interview ──► specification ◄── readback ── engineer signs off
                                     │
                                     ▼
agent ── proving loop ──► implementation + proof ──► checker
              ▲                                         │
              └────────── failure explainer ◄───────────┘
                                     │
                                     ▼
                              trust ledger ──► merge, or review of what is listed
```

Teaching mode uses the same loop with the roles swapped: the engineer proposes, the checker
judges, and the agent only explains what the checker said.

## In Code Mode

Code Mode (`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`, Claude Code 2.1.323 or later) lets the agent
write one JavaScript program that makes many tool calls and returns only what it needs. It
suits step 3: a script can edit, run `mbp verify --json`, and hand back the verdict and the
remaining failures, so failed attempts do not fill the conversation. Long proof searches can
run as background code.

The guards survive it. Per the Code Mode documentation, each tool call a script makes still
passes through `PreToolUse` hooks under the tool's usual name, so the specification guard and
the refused-construct check apply to calls made from code. See
[claude-code.md](claude-code.md) for the details and the caveats.

## With a fast decision model

A model such as Jev answers narrow typed questions in a fraction of a second. It returns a
probability, so it never replaces the checker. It is useful beside it:

- before step 5, flag specification diffs that look like weakenings;
- flag a specification a do-nothing implementation might satisfy;
- notice unverified changes to logic that probably deserves a specification.

It can add a reason to look. It cannot remove one. See [screening.md](screening.md).
