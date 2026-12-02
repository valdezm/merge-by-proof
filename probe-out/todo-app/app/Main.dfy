// THE APP: a command line around the proved reducer.
//
// No specification covers this file. It turns words into actions, hands them to
// the reducer in ../core, and prints the list. A person reviews it.
//
//   dafny run --build build/todo app/Main.dfy -- add "buy milk" add "call mum" toggle 0

include "../core/Todo.impl.dfy"

module TodoApp {
  import T = TodoImpl

  // "12" gives (true, 12). Anything that is not all digits gives (false, 0).
  method ParseId(word: string) returns (ok: bool, id: nat)
  {
    if |word| == 0 {
      return false, 0;
    }
    id := 0;
    for i := 0 to |word| {
      var c := word[i];
      if c < '0' || '9' < c {
        return false, 0;
      }
      id := id * 10 + (c as int - '0' as int);
    }
    return true, id;
  }

  // One line per todo, in the order they were created.
  method Show(s: T.State)
  {
    var id := 0;
    while id < s.nextId {
      if id in s.todos {
        var todo := s.todos[id];
        var box := if todo.done then "[x]" else "[ ]";
        print box, " ", id, "  ", todo.title, "\n";
      }
      id := id + 1;
    }
  }

  // The words after the program's name are actions, applied left to right.
  method Main(args: seq<string>)
  {
    var s := T.Empty;
    var i := 1;
    while i < |args| {
      var word := args[i];
      if word == "add" && i + 1 < |args| {
        s := T.Step(s, T.Add(args[i + 1]));
        i := i + 2;
      } else if word == "toggle" && i + 1 < |args| {
        var ok, id := ParseId(args[i + 1]);
        if ok {
          s := T.Step(s, T.Toggle(id));
        }
        i := i + 2;
      } else if word == "remove" && i + 1 < |args| {
        var ok, id := ParseId(args[i + 1]);
        if ok {
          s := T.Step(s, T.Remove(id));
        }
        i := i + 2;
      } else if word == "clear" {
        s := T.Step(s, T.ClearCompleted);
        i := i + 1;
      } else {
        print "todo: I do not understand '", word, "'\n";
        return;
      }
    }
    Show(s);
  }
}
