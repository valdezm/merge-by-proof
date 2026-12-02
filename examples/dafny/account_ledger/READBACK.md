# Readback: account ledger (Dafny)

spec-sha256: `1306b013aaf6ff71c3dfd02c14cbea7c7f5ed5df01306f9aa560c45944411098`

What `Ledger.spec.dfy` says, in plain language. Every claim names what checks it.

## Requires

- A transfer moves exactly the amount, from exactly the source to exactly the destination, and
  touches no other account: moving 30 from an account holding 100 leaves 70 and adds 30.
  Checked by `Requires_TransferMovesExactlyTheAmount`.
- The total across all accounts is the same before and after, whether or not the transfer
  went ahead. Checked by `Requires_MoneyIsConserved`.
- An account can be emptied exactly. Checked by `Requires_ExactBalanceCanBeMoved`.
- `Total` returns the sum of every balance. Checked by `Total`.

## Forbids

- An overdraft. `TryTransfer` refuses and changes nothing. Checked by `Forbids_Overdraft`.
- A negative balance after any transfer. Checked by `Transfer` and `TryTransfer`, whose
  contracts end with `NonNegative`.

## Required of the caller

These are preconditions. The verifier rejects any call that does not establish them, so the
implementation never has to handle them.

- Both accounts exist and are different accounts.
- No balance is negative to begin with.
- For `Transfer` only: the source holds at least the amount. Use `TryTransfer` when that is
  not known in advance.

## Permits

Nothing about the result is left open. Given legal inputs, the specification determines every
balance afterwards.

## Open questions

- A transfer from an account to itself is ruled out by a precondition. Should it be allowed and
  do nothing?
- Balances are unbounded integers. Real storage has a maximum. Overflow is outside this
  specification.
- Nothing here is concurrent. Two transfers at once are outside this specification.
