/-!
# Specification: account ledger

Balances are a list of natural numbers indexed by account. The specification defines what the
total is and what a transfer must do. It does not say how.
-/

namespace MergeByProof.Ledger

/-- Balances, by account index. -/
abbrev Ledger := List Nat

/-- The money in the ledger. This definition is what "conserved" means. -/
def total : Ledger → Nat
  | [] => 0
  | b :: rest => b + total rest

/-- Balance of account `i`. An account that does not exist holds nothing. -/
def balance : Ledger → Nat → Nat
  | [], _ => 0
  | b :: _, 0 => b
  | _ :: rest, i + 1 => balance rest i

/-- A transfer can go ahead when both accounts exist, they differ, and the funds are there. -/
def CanTransfer (l : Ledger) (src dst amount : Nat) : Prop :=
  src < l.length ∧ dst < l.length ∧ src ≠ dst ∧ amount ≤ balance l src

/-- What a transfer function has to satisfy. -/
structure Meets (transfer : Ledger → Nat → Nat → Nat → Ledger) : Prop where
  /-- Money is neither created nor destroyed, whether or not the transfer goes ahead. -/
  conserves : ∀ l src dst amount, total (transfer l src dst amount) = total l
  /-- No account appears or disappears. -/
  same_accounts : ∀ l src dst amount, (transfer l src dst amount).length = l.length
  /-- A transfer that can go ahead takes exactly `amount` from the source. -/
  debits_source : ∀ l src dst amount, CanTransfer l src dst amount →
    balance (transfer l src dst amount) src = balance l src - amount
  /-- A transfer that can go ahead gives exactly `amount` to the destination. -/
  credits_destination : ∀ l src dst amount, CanTransfer l src dst amount →
    balance (transfer l src dst amount) dst = balance l dst + amount
  /-- Accounts not involved are not touched. -/
  others_untouched : ∀ l src dst amount i, i ≠ src → i ≠ dst →
    balance (transfer l src dst amount) i = balance l i
  /-- A transfer that cannot go ahead changes nothing. -/
  rejects_invalid : ∀ l src dst amount, ¬ CanTransfer l src dst amount →
    transfer l src dst amount = l

/-- What a "sum the ledger with a loop" function has to satisfy. -/
def TotalLoopCorrect (totalLoop : Ledger → Nat) : Prop :=
  ∀ l, totalLoop l = total l

end MergeByProof.Ledger
