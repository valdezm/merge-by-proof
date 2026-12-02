# Todo app

The state logic of a todo app, built with merge-by-proof.

- `core/Todo.spec.dfy` says what the reducer must do. It is the part a person reviews.
- `core/READBACK.md` says the same thing in plain language.
- `core/Todo.impl.dfy` is the reducer and the proof that it meets the specification.

This project was produced by `demo/replay.py` in the merge-by-proof repository. Run that script
to watch it being built.
