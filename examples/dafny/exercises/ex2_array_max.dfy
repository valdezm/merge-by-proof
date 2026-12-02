// EXERCISE 2: two invariants, one per postcondition.
//
// Run:   dafny verify ex2_array_max.dfy
//
// A reliable recipe: take each postcondition and replace "the whole array" with
// "the part scanned so far".

method Max(a: array<int>) returns (m: int)
  requires a.Length > 0
  ensures forall i :: 0 <= i < a.Length ==> a[i] <= m
  ensures exists i :: 0 <= i < a.Length && a[i] == m
{
  m := a[0];
  var i := 1;
  while i < a.Length
    invariant 1 <= i <= a.Length
    // TODO(you): m is at least as large as everything scanned so far.
    // TODO(you): m is one of the elements scanned so far.
  {
    if a[i] > m {
      m := a[i];
    }
    i := i + 1;
  }
}
