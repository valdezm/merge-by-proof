// SOLUTION to ../ex3_index_of.dfy. Try the exercise before reading this.

method IndexOf(a: array<int>, key: int) returns (index: int)
  ensures index == -1 ==> forall k :: 0 <= k < a.Length ==> a[k] != key
  ensures index != -1 ==> 0 <= index < a.Length && a[index] == key
{
  var i := 0;
  while i < a.Length
    invariant 0 <= i <= a.Length
    invariant forall k :: 0 <= k < i ==> a[k] != key
  {
    if a[i] == key {
      return i;
    }
    i := i + 1;
  }
  return -1;
}
