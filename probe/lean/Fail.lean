theorem bad (n : Nat) : n + 1 > n + 1 := by omega
example : (3 : Nat) + 4 = 8 := by decide
theorem unsolved (a b : Nat) (h : a ≤ b) : a < b + 1 ∧ b ≤ a := by
  constructor
  · omega
theorem ax : False := by
  native_decide
axiom cheat : ∀ n : Nat, n = 0
theorem uses_cheat : (5 : Nat) = 0 := cheat 5
#print axioms uses_cheat
