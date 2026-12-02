# Readback: account ledger (Lean)

spec-sha256: `8b65c3385aba20ee16f1f9c06b864e4d2a15cf03dee09a2994cc74e83aa8abb2`

What `Spec.lean` says, in plain language. Every claim names what checks it.

`lake comparator` checks that `Solution.lean` proves `transfer_meets_spec` and
`totalLoop_correct` exactly as stated in `Challenge.lean`.

Unlike the Dafny ledger, this one is a pure function on a list and has no preconditions: an
impossible transfer is defined to change nothing.

## Requires

- A transfer that can go ahead takes exactly the amount from the source and gives exactly the
  amount to the destination: moving 30 from `[100, 50, 0]` account 0 to account 2 gives
  `[70, 50, 30]`. Checked by `transfer_meets_spec` and
  `requires_transfer_moves_exactly_the_amount`.
- An account can be emptied exactly. Checked by `requires_exact_balance_can_be_moved`.
- The total is the same before and after every transfer, possible or not.
  Checked by `transfer_meets_spec`, whose statement is `Meets`.
- The loop that sums the ledger agrees with the definition of `total` on every ledger.
  Checked by `totalLoop_correct`, with a sample in `loop_matches_definition`.

## Forbids

- An overdraft. It changes nothing. Checked by `forbids_overdraft`.
- A transfer to or from an account that does not exist. Checked by `forbids_inventing_an_account`.
- A transfer from an account to itself. Checked by `forbids_self_transfer`.
- Touching any account other than the two named. Checked by `transfer_meets_spec`.
- Adding or removing accounts. Checked by `transfer_meets_spec`.

## Permits

Nothing about the result is left open: `CanTransfer` decides whether a transfer goes ahead, and
`Meets` fixes the outcome either way.

## Open questions

- An impossible transfer fails silently. A caller cannot tell a refused transfer from a
  transfer of zero. Should the function report which happened?
- Balances are natural numbers with no upper bound. Overflow is outside this specification.
