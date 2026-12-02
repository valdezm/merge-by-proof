/-!
# One model, three notations

A finite state automaton, a Redux-style reducer and a Hoare triple all describe the same thing:
a transition from one state to the next. This file writes that down once and proves the single
fact everything else in this repository relies on:

> If the first state is legal and no single step can leave the legal states,
> then every reachable state is legal.

That is induction over the list of inputs. A loop invariant is the same argument with "iteration"
in place of "input".

Where the three notations differ:

* A finite automaton lists its states. A Hoare triple describes a *set* of states with a predicate,
  which is what lets it talk about integers, arrays and heaps.
* A reducer is one total function. A triple can also describe code that loops, mutates memory or
  fails to terminate (this file only models the total, deterministic case).
* Automata theory mostly asks which input strings are accepted. Verification mostly asks which
  states are reachable.
-/

namespace MergeByProof

/-- A Hoare triple for a deterministic command `c`: started in a state satisfying `P`, it ends in
a state satisfying `Q`. Usually written `{P} c {Q}`. -/
def Triple {σ : Type} (P : σ → Prop) (c : σ → σ) (Q : σ → Prop) : Prop :=
  ∀ s, P s → Q (c s)

namespace Triple

variable {σ : Type}

/-- Doing nothing preserves whatever was true. -/
theorem skip (P : σ → Prop) : Triple P id P :=
  fun _ h => h

/-- Sequencing: the postcondition of the first command is the precondition of the second. -/
theorem seq {P Q R : σ → Prop} {c₁ c₂ : σ → σ}
    (h₁ : Triple P c₁ Q) (h₂ : Triple Q c₂ R) : Triple P (fun s => c₂ (c₁ s)) R :=
  fun s hs => h₂ (c₁ s) (h₁ s hs)

/-- Consequence: a triple still holds with a stronger precondition and a weaker postcondition.
This is why a refinement may *weaken* what it demands of callers and *strengthen* what it
promises, but never the reverse. -/
theorem consequence {P P' Q Q' : σ → Prop} {c : σ → σ}
    (hP : ∀ s, P' s → P s) (h : Triple P c Q) (hQ : ∀ s, Q s → Q' s) : Triple P' c Q' :=
  fun s hs => hQ (c s) (h s (hP s hs))

end Triple

/-- A state machine: where it starts and how it moves. With a finite `σ` this is the transition
function of a finite automaton. With `σ` a store and `α` its actions, `step` is a reducer. -/
structure Machine (σ α : Type) where
  init : σ
  step : σ → α → σ

namespace Machine

variable {σ α : Type}

/-- Feed a list of inputs through the machine. This is `List.foldl`, which is also what a store
does with the actions dispatched to it. -/
def run (m : Machine σ α) (s : σ) (inputs : List α) : σ :=
  inputs.foldl m.step s

theorem run_nil (m : Machine σ α) (s : σ) : m.run s [] = s := rfl

theorem run_cons (m : Machine σ α) (s : σ) (a : α) (inputs : List α) :
    m.run s (a :: inputs) = m.run (m.step s a) inputs := rfl

/-- `Inv` is an invariant when every transition is a triple `{Inv} step a {Inv}`. -/
def Invariant (m : Machine σ α) (Inv : σ → Prop) : Prop :=
  ∀ a, Triple Inv (fun s => m.step s a) Inv

/-- One step preserving `Inv` is enough for any number of steps to preserve it. -/
theorem invariant_run {m : Machine σ α} {Inv : σ → Prop} (h : m.Invariant Inv)
    (s : σ) (hs : Inv s) (inputs : List α) : Inv (m.run s inputs) := by
  induction inputs generalizing s with
  | nil => exact hs
  | cons a rest ih => exact ih (m.step s a) (h a s hs)

/-- Every state reachable from the initial state satisfies the invariant. -/
theorem reachable {m : Machine σ α} {Inv : σ → Prop} (h : m.Invariant Inv)
    (h₀ : Inv m.init) (inputs : List α) : Inv (m.run m.init inputs) :=
  invariant_run h m.init h₀ inputs

/-- An automaton accepts a word when the state it reaches is accepting. Stated as a triple:
started in exactly the initial state, running the word ends in an accepting state. -/
def Accepts (m : Machine σ α) (accepting : σ → Prop) (word : List α) : Prop :=
  accepting (m.run m.init word)

theorem accepts_iff_triple (m : Machine σ α) (accepting : σ → Prop) (word : List α) :
    m.Accepts accepting word ↔
      Triple (fun s => s = m.init) (fun s => m.run s word) accepting := by
  constructor
  · intro h s hs
    subst hs
    exact h
  · intro h
    exact h m.init rfl

end Machine

end MergeByProof
