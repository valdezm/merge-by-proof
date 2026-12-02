# Todo app

A todo app built with merge-by-proof: a proved core and a small shell around it.

- `core/Todo.spec.dfy` says what the reducer must do. It is the part a person reviews.
- `core/READBACK.md` says the same thing in plain language.
- `core/Todo.impl.dfy` is the reducer and the proof that it meets the specification.
- `app/Main.dfy` is the command line. No proof covers it, so a person reviews it.

    dafny run --build build/todo app/Main.dfy -- add "buy milk" add "call mum" toggle 0

This project was produced by `demo/replay.py` in the merge-by-proof repository. Run that script
to watch it being built.
