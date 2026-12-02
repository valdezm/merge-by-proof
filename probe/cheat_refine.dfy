// Probe 2: a refinement that tries to weaken the contract. Expected: rejected.
abstract module S {
  function F(x: int): int
  lemma L(x: int)
    requires x >= 0
    ensures F(x) >= 0
}
module I refines S {
  function F(x: int): int { x - 1 }
  lemma L(x: int)
    requires x >= 1
  { }
}
