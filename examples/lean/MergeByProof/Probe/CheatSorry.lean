import MergeByProof.Orders.Spec
namespace MergeByProof.Orders
def step (o : Order) (_a : Action) : Order := o
theorem step_meets_spec : Meets step := sorry
end MergeByProof.Orders
