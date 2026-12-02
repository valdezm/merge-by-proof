// SPECIFICATION: traffic light controller.
//
// A genuinely finite state machine: nine possible states, one input (a clock
// tick). With no unbounded data the "invariant" is just a set of allowed states,
// and the verifier proves it by trying all nine.

abstract module TrafficSpec {

  datatype Light = Red | Yellow | Green

  // North-south and east-west lights at one intersection.
  datatype Intersection = Intersection(ns: Light, ew: Light)

  const Initial: Intersection := Intersection(Green, Red)

  // Safety: at least one direction is stopped.
  ghost predicate Safe(s: Intersection) {
    s.ns == Red || s.ew == Red
  }

  function Tick(s: Intersection): Intersection

  // Obligation (safety): a tick never turns a safe intersection into an unsafe one.
  lemma TickKeepsSafe(s: Intersection)
    requires Safe(s)
    ensures Safe(Tick(s))

  // Obligation (no skipped yellow): a light that is green does not go straight to red.
  lemma GreenGoesThroughYellow(s: Intersection)
    requires Safe(s)
    ensures s.ns == Green ==> Tick(s).ns != Red
    ensures s.ew == Green ==> Tick(s).ew != Red

  function Ticks(s: Intersection, n: nat): Intersection
    decreases n
  {
    if n == 0 then s else Ticks(Tick(s), n - 1)
  }

  // Obligation (progress): starting from Initial, both directions get a green
  // within one cycle. Rules out the controller that stays all-red forever.
  lemma EveryoneGetsAGreen()
    ensures exists n: nat :: n <= 4 && Ticks(Initial, n).ns == Green
    ensures exists n: nat :: n <= 4 && Ticks(Initial, n).ew == Green

  // Consequence, proved once here: the intersection is safe forever.
  lemma SafeForever(s: Intersection, n: nat)
    requires Safe(s)
    ensures Safe(Ticks(s, n))
    decreases n
  {
    if n > 0 {
      TickKeepsSafe(s);
      SafeForever(Tick(s), n - 1);
    }
  }
}
