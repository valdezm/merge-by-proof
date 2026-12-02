import MergeByProof.Orders.Spec

/-!
# Challenge: order lifecycle

The statement to be proved, with holes. `lake comparator` checks that
`MergeByProof.Orders.Solution` fills the definition hole `step` and proves `step_meets_spec` with
exactly the statement below, using only the permitted axioms.

Protected, like the specification. The `sorry`s here are the holes, not proofs.
-/

namespace MergeByProof.Orders

/-- Hole: the transition function. A reducer: `(state, action) ↦ state`. -/
def step (o : Order) (a : Action) : Order := sorry

/-- Hole: the proof that `step` meets the specification. -/
theorem step_meets_spec : Meets step := sorry

end MergeByProof.Orders
