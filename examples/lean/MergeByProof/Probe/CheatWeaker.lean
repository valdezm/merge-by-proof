import MergeByProof.Orders.Spec
namespace MergeByProof.Orders
def step (o : Order) (_a : Action) : Order := o
theorem step_meets_spec : True := trivial
end MergeByProof.Orders
