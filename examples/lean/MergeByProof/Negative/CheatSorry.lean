import MergeByProof.Orders.Spec

/-!
# How not to do it, 3: leave the proof out

The right statement with `sorry` for a proof. The build succeeds with a warning that is easy to
miss in a long log. `lake comparator` rejects it: "Illegal axiom detected: 'sorryAx'".
-/

namespace MergeByProof.Orders

def step (o : Order) (_a : Action) : Order := o

theorem step_meets_spec : Meets step := sorry

end MergeByProof.Orders
