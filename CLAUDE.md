# Working in this repository

This repository is the merge-by-proof toolkit and it uses itself. `mbp.json` lists the modules.
The hooks in `.claude/settings.json` tell you the rules at the start of each session and
enforce them.

## Layout

- `plugin/` is the Claude Code plugin: `bin/mbp` (the CLI), `lib/mbp/` (its code), `hooks/`,
  `skills/`.
- `examples/dafny/`, `examples/lean/`, `examples/property/` are the worked examples.
- `tests/` holds the toolkit's unit tests and `tests/negative/run.py`, the mutation tests.
- `docs/` explains the model and the workflow.
- `demo/` is the todo-app walkthrough: `replay.py` plays a scripted session through the real
  hooks, `stages/` holds the files it writes, `todo-app/` is the project it ends with, and
  `video/` holds the video of the session and the script that draws it.

## Commands

    python3 -m unittest discover -s tests          # toolkit tests; no verifiers needed
    plugin/bin/mbp doctor
    plugin/bin/mbp verify [module]
    plugin/bin/mbp explain [module]
    plugin/bin/mbp ledger
    python3 tests/negative/run.py                  # needs dafny, lake and node
    python3 demo/replay.py --check                 # needs dafny; add --no-checker without it

## Rules specific to this repository

- Files matching `*.spec.dfy`, `*.examples.dfy`, `READBACK.md`, and the Lean `Spec.lean`,
  `Challenge.lean` and `Examples.lean` files are specification. So is `mbp.json`, anything
  under `.github/` or `.claude/`, and the Lean toolchain files. Propose changes to them; an
  edit asks for approval.
- `examples/dafny/exercises/ex*.dfy` belong to whoever is learning. Coach; do not solve.
- If you change a specification file, its readback is stale until you update the
  `spec-sha256` line (`plugin/bin/mbp spec-hash <module>`) and re-read the claims.
- Parser changes in `plugin/lib/mbp/explain.py` need a fixture in `tests/fixtures/` captured
  from the real tool, not written by hand.
- The Dafny and Lean versions are pinned in `action.yml` and `examples/lean/lean-toolchain`.
  Changing either is a change to what "verified" means here.
- If `dafny` or `lake` is not installed where you are running, `mbp verify` reports modules as
  not checked. Say so. Do not describe them as verified; CI is the authority.
- `demo/TRANSCRIPT.md` and `demo/session.json` are output captured from a run of
  `demo/replay.py` with Dafny. Never edit them by hand: change the script or the stages, then
  where Dafny is installed run
  `python3 demo/replay.py --events demo/session.json --markdown demo/TRANSCRIPT.md` and commit
  what it writes. `demo/todo-app/` is written by `replay.py --export` in the same way.
  `replay.py --check` fails if any of the three is out of date.
- The video, `poster.png`, `stills/` and `rendered.json` under `demo/video/` are written by
  `python3 demo/video/make_video.py --publish` (needs Pillow, ffmpeg, and the Inter and
  JetBrains Mono fonts). Run it again whenever `demo/session.json` or `make_video.py` changes
  and commit everything it writes together: the tests compare `rendered.json` with the files.
- The demo's specification files (`demo/stages/` and `demo/todo-app/`) are not listed in
  `mbp.json`, so the hooks do not guard them. The first rule in this list applies to them
  all the same.
