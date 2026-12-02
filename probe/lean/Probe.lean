namespace Probe

inductive Status | created | paid | shipped
  deriving DecidableEq, Repr

structure Order where
  status : Status
  total : Nat
  paid : Nat
  deriving DecidableEq, Repr

inductive Action
  | pay (amount : Nat)
  | ship
  deriving DecidableEq, Repr

def Inv (o : Order) : Prop := o.status = Status.shipped → o.paid = o.total

def step (o : Order) (a : Action) : Order :=
  match a with
  | .pay amount => if o.status = .created ∧ amount = o.total then { o with status := .paid, paid := amount } else o
  | .ship => if o.status = .paid ∧ o.paid = o.total then { o with status := .shipped } else o

theorem step_preserves (o : Order) (a : Action) (h : Inv o) : Inv (step o a) := by
  cases a with
  | pay amount =>
    unfold step Inv at *
    split <;> simp_all
  | ship =>
    unfold step Inv at *
    split <;> simp_all

theorem run_preserves (o : Order) (as : List Action) (h : Inv o) : Inv (as.foldl step o) := by
  induction as generalizing o with
  | nil => simpa using h
  | cons a as ih => simpa [List.foldl] using ih (step o a) (step_preserves o a h)

theorem t1 (a b : Nat) : a + b = b + a := by omega
theorem t2 (p : Prop) : p ∨ ¬p := Classical.em p
theorem t3 : (1 : Nat) = 2 := by sorry
example : (step ⟨.created, 5, 0⟩ (.pay 5)).status = .paid := by decide
example : (step ⟨.created, 5, 0⟩ .ship).status = .created := by decide

def sumTo (n : Nat) : Nat := go n 0 0
where
  go (n i acc : Nat) : Nat := if i < n then go n (i + 1) (acc + (i + 1)) else acc
  termination_by n - i

end Probe

#print axioms Probe.step_preserves
#print axioms Probe.run_preserves
#print axioms Probe.t1
#print axioms Probe.t2
#print axioms Probe.t3
