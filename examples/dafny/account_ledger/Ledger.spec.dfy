// SPECIFICATION: account ledger.
//
// Imperative code this time: an array of balances that is modified in place.
// Each method contract below is a Hoare triple:
//
//     { requires ... }   method body   { ensures ... }
//
// The caller must establish the precondition. The implementation must establish
// the postcondition. `modifies` lists what the body is allowed to change, and
// `old(e)` means "the value of e when the method was called".

abstract module LedgerSpec {

  // The money in the ledger. This definition is what "conserved" means.
  ghost function Sum(s: seq<int>): int {
    if |s| == 0 then 0 else Sum(s[..|s| - 1]) + s[|s| - 1]
  }

  ghost predicate NonNegative(s: seq<int>) {
    forall i :: 0 <= i < |s| ==> s[i] >= 0
  }

  // Move `amount` from one account to another.
  // The caller promises the accounts exist, differ, and that the funds are there.
  method Transfer(balances: array<int>, from: nat, to: nat, amount: nat)
    requires from < balances.Length && to < balances.Length && from != to
    requires NonNegative(balances[..])
    requires amount <= balances[from]
    modifies balances
    // Money is neither created nor destroyed.
    ensures Sum(balances[..]) == old(Sum(balances[..]))
    // Nobody goes overdrawn.
    ensures NonNegative(balances[..])
    // Exactly `amount` moved, between exactly these two accounts.
    ensures balances[from] == old(balances[from]) - amount
    ensures balances[to] == old(balances[to]) + amount
    ensures forall i :: 0 <= i < balances.Length && i != from && i != to ==> balances[i] == old(balances[i])

  // The same operation without the "funds are there" precondition: the method
  // checks, and reports whether it moved anything.
  method TryTransfer(balances: array<int>, from: nat, to: nat, amount: nat) returns (ok: bool)
    requires from < balances.Length && to < balances.Length && from != to
    requires NonNegative(balances[..])
    modifies balances
    ensures ok <==> old(balances[from]) >= amount
    ensures !ok ==> balances[..] == old(balances[..])
    ensures ok ==> balances[from] == old(balances[from]) - amount
    ensures ok ==> balances[to] == old(balances[to]) + amount
    ensures Sum(balances[..]) == old(Sum(balances[..]))
    ensures NonNegative(balances[..])

  // Add up every account. The implementation needs a loop, and the loop needs an invariant.
  method Total(balances: array<int>) returns (t: int)
    ensures t == Sum(balances[..])
}
