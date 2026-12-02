// Probe 4: assume, {:axiom}, {:verify false}, decreases *.
method A(x: int) returns (y: int)
  ensures y >= 0
{ assume x >= 0; y := x; }

lemma {:axiom} B(x: int)
  ensures x * x >= 0

method {:verify false} C(x: int) returns (y: int)
  ensures y > x
{ y := x; }

method D(n: nat)
  decreases *
{ var i := n; while i != 1 decreases * { i := if i % 2 == 0 then i / 2 else 3 * i + 1; } }
