import MergeByProof.Ledger.Solution

/-!
# Examples: account ledger

Concrete cases the readback cites, checked by evaluating the implementation.

Protected, like the specification.
-/

namespace MergeByProof.Ledger.Examples

/-- Moving 30 from account 0 to account 2. -/
theorem requires_transfer_moves_exactly_the_amount :
    transfer [100, 50, 0] 0 2 30 = [70, 50, 30] := by decide

/-- An account can be emptied. -/
theorem requires_exact_balance_can_be_moved :
    transfer [10, 0] 0 1 10 = [0, 10] := by decide

/-- An overdraft changes nothing. -/
theorem forbids_overdraft : transfer [10, 0] 0 1 25 = [10, 0] := by decide

/-- A transfer to an account that does not exist changes nothing. -/
theorem forbids_inventing_an_account : transfer [10] 0 5 5 = [10] := by decide

/-- A transfer from an account to itself changes nothing. -/
theorem forbids_self_transfer : transfer [10, 0] 0 0 5 = [10, 0] := by decide

/-- The loop and the definition agree on a sample. `totalLoop_correct` proves it for every
ledger. -/
theorem loop_matches_definition : totalLoop [100, 50, 0] = 150 := by decide

end MergeByProof.Ledger.Examples
