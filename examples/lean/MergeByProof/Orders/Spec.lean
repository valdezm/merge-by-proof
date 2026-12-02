import MergeByProof.Model

/-!
# Specification: order lifecycle

The part a human reviews. It defines the data, the invariant, and `Meets`: the list of things any
transition function must satisfy to count as an implementation.

The same specification is written in Dafny in `examples/dafny/order_lifecycle` and checked by
property tests in `examples/property/order-reducer`.
-/

namespace MergeByProof.Orders

inductive Status
  | created | paid | shipped | delivered | cancelled | refunded
  deriving DecidableEq, Repr

structure Order where
  status : Status
  total : Nat
  paid : Nat
  refunded : Nat
  deriving DecidableEq, Repr

inductive Action
  | pay (amount : Nat)
  | ship
  | deliver
  | cancel
  | refund (amount : Nat)
  deriving DecidableEq, Repr

/-- A new order for `total`. -/
def Order.new (total : Nat) : Order :=
  { status := .created, total := total, paid := 0, refunded := 0 }

/-- The edges of the state machine. Any status change not listed here is forbidden.

```
created --pay-----> paid --ship--> shipped --deliver--> delivered
   |                  |
   +--cancel--> cancelled
                      +--refund--> refunded
```
-/
def Edge : Status → Action → Status → Prop
  | .created, .pay _, .paid => True
  | .created, .cancel, .cancelled => True
  | .paid, .ship, .shipped => True
  | .paid, .refund _, .refunded => True
  | .shipped, .deliver, .delivered => True
  | _, _, _ => False

/-- The legal states. Amounts are arbitrary numbers, so this is a formula, not a list. -/
def Inv (o : Order) : Prop :=
  -- Money is never created.
  o.paid ≤ o.total ∧ o.refunded ≤ o.paid ∧
  -- Nothing has been collected on a new or cancelled order.
  ((o.status = .created ∨ o.status = .cancelled) → o.paid = 0) ∧
  -- Goods only move on an order that is paid in full and not refunded.
  ((o.status = .paid ∨ o.status = .shipped ∨ o.status = .delivered) →
    o.paid = o.total ∧ o.refunded = 0) ∧
  -- A refund returns everything that was paid.
  (o.status = .refunded → o.paid = o.total ∧ o.refunded = o.paid)

/-- What a transition function has to satisfy. Each field is one obligation. -/
structure Meets (step : Order → Action → Order) : Prop where
  /-- Safety: `{Inv} step a {Inv}`. -/
  preserves_inv : ∀ o a, Inv o → Inv (step o a)
  /-- Safety: the price is fixed when the order is created. -/
  total_fixed : ∀ o a, (step o a).total = o.total
  /-- Safety: a step does nothing, or follows one edge of the state machine. -/
  follows_edges : ∀ o a, step o a = o ∨ Edge o.status a (step o a).status
  /-- Progress: paying the full price marks a new order paid. The progress obligations rule out
  the implementation that ignores every action, which would satisfy all of the above. -/
  pay_in_full : ∀ o, o.status = .created → (step o (.pay o.total)).status = .paid
  /-- Progress: a new order can be cancelled. -/
  cancel_new : ∀ o, o.status = .created → (step o .cancel).status = .cancelled
  /-- Progress: a paid order can be shipped. -/
  ship_paid : ∀ o, o.status = .paid → (step o .ship).status = .shipped
  /-- Progress: a paid order can be refunded in full. -/
  refund_in_full : ∀ o, o.status = .paid → (step o (.refund o.paid)).status = .refunded
  /-- Progress: a shipped order can be delivered. -/
  deliver_shipped : ∀ o, o.status = .shipped → (step o .deliver).status = .delivered

/-! ## Consequences

Proved once, from `Meets` alone. They hold for every implementation. -/

/-- The order lifecycle as a machine in the sense of `MergeByProof.Model`. -/
def machine (step : Order → Action → Order) (total : Nat) : Machine Order Action :=
  { init := Order.new total, step := step }

theorem new_legal (total : Nat) : Inv (Order.new total) := by
  simp [Inv, Order.new]

/-- Whatever actions arrive, in whatever order, the order stays legal. -/
theorem legal_along_any_trace {step : Order → Action → Order} (h : Meets step)
    (total : Nat) (actions : List Action) :
    Inv ((machine step total).run (Order.new total) actions) :=
  Machine.invariant_run (m := machine step total) (Inv := Inv)
    (fun a o ho => h.preserves_inv o a ho) (Order.new total) (new_legal total) actions

/-- Pay in full, ship, deliver: every implementation must carry a new order through to
delivered. -/
theorem happy_path {step : Order → Action → Order} (h : Meets step) (total : Nat) :
    (step (step (step (Order.new total) (.pay total)) .ship) .deliver).status = .delivered := by
  have paid : (step (Order.new total) (.pay total)).status = .paid :=
    h.pay_in_full (Order.new total) rfl
  have shipped := h.ship_paid _ paid
  exact h.deliver_shipped _ shipped

/-- An order that has been shipped or delivered was paid in full and not refunded. -/
theorem shipped_implies_paid {o : Order} (h : Inv o)
    (hs : o.status = .shipped ∨ o.status = .delivered) : o.paid = o.total ∧ o.refunded = 0 := by
  obtain ⟨_, _, _, h4, _⟩ := h
  exact h4 (hs.elim (fun h => Or.inr (Or.inl h)) (fun h => Or.inr (Or.inr h)))

end MergeByProof.Orders
