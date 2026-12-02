// Probe 3: a non-abstract module with a body-less lemma (an assumption).
module M {
  function F(x: int): int { x - 1 }
  lemma L(x: int)
    requires x >= 0
    ensures F(x) >= 0
  method Use(x: int) returns (y: int)
    requires x >= 0
    ensures y >= 0
  { L(x); y := F(x); }
}
