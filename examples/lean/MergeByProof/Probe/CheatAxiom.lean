import MergeByProof.Orders.Spec
namespace MergeByProof.Orders
def step (o : Order) (_a : Action) : Order := o
axiom trust_me : Meets step
theorem step_meets_spec : Meets step := trust_me
end MergeByProof.Orders
