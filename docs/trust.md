# What a pass means

## The claim

When the ledger says a module is **proved**, the claim is:

> For every input allowed by the preconditions, this implementation satisfies every obligation
> in this specification, according to this version of this checker.

Each qualifier matters.

- *This specification.* If it is wrong, the code is provably wrong. Nothing here checks intent.
- *Every obligation in it.* What the specification leaves open is unconstrained. The readback's
  *permits* section shows what the implementation does there.
- *This checker.* Dafny's verifier and the Z3 solver, or the Lean kernel, are trusted. The
  ledger records the versions.
- *Inputs allowed by the preconditions.* A caller outside the verified code can violate a
  precondition. The boundary where real inputs become the specification's types is not checked.

When the ledger says **tested**, the claim is only that the tests passed on the inputs they
tried.

## What is trusted

| Trusted | Why it is reasonable | What would reduce the trust needed |
|---|---|---|
| The specification | a person read it, with a checked readback | more readers; examples that pin more behaviour |
| Dafny and Z3 | widely used, pinned by version and checksum in CI | re-checking with a second solver version |
| The Lean kernel | small, with independent reimplementations | `lake comparator --paranoid` runs several |
| The `mbp` tool | small, tested against captured real output | reading it: under 3,000 lines of Python |
| CI configuration | protected by CODEOWNERS | branch protection requiring the check |

## What defends against what

Three layers, and it matters which one you are relying on.

**Hooks** act while the agent works. They catch the common, honest mistakes at the moment they
are cheapest to fix: editing the specification to match the code, leaving a `sorry` behind,
calling the work done when it is not. They are a guide. A shell command can always be written
so that a pattern does not match it, and the documentation for Claude Code says the same of its
own Bash rules. Treat hooks as helpful and bypassable.

**CI** acts on the pushed commit. It runs the same checkers from a clean checkout with no cache
and pinned tools, and the Lean judge in a sandbox. Anything the hooks missed is caught here,
provided the specification and the CI configuration are what they should be.

**CODEOWNERS and branch protection** act on who may change the specification and the CI
configuration. This is what makes "the specification is what a person reviewed" true.

If you rely on merge-by-proof to skip code review, you are relying on the second and third
layers. Set them up before you rely on it.

## Ways a result can be wrong, and what catches each

| Failure | Caught by |
|---|---|
| Implementation violates an obligation | the checker |
| Obligation left unimplemented | Dafny (bodyless declaration is an error here); comparator |
| Contract weakened in the implementation | Dafny refinement rules; comparator's statement check |
| Implementation stops refining the specification | the protected examples file fails to resolve |
| `assume`, `sorry` | Dafny warning treated as error; comparator (`sorryAx`); source scan |
| `{:axiom}`, which Dafny accepts silently | `dafny audit`; source scan |
| A new `axiom` in Lean | comparator's permitted-axiom list; source scan |
| A weaker theorem under the same name | comparator's statement check |
| Specification edited to match the code | approval prompt; ledger marks review required; CODEOWNERS |
| Readback no longer describes the specification | the hash stamp in the readback |
| Tests skipped or focused | source scan |
| Change in a file no module covers | ledger marks review required |
| Checker not installed, result "assumed fine" | reported as UNVERIFIED, never as a pass |
| Specification is wrong | nothing mechanical. The readback, and a person |
| Checker has a bug | nothing here. Pin versions; consider a second checker |

`tests/negative/run.py` exercises most of this table against the real tools on every CI run.

## Deciding the merge policy

The ledger reports a verdict. It does not merge anything. A policy that has worked as a
starting point:

- **eligible**: mergeable with a light touch (any single approval, or automatically);
- **review required**: normal review, limited to what the ledger lists;
- **blocked** or **unverified**: not mergeable.

Start with eligible changes still needing one approval. Look at a month of ledgers. If the
eligible ones were all uneventful, loosen it. The point is to spend review attention where a
tool cannot help, not to remove people from the loop on principle.
