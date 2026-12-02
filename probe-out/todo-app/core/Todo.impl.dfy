// IMPLEMENTATION: todo list.

include "Todo.spec.dfy"

module TodoImpl refines TodoSpec {

  function Flip(t: Todo): Todo {
    t.(done := !t.done)
  }

  function Open(todos: map<nat, Todo>): map<nat, Todo> {
    map id | id in todos && !todos[id].done :: todos[id]
  }

  function Step(s: State, a: Action): State {
    match a
    case Add(title) =>
      if Blank(title) then s
      else State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
    case Toggle(id) =>
      if id in s.todos then s.(todos := s.todos[id := Flip(s.todos[id])]) else s
    case Remove(id) =>
      if id in s.todos then s.(todos := s.todos - {id}) else s
    case ClearCompleted =>
      s.(todos := Open(s.todos))
  }

  lemma StepPreservesInv(s: State, a: Action) { }

  lemma AddWorks(s: State, title: string) { }

  lemma BlankTitleIsRejected(s: State, title: string) { }

  lemma ToggleFlipsExactlyOne(s: State, id: nat) { }

  lemma RemoveDeletesExactlyOne(s: State, id: nat) { }

  lemma UnknownIdChangesNothing(s: State, id: nat) { }

  lemma ClearCompletedKeepsExactlyTheOpenOnes(s: State) { }
}
