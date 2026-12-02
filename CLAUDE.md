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

## Commands

    python3 -m unittest discover -s tests          # toolkit tests; no verifiers needed
    plugin/bin/mbp doctor
    plugin/bin/mbp verify [module]
    plugin/bin/mbp explain [module]
    plugin/bin/mbp ledger
    python3 tests/negative/run.py                  # needs dafny, lake and node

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
