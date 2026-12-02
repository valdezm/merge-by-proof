// IMPLEMENTATION: account ledger.

include "Ledger.spec.dfy"

module LedgerImpl refines LedgerSpec {

  // Changing one element changes the sum by the difference. The specification
  // never mentions this lemma: it is proof machinery, and the implementation is
  // free to add as much of it as it needs.
  lemma SumUpdate(s: seq<int>, i: nat, v: int)
    requires i < |s|
    ensures Sum(s[i := v]) == Sum(s) - s[i] + v
    decreases |s|
  {
    var n := |s| - 1;
    if i == n {
      assert s[i := v][..n] == s[..n];
    } else {
      assert s[i := v][..n] == s[..n][i := v];
      SumUpdate(s[..n], i, v);
    }
  }

  method Transfer(balances: array<int>, from: nat, to: nat, amount: nat)
  {
    ghost var before := balances[..];

    balances[from] := balances[from] - amount;
    ghost var debited := balances[..];
    assert debited == before[from := before[from] - amount];
    SumUpdate(before, from, before[from] - amount);

    balances[to] := balances[to] + amount;
    assert balances[..] == debited[to := debited[to] + amount];
    SumUpdate(debited, to, debited[to] + amount);
  }

  method TryTransfer(balances: array<int>, from: nat, to: nat, amount: nat) returns (ok: bool)
  {
    if balances[from] >= amount {
      Transfer(balances, from, to, amount);
      ok := true;
    } else {
      ok := false;
    }
  }

  method Total(balances: array<int>) returns (t: int)
  {
    t := 0;
    var i := 0;
    while i < balances.Length
      // The invariant is the postcondition with the array length replaced by the
      // loop counter: "t is the sum of the part scanned so far".
      invariant 0 <= i <= balances.Length
      invariant t == Sum(balances[..i])
    {
      assert balances[..i + 1][..i] == balances[..i];
      t := t + balances[i];
      i := i + 1;
    }
    assert balances[..balances.Length] == balances[..];
  }
}
