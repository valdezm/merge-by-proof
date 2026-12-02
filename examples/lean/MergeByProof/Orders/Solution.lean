import MergeByProof.Orders.Spec

/-!
# Solution: order lifecycle

The transition function and the proof that it meets `Spec.lean`.
-/

namespace MergeByProof.Orders

def step (o : Order) (a : Action) : Order :=
  match o.status, a with
  | .created, .pay amount =>
    if amount = o.total then { o with status := .paid, paid := amount } else o
  | .created, .cancel => { o with status := .cancelled }
  | .paid, .ship => { o with status := .shipped }
  | .paid, .refund amount =>
    if amount = o.paid then { o with status := .refunded, refunded := amount } else o
  | .shipped, .deliver => { o with status := .delivered }
  | _, _ => o

theorem step_preserves_inv (o : Order) (a : Action) (h : Inv o) : Inv (step o a) := by
  obtain ⟨status, total, paid, refunded⟩ := o
  cases status <;> cases a <;> simp_all [step, Inv] <;> (try split) <;> (try simp_all) <;> omega

theorem step_total_fixed (o : Order) (a : Action) : (step o a).total = o.total := by
  unfold step
  split <;> (try split) <;> rfl

theorem step_follows_edges (o : Order) (a : Action) :
    step o a = o ∨ Edge o.status a (step o a).status := by
  obtain ⟨status, total, paid, refunded⟩ := o
  cases status <;> cases a <;> simp [step, Edge] <;> (try split) <;> simp_all [Edge]

theorem step_meets_spec : Meets step where
  preserves_inv := step_preserves_inv
  total_fixed := step_total_fixed
  follows_edges := step_follows_edges
  pay_in_full := by intro o h; simp [step, h]
  cancel_new := by intro o h; simp [step, h]
  ship_paid := by intro o h; simp [step, h]
  refund_in_full := by intro o h; simp [step, h]
  deliver_shipped := by intro o h; simp [step, h]

end MergeByProof.Orders
