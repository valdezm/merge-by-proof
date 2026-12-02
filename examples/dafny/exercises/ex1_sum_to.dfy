// EXERCISE 1: your first loop invariant.
//
// Run:   dafny verify ex1_sum_to.dfy
// It fails. The body is correct, but the verifier cannot see why: it knows
// nothing about a loop except its invariants. Add the one that is missing.
//
// Question to ask yourself: after the loop has run `i` times, what is `s`?

ghost function SumUpTo(n: nat): nat {
  if n == 0 then 0 else n + SumUpTo(n - 1)
}

method SumTo(n: nat) returns (s: nat)
  ensures s == SumUpTo(n)
{
  s := 0;
  var i := 0;
  while i < n
    invariant i <= n
    // TODO(you): one more invariant.
  {
    i := i + 1;
    s := s + i;
  }
}
