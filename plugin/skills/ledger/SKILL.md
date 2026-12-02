---
name: ledger
description: Produce and interpret the trust ledger for a change: what is proved, what is only tested, what nothing covers, and whether the change may merge without a person reviewing the code. Use before opening or approving a pull request in a merge-by-proof project, when asked "is this safe to merge", "does this need review", "what is actually verified", or when CI reports a ledger verdict.
argument-hint: "[base branch]"
allowed-tools: Bash(mbp *) Bash(git diff *) Bash(git log *) Read Grep Glob
---

# Trust ledger

    mbp ledger

compares the working tree with the configured base branch. Add `--base <branch>` to compare with
another. Base requested for this run, if any: $ARGUMENTS

The ledger answers one question: may this change merge on the strength of its proofs alone?
It answers conservatively, and your job is to report it as it stands.

## The four verdicts

**ELIGIBLE.** Every module verifies, no specification or checking configuration changed, and
every changed file is the implementation of a proved module. The proofs are the review. Say so
plainly, and say what the proofs rest on (the last section of the ledger).

**REVIEW REQUIRED.** Everything verifies, and something is outside what the proofs cover. Each
reason is a thing for a person to look at:

| Reason | What the reviewer should do |
|---|---|
| specification changed | read the diff of the specification, not the code. This is the review |
| readback is stale | have the readback redone, then read the Permits list |
| no proof covers a file | review that file the ordinary way, or ask whether it should be in a module |
| module is tested, not proved | review the change. Tests are evidence, not a guarantee |
| checking configuration changed | check the change does not weaken what is checked |

Most pull requests land here, and that is fine. The gain is that the review is of a few lines
of specification instead of a few hundred lines of code.

**BLOCKED.** Something does not verify. Run the `explain-failure` skill. Do not ask for review.

**UNVERIFIED.** A checker was not available where the ledger ran. This is normal on a laptop
without Dafny or Lean, and it is not a pass. CI is the authority: read its ledger.

## Reporting it

Lead with the verdict in the ledger's own word. Then the reasons, each as something to do.
Then what the result rests on.

Never round up. "All checks pass" is not the same as eligible, and "verified" is false for a
module the ledger marks tested. If the verdict is review-required because of one stray file,
say that. Do not move the file into `review_exempt` to get a better verdict: that is a change
to the checking configuration, and it is the engineer's to make.

## For a reviewer who is new to this

Tell them where to look, in order:

1. The specification diff, if any. Three questions: does it still forbid what it should, does
   it still require progress, and what does it now permit?
2. The readback's Permits section.
3. The "What the result rests on" section: the checker versions, the axioms allowed, anything
   listed as trusted.
4. Files no proof covers.

They do not need to read the implementation of a proved module whose specification did not
change. If that feels wrong to them, the right response is a stronger specification.

## What the ledger cannot tell you

- Whether the specification is what the business wanted.
- Anything about performance, cost, or behaviour outside the modelled state.
- Anything about code that runs but is not in a module: I/O, serialisation, wiring.
- Whether the checker itself is right. Its version is listed so that claim can be audited.
