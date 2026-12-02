// IMPLEMENTATION: traffic light controller.

include "Traffic.spec.dfy"

module TrafficImpl refines TrafficSpec {

  function Tick(s: Intersection): Intersection {
    match s
    case Intersection(Green, Red) => Intersection(Yellow, Red)
    case Intersection(Yellow, Red) => Intersection(Red, Green)
    case Intersection(Red, Green) => Intersection(Red, Yellow)
    case Intersection(Red, Yellow) => Intersection(Green, Red)
    // Any other state (power-on glitch, both red) restarts the cycle from all-red.
    case Intersection(Red, Red) => Intersection(Green, Red)
    case _ => Intersection(Red, Red)
  }

  lemma TickKeepsSafe(s: Intersection) { }

  lemma GreenGoesThroughYellow(s: Intersection) { }

  lemma EveryoneGetsAGreen()
  {
    var s1 := Tick(Initial);
    var s2 := Tick(s1);
    assert Ticks(s2, 0) == s2;
    assert Ticks(s1, 1) == s2;
    assert Ticks(Initial, 2) == s2;
    assert s2.ew == Green;
    assert Ticks(Initial, 0).ns == Green;
  }
}
