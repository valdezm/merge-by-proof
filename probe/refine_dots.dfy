// Probe 1c: the "..." signature-eliding form of refinement.
abstract module S {
  method Inc(x: int) returns (y: int)
    ensures y == x + 1
  lemma L(x: int)
    ensures x + 0 == x
}
module I refines S {
  method Inc ... { y := x + 1; }
  lemma L ... { }
}
