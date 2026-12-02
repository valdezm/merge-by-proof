// EXAMPLES: todo list. See READBACK.md.
//
// Each claim in the readback names a lemma here, so the verifier checks the
// English. Protected, like the specification.

include "Todo.impl.dfy"

// True of EVERY implementation that meets the specification.
abstract module TodoRequires {
  import M : TodoSpec

  lemma Requires_ADayOfTodos()
    ensures var s1 := M.Step(M.Empty, M.Add("buy milk"));
            var s2 := M.Step(s1, M.Add("call mum"));
            var s3 := M.Step(s2, M.Toggle(0));
            var s4 := M.Step(s3, M.ClearCompleted);
            s4.todos == map[1 := M.Todo("call mum", false)] && s4.nextId == 2
  {
    NotBlank();
    var s1 := M.Step(M.Empty, M.Add("buy milk"));
    M.AddWorks(M.Empty, "buy milk");
    var s2 := M.Step(s1, M.Add("call mum"));
    M.AddWorks(s1, "call mum");
    var s3 := M.Step(s2, M.Toggle(0));
    M.ToggleFlipsExactlyOne(s2, 0);
    var s4 := M.Step(s3, M.ClearCompleted);
    M.ClearCompletedKeepsExactlyTheOpenOnes(s3);
  }

  // Add a todo, remove it, then do anything at all: its id never comes back.
  lemma Forbids_ReusingAnId(actions: seq<M.Action>)
    ensures var s1 := M.Step(M.Empty, M.Add("buy milk"));
            var s2 := M.Step(s1, M.Remove(0));
            0 !in M.Run(s2, actions).todos
  {
    NotBlank();
    var s1 := M.Step(M.Empty, M.Add("buy milk"));
    M.AddWorks(M.Empty, "buy milk");
    M.StepPreservesInv(M.Empty, M.Add("buy milk"));
    var s2 := M.Step(s1, M.Remove(0));
    M.RemoveDeletesExactlyOne(s1, 0);
    M.StepPreservesInv(s1, M.Remove(0));
    M.IdsAreNeverReused(s2, actions, 0);
  }

  // Whatever actions arrive, no todo ever has a blank title.
  lemma Forbids_BlankTitles(actions: seq<M.Action>, id: nat)
    ensures var s := M.Run(M.Empty, actions);
            id in s.todos ==> !M.Blank(s.todos[id].title)
  {
    M.InvHoldsAlongAnyTrace(M.Empty, actions);
  }

  // Typing only spaces adds nothing.
  lemma Forbids_ATitleOfOnlySpaces()
    ensures M.Step(M.Empty, M.Add("   ")) == M.Empty
  {
    assert M.Blank("   ");
    M.BlankTitleIsRejected(M.Empty, "   ");
  }

  // The titles used in these examples are not blank: each starts with a letter.
  lemma NotBlank()
    ensures !M.Blank("buy milk") && !M.Blank("call mum")
  {
    assert "buy milk"[0] == 'b';
    assert "call mum"[0] == 'c';
  }

  // Toggling or removing one todo leaves every other todo exactly as it was.
  lemma Forbids_TouchingOtherTodos(s: M.State, id: nat, other: nat)
    requires id in s.todos && other in s.todos && other != id
    ensures other in M.Step(s, M.Toggle(id)).todos
    ensures M.Step(s, M.Toggle(id)).todos[other] == s.todos[other]
    ensures other in M.Step(s, M.Remove(id)).todos
    ensures M.Step(s, M.Remove(id)).todos[other] == s.todos[other]
  {
    M.ToggleFlipsExactlyOne(s, id);
    M.RemoveDeletesExactlyOne(s, id);
  }
}

// Only resolves if TodoImpl refines TodoSpec.
module TodoRequiresHoldForImpl refines TodoRequires {
  import M = TodoImpl
}

// What the specification leaves open, shown by what this implementation does.
module TodoPermits {
  import M = TodoImpl

  lemma Permits_TwoTodosWithTheSameTitle()
    ensures var s := M.Step(M.Step(M.Empty, M.Add("buy milk")), M.Add("buy milk"));
            0 in s.todos && 1 in s.todos && s.todos[0] == s.todos[1]
  {
    assert "buy milk"[0] == 'b';
  }

  // Spaces around a title are kept as typed. Nothing is trimmed.
  lemma Permits_SpacesAroundATitleAreKept()
    ensures M.Step(M.Empty, M.Add(" milk ")).todos == map[0 := M.Todo(" milk ", false)]
  {
    assert " milk "[1] == 'm';
  }
}
