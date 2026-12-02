// IMPLEMENTATION: todo list.

include "Todo.spec.dfy"

module TodoImpl refines TodoSpec {

  function Step(s: State, a: Action): State {
    match a
    case Add(title) =>
      if Blank(title) then s
      else State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
    case Toggle(id) =>
      if id in s.todos then s.(todos := s.todos[id := s.todos[id].(done := !s.todos[id].done)]) else s
    case Remove(id) =>
      if id in s.todos then s.(todos := s.todos - {id}) else s
    case ClearCompleted =>
      s.(todos := map id | id in s.todos && !s.todos[id].done :: s.todos[id])
  }

  lemma StepPreservesInv(s: State, a: Action) { }

  lemma AddWorks(s: State, title: string) { }

  lemma BlankTitleIsRejected(s: State, title: string) { }

  lemma ToggleFlipsExactlyOne(s: State, id: nat) { }

  lemma RemoveDeletesExactlyOne(s: State, id: nat) { }

  lemma UnknownIdChangesNothing(s: State, id: nat) { }

  lemma ClearCompletedKeepsExactlyTheOpenOnes(s: State) { }
}
