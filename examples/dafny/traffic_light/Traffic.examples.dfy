// EXAMPLES: traffic light controller. See READBACK.md. Protected, like the specification.

include "Traffic.impl.dfy"

abstract module TrafficRequires {
  import M : TrafficSpec

  // No number of ticks ever shows green (or yellow) in both directions.
  lemma Forbids_BothDirectionsMoving(n: nat)
    ensures var s := M.Ticks(M.Initial, n); s.ns == M.Red || s.ew == M.Red
  {
    M.SafeForever(M.Initial, n);
  }

  lemma Forbids_GreenStraightToRed(s: M.Intersection)
    requires s.ns == M.Green && s.ew == M.Red
    ensures M.Tick(s).ns != M.Red
  {
    M.GreenGoesThroughYellow(s);
  }
}

// Only resolves if TrafficImpl refines TrafficSpec.
module TrafficRequiresHoldForImpl refines TrafficRequires {
  import M = TrafficImpl
}

// The specification fixes safety and progress, not the exact cycle. This
// implementation runs green, yellow, red in each direction in turn.
module TrafficPermits {
  import M = TrafficImpl

  lemma Permits_TheFourStepCycle()
    ensures M.Tick(M.Tick(M.Tick(M.Tick(M.Initial)))) == M.Initial
  {
  }

  lemma Permits_GlitchStatesFailSafe()
    ensures M.Tick(M.Intersection(M.Green, M.Green)) == M.Intersection(M.Red, M.Red)
  {
  }
}
