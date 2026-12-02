// SPECIFICATION: todo list.
//
// Written from the interview. This file is what the engineer reviews. The
// implementation in Todo.impl.dfy must refine this module, so it cannot change
// anything said here.

abstract module TodoSpec {

  // ---------------------------------------------------------------- State

  datatype Todo = Todo(title: string, done: bool)

  // Todos are kept by id. `nextId` is the id the next new todo will be given.
  datatype State = State(todos: map<nat, Todo>, nextId: nat)

  datatype Action =
    | Add(title: string)
    | Toggle(id: nat)
    | Remove(id: nat)
    | ClearCompleted

  const Empty: State := State(map[], 0)

  // A title with nothing in it but spaces. The empty title is one of these.
  predicate Blank(title: string) {
    forall i :: 0 <= i < |title| ==> title[i] == ' '
  }

  // ---------------------------------------------------------------- Always true

  ghost predicate Inv(s: State) {
    // Every id in use was issued by the counter.
    && (forall id :: id in s.todos ==> id < s.nextId)
    // No todo has a blank title.
    && (forall id :: id in s.todos ==> !Blank(s.todos[id].title))
  }

  // ---------------------------------------------------------------- The reducer
  //
  // (state, action) -> state. Left without a body: the implementation supplies it.

  function Step(s: State, a: Action): State

  // ---------------------------------------------------------------- Obligations

  // Every action leaves the list in a legal state.
  lemma StepPreservesInv(s: State, a: Action)
    requires Inv(s)
    ensures Inv(Step(s, a))

  // Adding gives the new todo the next id, not done, with the title as typed.
  // Nothing else changes, and the counter moves on.
  lemma AddWorks(s: State, title: string)
    requires !Blank(title)
    ensures Step(s, Add(title)) == State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)

  // A blank title adds nothing.
  lemma BlankTitleIsRejected(s: State, title: string)
    requires Blank(title)
    ensures Step(s, Add(title)) == s

  // Toggling flips one todo between done and not done. Nothing else changes.
  lemma ToggleFlipsExactlyOne(s: State, id: nat)
    requires id in s.todos
    ensures Step(s, Toggle(id)) == s.(todos := s.todos[id := s.todos[id].(done := !s.todos[id].done)])

  // Removing deletes one todo. Nothing else changes, and the counter stays put.
  lemma RemoveDeletesExactlyOne(s: State, id: nat)
    requires id in s.todos
    ensures Step(s, Remove(id)) == s.(todos := s.todos - {id})

  // An id that is not in the list is ignored.
  lemma UnknownIdChangesNothing(s: State, id: nat)
    requires id !in s.todos
    ensures Step(s, Toggle(id)) == s
    ensures Step(s, Remove(id)) == s

  // Clearing keeps exactly the todos that are not done, unchanged.
  lemma ClearCompletedKeepsExactlyTheOpenOnes(s: State)
    ensures var s' := Step(s, ClearCompleted);
            && s'.nextId == s.nextId
            && (forall id :: id in s'.todos <==> id in s.todos && !s.todos[id].done)
            && (forall id :: id in s'.todos ==> s'.todos[id] == s.todos[id])

  // ---------------------------------------------------------------- Consequences
  //
  // Proved here, once, from the obligations alone. Every implementation that
  // refines this module inherits them.

  lemma CounterNeverGoesBack(s: State, a: Action)
    ensures Step(s, a).nextId >= s.nextId
  {
    match a {
      case Add(title) =>
        if !Blank(title) { AddWorks(s, title); } else { BlankTitleIsRejected(s, title); }
      case Toggle(id) =>
        if id in s.todos { ToggleFlipsExactlyOne(s, id); } else { UnknownIdChangesNothing(s, id); }
      case Remove(id) =>
        if id in s.todos { RemoveDeletesExactlyOne(s, id); } else { UnknownIdChangesNothing(s, id); }
      case ClearCompleted =>
        ClearCompletedKeepsExactlyTheOpenOnes(s);
    }
  }

  // One step never brings back an id that was issued and is no longer in use.
  lemma StepNeverReusesAnId(s: State, a: Action, id: nat)
    requires Inv(s)
    requires id < s.nextId && id !in s.todos
    ensures id !in Step(s, a).todos
  {
    match a {
      case Add(title) =>
        if !Blank(title) { AddWorks(s, title); } else { BlankTitleIsRejected(s, title); }
      case Toggle(other) =>
        if other in s.todos { ToggleFlipsExactlyOne(s, other); } else { UnknownIdChangesNothing(s, other); }
      case Remove(other) =>
        if other in s.todos { RemoveDeletesExactlyOne(s, other); } else { UnknownIdChangesNothing(s, other); }
      case ClearCompleted =>
        ClearCompletedKeepsExactlyTheOpenOnes(s);
    }
  }

  // Feed a whole sequence of actions through the reducer.
  function Run(s: State, actions: seq<Action>): State
    decreases |actions|
  {
    if |actions| == 0 then s else Run(Step(s, actions[0]), actions[1..])
  }

  lemma InvHoldsAlongAnyTrace(s: State, actions: seq<Action>)
    requires Inv(s)
    ensures Inv(Run(s, actions))
    decreases |actions|
  {
    if |actions| > 0 {
      StepPreservesInv(s, actions[0]);
      InvHoldsAlongAnyTrace(Step(s, actions[0]), actions[1..]);
    }
  }

  // Whatever happens afterwards, an id that has been retired is never used again.
  lemma IdsAreNeverReused(s: State, actions: seq<Action>, id: nat)
    requires Inv(s)
    requires id < s.nextId && id !in s.todos
    ensures id !in Run(s, actions).todos
    decreases |actions|
  {
    if |actions| > 0 {
      StepPreservesInv(s, actions[0]);
      StepNeverReusesAnId(s, actions[0], id);
      CounterNeverGoesBack(s, actions[0]);
      IdsAreNeverReused(Step(s, actions[0]), actions[1..], id);
    }
  }
}
