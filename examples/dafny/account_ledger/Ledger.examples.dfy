// EXAMPLES: account ledger. See READBACK.md. Protected, like the specification.

include "Ledger.impl.dfy"

// Hold for every implementation that meets the specification.
abstract module LedgerRequires {
  import M : LedgerSpec

  method Requires_TransferMovesExactlyTheAmount()
  {
    var b := new int[3];
    b[0], b[1], b[2] := 100, 50, 0;
    M.Transfer(b, 0, 2, 30);
    assert b[0] == 70 && b[1] == 50 && b[2] == 30;
  }

  method Requires_MoneyIsConserved(b: array<int>, from: nat, to: nat, amount: nat)
    requires from < b.Length && to < b.Length && from != to
    requires M.NonNegative(b[..])
    modifies b
  {
    var before := M.Total(b);
    var ok := M.TryTransfer(b, from, to, amount);
    var after := M.Total(b);
    assert after == before;
  }

  method Forbids_Overdraft()
  {
    var b := new int[2];
    b[0], b[1] := 10, 0;
    var ok := M.TryTransfer(b, 0, 1, 25);
    assert !ok;
    assert b[..] == [10, 0];
  }

  method Requires_ExactBalanceCanBeMoved()
  {
    var b := new int[2];
    b[0], b[1] := 10, 0;
    var ok := M.TryTransfer(b, 0, 1, 10);
    assert ok && b[0] == 0 && b[1] == 10;
  }
}

// Only resolves if LedgerImpl refines LedgerSpec.
module LedgerRequiresHoldForImpl refines LedgerRequires {
  import M = LedgerImpl
}
