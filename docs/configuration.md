# Configuration and CLI

## `mbp.json`

At the repository root. Everything is optional except `modules`.

```json
{
  "version": 1,
  "base_ref": "origin/main",
  "spec_edits": "ask",
  "eligible_tiers": ["proved"],
  "review_exempt": [],
  "learner_owned": ["exercises/ex*.dfy"],
  "protected": [],
  "fast_timeout": 120,
  "lean": { "sandbox": "auto" },
  "trusted": [{ "what": "the payment gateway client", "why": "external; contract assumed" }],
  "screener": { "command": ["python3", "tools/screener.py"] },
  "modules": []
}
```

| Key | Meaning |
|---|---|
| `base_ref` | what the ledger compares with. `--base`, `$MBP_BASE_REF` and a pull request's base take precedence |
| `spec_edits` | `ask` (the engineer approves each edit to a specification) or `deny` (agents may not edit them at all) |
| `eligible_tiers` | tiers whose implementation changes may merge without review. Default `["proved"]` |
| `review_exempt` | globs for files that never force a review, such as documentation. Use sparingly: it is a claim that nobody needs to look |
| `learner_owned` | globs for exercise files the agent may create and may not then edit |
| `protected` | extra globs treated as checking configuration. `mbp.json`, `.mbp/`, `.claude/`, `.github/workflows/`, `CODEOWNERS` and each Lean project's toolchain files are always protected |
| `fast_timeout` | seconds allowed for the check that runs after each edit |
| `lean.sandbox` | `auto` (sandbox the Lean judge when possible), `require` (fail if it cannot be sandboxed) or `off`. `$MBP_LEAN_SANDBOX` overrides it; CI sets `require` |
| `trusted` | things the result rests on that nothing proves. Printed in every ledger |
| `screener` | optional decision-model command. See [screening.md](screening.md) |

### Modules

```json
{
  "name": "dafny/order-lifecycle",
  "verifier": "dafny",
  "root": "examples/dafny/order_lifecycle",
  "spec": ["Order.spec.dfy", "Order.examples.dfy"],
  "impl": ["Order.impl.dfy"],
  "readback": "READBACK.md"
}
```

Paths and globs are relative to `root`. `*` stays within a directory; `**` crosses them.

| Key | Applies to | Meaning |
|---|---|---|
| `name` | all | how the module is referred to everywhere |
| `verifier` | all | `dafny`, `lean` or `command` |
| `root` | all | directory the other paths are relative to. Commands run here |
| `spec` | all | files that say what must hold. Protected |
| `impl` | all | files the agent may change freely |
| `readback` | all | the plain-language reading of the specification. Protected, and checked against the specification's hash |
| `tier` | all | `proved` or `tested`. Defaults from the verifier. A `command` module cannot claim `proved` |
| `timeout` | all | seconds for a full check. Default 600 |
| `fast` | all | `false` to skip this module in the per-edit check (it is still checked at Stop and in CI) |
| `entry` | dafny | files to pass to `dafny verify`. Default: every `.dfy` in `spec` and `impl` |
| `separate` | dafny | verify each file in its own run. For unrelated files that share a directory |
| `args` | dafny | extra arguments for `dafny verify` |
| `comparator` | lean | path to a `lake comparator` config. The module is judged against its challenge file |
| `theorems` | lean | for a module with no comparator: theorem names whose axioms are checked |
| `targets` | lean | `lake build` targets. Default: the module's own files |
| `command` | command | the test command, as a list |
| `setup`, `setup_marker` | command | a command to run first when `setup_marker` does not exist, such as `npm ci` and `node_modules` |

### How a path is classified

In this order: `learner_owned`, a module's `spec`, a module's `impl`, protected, `review_exempt`,
otherwise uncovered. `mbp classify <path>...` shows the result.

## Layouts the checkers expect

**Dafny.** The specification is an `abstract module` with bodyless obligations. The
implementation is `module Impl refines Spec`. The examples file includes the implementation
and contains `abstract module Requires { import M : Spec ... }` followed by
`module RequiresHoldForImpl refines Requires { import M = Impl }`. That second line is what
fails if the implementation ever stops refining the specification.

**Lean.** `Spec.lean` holds definitions and a `structure Meets`. `Challenge.lean` holds
`def f := sorry` and `theorem f_meets : Meets f := sorry`. `Solution.lean` holds the real ones
under the same names. The comparator config names both modules, the theorems, the definition
holes and the permitted axioms. The Lean project needs a committed `lake-manifest.json`, and the
library must build every file as its own module (`globs = ["Pkg.+"]`), because a challenge and
its solution can never be imported together.

**Tests.** Any command. Put the invariant and the properties in `spec`, the code in `impl`.

## Commands

```
mbp verify [module...] [--no-cache] [--dirty] [--counterexamples] [--json] [--quiet]
mbp explain [module...] [--json]
mbp scan [--json]
mbp ledger [--base REF] [--cached] [--json] [--output FILE] [--screen] [--require-eligible]
mbp readback
mbp spec-hash <module>...
mbp classify <path>...
mbp screen [--base REF] [--threshold N] [--dry-run] [--json]
mbp doctor
mbp init
mbp hook <session-start|pre-tool-use|post-tool-use|stop>
```

Exit codes: `verify` and `explain` return 1 if anything failed, 3 if a checker was unavailable
and nothing failed. `ledger` returns 1 when blocked, 3 when unverified, and with
`--require-eligible` 2 when review is required. `scan` and `readback` return 1 on a finding.

The cache lives in `.mbp/state.json`. It records the hash of a module's files and config when
they last passed. It exists so that hooks do not re-check unchanged modules. `mbp ledger` ignores
it unless you pass `--cached`, and CI never passes that. Add `.mbp/` to `.gitignore`.

Environment: `MBP_DAFNY` and `MBP_LAKE` point at specific binaries; `MBP_BASE_REF` sets the
ledger's base; `MBP_LEAN_SANDBOX` overrides `lean.sandbox`; `MBP_ROOT` or `CLAUDE_PROJECT_DIR`
names the project root.

## In CI

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0          # the ledger needs the base branch
- uses: valdezm/merge-by-proof@<tag or commit SHA>
  id: mbp
- run: echo "${{ steps.mbp.outputs.verdict }}"
```

The action installs Dafny from a pinned, checksummed release, installs elan so each Lean
project's `lean-toolchain` selects its compiler, enables the sandbox, runs `mbp doctor` and then
`mbp ledger`. It fails the job when the verdict is blocked or unverified. Inputs are listed in
[`action.yml`](../action.yml).
