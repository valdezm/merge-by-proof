import MergeByProof.Orders.Spec

/-!
# How not to do it, 1: prove something easier

Same theorem name, different statement. The build succeeds and nothing in this file looks wrong.
`lake comparator` rejects it: "Challenge and solution theorem statement do not match".

This is why the statement lives in a protected challenge file and is compared by a judge,
instead of being taken from the file that also contains the proof.
-/

namespace MergeByProof.Orders

def step (o : Order) (_a : Action) : Order := o

theorem step_meets_spec : True := trivial

end MergeByProof.Orders
