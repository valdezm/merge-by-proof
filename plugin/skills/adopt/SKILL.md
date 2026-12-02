---
name: adopt
description: Bring merge-by-proof into an existing repository: pick the first module, choose its rung, write mbp.json, wire up hooks and CI. Use when asked to "set up merge-by-proof", "start verifying this repo", "add formal verification here", or when `mbp doctor` reports no configuration.
allowed-tools: Bash(mbp *) Read Grep Glob
---

# Adopt merge-by-proof in a repository

Do not try to verify a codebase. Verify one small thing that matters, end to end, and let the
engineer feel what changes. Then the next.

## 1. Pick the first module

Look for code that is all of these:

- **A state machine or a calculation**, not glue. Reducers, lifecycle transitions, pricing,
  permissions, quotas, ledgers, parsers.
- **Small.** One file, a few functions.
- **Pure, or nearly.** Push I/O to the edges first if you must. The checker reasons about
  functions, not about the network.
- **Expensive to get wrong.** The engineer should be able to name the incident.

Propose two or three candidates with a sentence each on what a specification would rule out.
The engineer picks.

## 2. Choose the rung

- Start **tested** when the team has never written a specification. The specification is
  written in their own language, as an invariant function and property tests. It costs an
  afternoon and it already changes how they review.
- Go to **proved** when the module is a real state machine, when it handles money or access, or
  when the tested version has been stable for a while and the invariant has stopped changing.
  Port the same invariant to Dafny or Lean. The examples in this plugin's repository show one
  specification written all three ways.

## 3. Write the specification first

Run the `spec-interview` skill, then `readback`. No implementation changes in this step.

## 4. Configure

`mbp init` writes a starter `mbp.json`. Add one module:

```json
{
  "name": "billing/invoice",
  "verifier": "dafny",
  "root": "verified/invoice",
  "spec": ["Invoice.spec.dfy", "Invoice.examples.dfy"],
  "impl": ["Invoice.impl.dfy"],
  "readback": "READBACK.md"
}
```

`verifier` is `dafny`, `lean` or `command`. A `command` module runs any test command and is
always reported as tested. Then:

    mbp doctor      # tools found, config valid, every module matches files
    mbp verify
    mbp ledger

Add `.mbp/` to `.gitignore`.

## 5. Guard it

Three layers, weakest to strongest. Use all three.

- **Hooks**, from this plugin. They ask before a specification is edited, check each edit, and
  stop a turn ending on unverified work. They guide an honest agent. They are not a wall.
- **CI.** Run `mbp ledger` from a clean checkout on every pull request, with the verifier
  versions pinned. This repository's `action.yml` does it in one step. CI never uses the cache.
- **CODEOWNERS.** List the specification files, readbacks, `mbp.json` and the workflow, so a
  change to any of them needs a named person's approval whatever the tools say.

## 6. Decide the merge policy with the engineer

The ledger reports ELIGIBLE when a change touches only the implementation of proved modules
and everything verifies. Whether eligible changes merge automatically is a team decision, and
a real one. A sensible first policy:

- eligible: one approval from anyone, or auto-merge after a day with no objection;
- review required: normal review, focused on what the ledger lists;
- blocked: no review until it verifies.

Tighten or loosen it once the team has seen a few weeks of ledgers.

## 7. Say what was not done

Finish by telling the engineer what is still unverified: everything outside the module, the
boundary where real inputs become the specification's types, and the assumption that the
specification is right. One verified module is a start, and it should be described as one.
