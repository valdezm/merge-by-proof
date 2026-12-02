import MergeByProof.Ledger.Spec

/-!
# Solution: account ledger

`transfer` is a debit followed by a credit. Most of this file is the handful of small facts about
`debit` and `credit` that the specification never mentions and the proof cannot do without.
-/

namespace MergeByProof.Ledger

/-- Add `amount` to account `i`. -/
def credit : Ledger → Nat → Nat → Ledger
  | [], _, _ => []
  | b :: rest, 0, amount => (b + amount) :: rest
  | b :: rest, i + 1, amount => b :: credit rest i amount

/-- Take `amount` from account `i`. -/
def debit : Ledger → Nat → Nat → Ledger
  | [], _, _ => []
  | b :: rest, 0, amount => (b - amount) :: rest
  | b :: rest, i + 1, amount => b :: debit rest i amount

def transfer (l : Ledger) (src dst amount : Nat) : Ledger :=
  if src < l.length ∧ dst < l.length ∧ src ≠ dst ∧ amount ≤ balance l src then
    credit (debit l src amount) dst amount
  else
    l

/-! ## Facts about `credit` -/

theorem length_credit (l : Ledger) (i amount : Nat) : (credit l i amount).length = l.length := by
  induction l generalizing i with
  | nil => rfl
  | cons b rest ih =>
    cases i with
    | zero => rfl
    | succ i =>
      show (credit rest i amount).length + 1 = rest.length + 1
      rw [ih i]

theorem total_credit (l : Ledger) (i amount : Nat) (h : i < l.length) :
    total (credit l i amount) = total l + amount := by
  induction l generalizing i with
  | nil => exact absurd h (Nat.not_lt_zero i)
  | cons b rest ih =>
    cases i with
    | zero =>
      show b + amount + total rest = b + total rest + amount
      omega
    | succ i =>
      have step := ih i (Nat.lt_of_succ_lt_succ h)
      show b + total (credit rest i amount) = b + total rest + amount
      omega

theorem balance_credit_same (l : Ledger) (i amount : Nat) (h : i < l.length) :
    balance (credit l i amount) i = balance l i + amount := by
  induction l generalizing i with
  | nil => exact absurd h (Nat.not_lt_zero i)
  | cons b rest ih =>
    cases i with
    | zero => rfl
    | succ i => exact ih i (Nat.lt_of_succ_lt_succ h)

theorem balance_credit_other (l : Ledger) (i j amount : Nat) (h : j ≠ i) :
    balance (credit l i amount) j = balance l j := by
  induction l generalizing i j with
  | nil => rfl
  | cons b rest ih =>
    cases i with
    | zero =>
      cases j with
      | zero => exact absurd rfl h
      | succ j => rfl
    | succ i =>
      cases j with
      | zero => rfl
      | succ j => exact ih i j (by omega)

/-! ## Facts about `debit` -/

theorem length_debit (l : Ledger) (i amount : Nat) : (debit l i amount).length = l.length := by
  induction l generalizing i with
  | nil => rfl
  | cons b rest ih =>
    cases i with
    | zero => rfl
    | succ i =>
      show (debit rest i amount).length + 1 = rest.length + 1
      rw [ih i]

theorem total_debit (l : Ledger) (i amount : Nat) (h : amount ≤ balance l i) :
    total (debit l i amount) + amount = total l := by
  induction l generalizing i with
  | nil =>
    have h0 : amount ≤ 0 := h
    show 0 + amount = 0
    omega
  | cons b rest ih =>
    cases i with
    | zero =>
      have hb : amount ≤ b := h
      show b - amount + total rest + amount = b + total rest
      omega
    | succ i =>
      have step := ih i h
      show b + total (debit rest i amount) + amount = b + total rest
      omega

theorem balance_debit_same (l : Ledger) (i amount : Nat) :
    balance (debit l i amount) i = balance l i - amount := by
  induction l generalizing i with
  | nil =>
    show 0 = 0 - amount
    omega
  | cons b rest ih =>
    cases i with
    | zero => rfl
    | succ i => exact ih i

theorem balance_debit_other (l : Ledger) (i j amount : Nat) (h : j ≠ i) :
    balance (debit l i amount) j = balance l j := by
  induction l generalizing i j with
  | nil => rfl
  | cons b rest ih =>
    cases i with
    | zero =>
      cases j with
      | zero => exact absurd rfl h
      | succ j => rfl
    | succ i =>
      cases j with
      | zero => rfl
      | succ j => exact ih i j (by omega)

/-! ## `transfer` meets the specification -/

theorem transfer_of_can {l : Ledger} {src dst amount : Nat} (h : CanTransfer l src dst amount) :
    transfer l src dst amount = credit (debit l src amount) dst amount := by
  unfold transfer
  split
  next => rfl
  next hc => exact absurd h hc

theorem transfer_of_cannot {l : Ledger} {src dst amount : Nat}
    (h : ¬ CanTransfer l src dst amount) : transfer l src dst amount = l := by
  unfold transfer
  split
  next hc => exact absurd hc h
  next => rfl

theorem transfer_meets_spec : Meets transfer where
  conserves := by
    intro l src dst amount
    by_cases h : CanTransfer l src dst amount
    · have hdst : dst < (debit l src amount).length := by
        rw [length_debit]
        exact h.2.1
      have debited := total_debit l src amount h.2.2.2
      have credited := total_credit (debit l src amount) dst amount hdst
      rw [transfer_of_can h]
      omega
    · rw [transfer_of_cannot h]
  same_accounts := by
    intro l src dst amount
    by_cases h : CanTransfer l src dst amount
    · rw [transfer_of_can h, length_credit, length_debit]
    · rw [transfer_of_cannot h]
  debits_source := by
    intro l src dst amount h
    rw [transfer_of_can h, balance_credit_other _ _ _ _ h.2.2.1, balance_debit_same]
  credits_destination := by
    intro l src dst amount h
    have hdst : dst < (debit l src amount).length := by
      rw [length_debit]
      exact h.2.1
    rw [transfer_of_can h, balance_credit_same _ _ _ hdst,
      balance_debit_other _ _ _ _ (Ne.symm h.2.2.1)]
  others_untouched := by
    intro l src dst amount i hsrc hdst
    by_cases h : CanTransfer l src dst amount
    · rw [transfer_of_can h, balance_credit_other _ _ _ _ hdst,
        balance_debit_other _ _ _ _ hsrc]
    · rw [transfer_of_cannot h]
  rejects_invalid := by
    intro l src dst amount h
    exact transfer_of_cannot h

/-! ## The loop

`go` is a loop with an accumulator. Its invariant is the statement of `go_spec`: at every point,
the accumulator plus the total of what is left equals the answer.

Proving `totalLoop l = total l` directly by induction gets stuck, because the induction hypothesis
only talks about an accumulator of `0` and the loop immediately changes it. The invariant is the
generalisation over every accumulator that makes the induction go through. Finding that
generalisation is the same skill as finding a loop invariant in the Dafny examples. -/

def totalLoop.go : Ledger → Nat → Nat
  | [], acc => acc
  | b :: rest, acc => totalLoop.go rest (acc + b)

def totalLoop (l : Ledger) : Nat :=
  totalLoop.go l 0

theorem totalLoop.go_spec (l : Ledger) (acc : Nat) : totalLoop.go l acc = acc + total l := by
  induction l generalizing acc with
  | nil => rfl
  | cons b rest ih =>
    show totalLoop.go rest (acc + b) = acc + (b + total rest)
    rw [ih (acc + b)]
    omega

theorem totalLoop_correct : TotalLoopCorrect totalLoop := by
  intro l
  show totalLoop.go l 0 = total l
  rw [totalLoop.go_spec]
  omega

end MergeByProof.Ledger
