// Probe 5: failing postcondition, failing loop invariant, failing precondition, failing assert.
method Abs(x: int) returns (y: int)
  ensures y >= 0
{
  if x < -1 { y := -x; } else { y := x; }
}

method SumTo(n: nat) returns (s: nat)
  ensures s == n * (n + 1) / 2
{
  s := 0;
  var i := 0;
  while i < n
    invariant i <= n
  {
    i := i + 1;
    s := s + i;
  }
}

method CountDown(n: nat) returns (r: int)
  ensures r == 0
{
  r := n;
  while r > 0
    invariant r >= 1
  {
    r := r - 1;
  }
}

method Div(a: int, b: int) returns (q: int)
  requires b != 0
{ q := a / b; }

method Caller(a: int, b: int) returns (q: int)
{ q := Div(a, b); }

method Asserts(x: int)
{ assert x * x > 0; }
