import MergeByProof.Model

/-!
# A finite state machine

Nine states, one input. With nothing unbounded in the state, every claim is settled by checking
each state in turn, which is what `cases s <;> ...` does below. Compare `Orders`, where amounts are
arbitrary numbers and the same style of claim needs arithmetic.
-/

namespace MergeByProof.TrafficLight

inductive Light
  | red | yellow | green
  deriving DecidableEq, Repr

/-- North-south and east-west lights at one intersection. -/
structure Intersection where
  ns : Light
  ew : Light
  deriving DecidableEq, Repr

/-- Safety: at least one direction is stopped. -/
def Safe (s : Intersection) : Prop :=
  s.ns = .red ∨ s.ew = .red

def initial : Intersection := ⟨.green, .red⟩

/-- One clock tick. Unexpected states restart the cycle from all-red. -/
def tick : Intersection → Intersection
  | ⟨.green, .red⟩ => ⟨.yellow, .red⟩
  | ⟨.yellow, .red⟩ => ⟨.red, .green⟩
  | ⟨.red, .green⟩ => ⟨.red, .yellow⟩
  | ⟨.red, .yellow⟩ => ⟨.green, .red⟩
  | ⟨.red, .red⟩ => ⟨.green, .red⟩
  | _ => ⟨.red, .red⟩

/-- The controller as a machine whose only input is a tick. -/
def controller : Machine Intersection Unit :=
  { init := initial, step := fun s _ => tick s }

theorem initial_safe : Safe initial :=
  Or.inr rfl

/-- `{Safe} tick {Safe}`, by checking all nine states. -/
theorem tick_safe (s : Intersection) (h : Safe s) : Safe (tick s) := by
  obtain ⟨ns, ew⟩ := s
  cases ns <;> cases ew <;> first | simp_all [Safe, tick] | (revert h; unfold Safe; decide)

/-- Safe after any number of ticks. -/
theorem always_safe (ticks : List Unit) : Safe (controller.run controller.init ticks) :=
  Machine.reachable (m := controller) (Inv := Safe) (fun _ s h => tick_safe s h) initial_safe ticks

/-- A green light never goes straight to red. -/
theorem green_goes_through_yellow (s : Intersection) (h : Safe s) :
    (s.ns = .green → (tick s).ns ≠ .red) ∧ (s.ew = .green → (tick s).ew ≠ .red) := by
  obtain ⟨ns, ew⟩ := s
  cases ns <;> cases ew <;> first | simp_all [Safe, tick] | (revert h; unfold Safe; decide)

/-- Progress: within one cycle both directions get a green. -/
theorem everyone_gets_a_green :
    (tick (tick initial)).ew = .green ∧ initial.ns = .green := by
  decide

/-- The cycle has period four. -/
theorem cycle : tick (tick (tick (tick initial))) = initial :=
  rfl

end MergeByProof.TrafficLight
