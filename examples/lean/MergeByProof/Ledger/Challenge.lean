import MergeByProof.Ledger.Spec

/-!
# Challenge: account ledger

The statements to be proved, with holes. Protected, like the specification.
-/

namespace MergeByProof.Ledger

/-- Hole: move `amount` from `src` to `dst`. -/
def transfer (l : Ledger) (src dst amount : Nat) : Ledger := sorry

/-- Hole: the proof that `transfer` meets the specification. -/
theorem transfer_meets_spec : Meets transfer := sorry

/-- Hole: sum the ledger with an accumulator loop. -/
def totalLoop (l : Ledger) : Nat := sorry

/-- Hole: the proof that the loop computes the total. -/
theorem totalLoop_correct : TotalLoopCorrect totalLoop := sorry

end MergeByProof.Ledger
