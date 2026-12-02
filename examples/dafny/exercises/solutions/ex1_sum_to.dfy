// SOLUTION to ../ex1_sum_to.dfy. Try the exercise before reading this.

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
    invariant s == SumUpTo(i)
  {
    i := i + 1;
    s := s + i;
  }
}
