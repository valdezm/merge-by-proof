// EXAMPLES: binary search. See READBACK.md. Protected, like the specification.

include "Search.impl.dfy"

abstract module SearchRequires {
  import M : SearchSpec

  method Requires_FindsAKeyThatIsPresent()
  {
    var a := new int[4];
    a[0], a[1], a[2], a[3] := 1, 3, 5, 7;
    var i := M.BinarySearch(a, 5);
    assert a[2] == 5;
    assert i == 2;
  }

  method Requires_ReportsAKeyThatIsAbsent()
  {
    var a := new int[4];
    a[0], a[1], a[2], a[3] := 1, 3, 5, 7;
    var i := M.BinarySearch(a, 4);
    assert i < 0;
  }

  method Requires_EmptyArrayHasNoKeys(key: int)
  {
    var a := new int[0];
    var i := M.BinarySearch(a, key);
    assert i < 0;
  }
}

// Only resolves if SearchImpl refines SearchSpec.
module SearchRequiresHoldForImpl refines SearchRequires {
  import M = SearchImpl
}

// The specification does not say WHICH index comes back when the key appears
// more than once. This implementation returns the one it lands on first.
module SearchPermits {
  import M = SearchImpl

  method Permits_AnyMatchingIndexForDuplicates()
  {
    var a := new int[3];
    a[0], a[1], a[2] := 5, 5, 5;
    var i := M.BinarySearch(a, 5);
    assert a[0] == 5;
    assert 0 <= i < 3;
  }
}
