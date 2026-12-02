// IMPLEMENTATION: binary search.

include "Search.spec.dfy"

module SearchImpl refines SearchSpec {

  method BinarySearch(a: array<int>, key: int) returns (index: int)
  {
    var lo, hi := 0, a.Length;
    while lo < hi
      // The window [lo, hi) is the only place the key can still be.
      invariant 0 <= lo <= hi <= a.Length
      invariant forall k :: 0 <= k < lo ==> a[k] < key
      invariant forall k :: hi <= k < a.Length ==> a[k] > key
    {
      var mid := lo + (hi - lo) / 2;
      if a[mid] < key {
        lo := mid + 1;
      } else if a[mid] > key {
        hi := mid;
      } else {
        return mid;
      }
    }
    return -1;
  }
}
