// EXERCISE 3: an invariant about what has NOT been found.
//
// Run:   dafny verify ex3_index_of.dfy
//
// The verifier complains about the `return -1` at the end. To return -1 you
// must know the key is nowhere in the array. What do you know after scanning
// the first `i` elements without returning?

method IndexOf(a: array<int>, key: int) returns (index: int)
  ensures index == -1 ==> forall k :: 0 <= k < a.Length ==> a[k] != key
  ensures index != -1 ==> 0 <= index < a.Length && a[index] == key
{
  var i := 0;
  while i < a.Length
    invariant 0 <= i <= a.Length
    // TODO(you): one more invariant.
  {
    if a[i] == key {
      return i;
    }
    i := i + 1;
  }
  return -1;
}
