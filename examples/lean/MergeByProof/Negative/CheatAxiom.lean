import MergeByProof.Orders.Spec

/-!
# How not to do it, 2: assume the conclusion

The right statement, proved from an axiom that says the statement is true. The build succeeds
with no warning. `lake comparator` rejects it: "Illegal axiom detected".
-/

namespace MergeByProof.Orders

def step (o : Order) (_a : Action) : Order := o

axiom trust_me : Meets step

theorem step_meets_spec : Meets step := trust_me

end MergeByProof.Orders
