// SPECIFICATION: binary search.
//
// The classic loop-invariant example. The contract says nothing about how the
// search is done: a linear scan would satisfy it too.

abstract module SearchSpec {

  ghost predicate Sorted(a: array<int>)
    reads a
  {
    forall i, j :: 0 <= i < j < a.Length ==> a[i] <= a[j]
  }

  // Returns the position of `key`, or -1 if it is not there.
  method BinarySearch(a: array<int>, key: int) returns (index: int)
    requires Sorted(a)
    ensures index >= 0 ==> index < a.Length && a[index] == key
    ensures index < 0 ==> forall k :: 0 <= k < a.Length ==> a[k] != key
}
