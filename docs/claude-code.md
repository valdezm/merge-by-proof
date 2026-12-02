# Claude Code: plugin, hooks and Code Mode

Written against the Claude Code documentation as of version 2.1.33x (December 2026). Where
behaviour was read from the documentation and not observed in a live session, this page says so.

## Install

```
claude plugin marketplace add valdezm/merge-by-proof
claude plugin install merge-by-proof@merge-by-proof
```

Or, from a clone, load it for one session without installing:

```
claude --plugin-dir ./plugin
```

The plugin needs `python3` on `PATH`. It puts `mbp` on the Bash tool's `PATH` while enabled, and
its skills appear as `/merge-by-proof:<name>`. In a project with no `mbp.json` the hooks do
nothing.

Check it took: run `/hooks` and look for four entries from `merge-by-proof`, then run
`mbp doctor`.

This repository also registers the same hooks in `.claude/settings.json`, so they run for
anyone who opens it and accepts the workspace trust prompt, plugin or not. If you install the
plugin *and* work in this repository, each hook runs twice. That is harmless and slightly slow.

To make the plugin available to everyone who opens your own repository, declare the
marketplace in the project's `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "merge-by-proof": { "source": { "source": "github", "repo": "valdezm/merge-by-proof" } }
  }
}
```

## The hooks

All four are command hooks that run `mbp hook <event>` with the event's JSON on stdin.

### SessionStart

Records a hash of every module's files as the session's baseline, and prints the rules and the
module list. Claude Code adds a SessionStart hook's plain output to the conversation as context.

### PreToolUse, on `Edit|Write|MultiEdit|NotebookEdit|Bash`

| Situation | Answer |
|---|---|
| edit to a specification, readback, comparator config, `mbp.json`, `.claude/`, `.github/workflows/`, a Lean toolchain file | `permissionDecision: "ask"`, with the reason shown in the prompt |
| the same, when `mbp.json` sets `"spec_edits": "deny"` | `"deny"` |
| edit to an implementation file that adds a refused construct | `"deny"`, naming the construct and why |
| edit that adds `assume` or `sorry` | allowed, with a reminder as `additionalContext` |
| edit to an existing exercise file | `"deny"`: coach, do not solve |
| shell command that writes to, moves, deletes or redirects into a guarded file | `"ask"` (or `"deny"`) |
| shell command using `--allow-warnings`, `--allow-axioms`, `--inadvisably-no-sandbox`, `--no-verify` | `"ask"` (or `"deny"`) |
| anything else | no opinion |

If the guard itself cannot run (Python missing, a crash), what happens depends on where the
hook is registered:

- In this repository's `.claude/settings.json` the guard sets `"onFailure": "block"`, so the
  tool call is refused instead of waved through. Copy that into the project settings of any
  repository that relies on the guard.
- The plugin's own `hooks/hooks.json` does not set it. A plugin is active in every project you
  open, and on a machine without `python3` a fail-closed guard would refuse every edit
  everywhere.

According to the hooks reference, `"ask"` shows the engineer a permission prompt with the
reason. In auto mode the call still goes to the prompt. In a `-p` run nobody can answer, so the
call is denied and the agent reads the reason. That last case is the right behaviour for
unattended runs: an agent working alone cannot change a specification. How `"ask"` behaves
under `bypassPermissions` is not stated in the pages consulted; if you use that mode, test it,
or set `"spec_edits": "deny"`.

The shell guard is best-effort by nature. It splits compound commands, follows `cd`, expands
globs and resolves symlinks, and it will still miss a write hidden inside an interpreter
(`python3 -c "open(...,'w')"`). CI and CODEOWNERS are what make the specification safe.

### PostToolUse, on `Edit|Write|MultiEdit|NotebookEdit|Bash|REPL`

After an edit to a module's file, runs that module's checker (bounded by `fast_timeout`).

- Pass: a one-line confirmation as `additionalContext`.
- Fail: `decision: "block"` with the failure report: kind, code line, specification clause,
  counterexample. The tool has already run; the "block" puts the report in front of the agent.
- Only placeholders left: a reminder, not a block.
- Checker not installed: says so. It never reports an unchecked module as fine.

After `Bash` or `REPL`, it checks any module whose files changed since it last looked, so a
shell command or a Code Mode script that edits files is followed by a check too.

### Stop

Checks every module the session changed (compared with the SessionStart baseline, or with
`HEAD` if no baseline was recorded) that is not already recorded as passing.

- All pass: the turn ends.
- A failure, and the last message contains `MBP-UNRESOLVED: <module>: <reason>` for each failing
  module: the turn ends. The agent has put it on the record.
- A failure otherwise: `decision: "block"`, with the report and the instruction to fix it or
  say so.

Claude Code caps consecutive stop-hook continuations (eight by default), so a proof that cannot
be found does not loop forever.

A module the session did not touch is never checked at Stop. A repository that was already
broken when you opened it will not trap you.

## Code Mode

Code Mode is experimental. Turn it on with `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1` in your shell
or your *user* settings; Claude Code ignores the variable in project settings, so a repository
cannot switch it on for you. It needs version 2.1.323 or later and an interactive terminal
session.

In Code Mode the agent writes JavaScript that makes its tool calls, and only the script's last
expression returns to the conversation. That fits the proving loop: edit, run
`mbp verify --json`, return the verdict.

What the Code Mode documentation says, and how this plugin relies on it:

| Documented behaviour | Consequence here |
|---|---|
| Tool calls a script makes go through `deny` and `ask` rules and `PreToolUse` hooks under the tool's usual name | the specification guard and refused-construct check apply inside scripts unchanged |
| A `PostToolUse` hook that matches `REPL` runs when a script finishes, including background scripts and scripts that throw | the plugin's `PostToolUse` matcher includes `REPL` and checks every module that changed |
| In auto mode the classifier reviews the script, not each call, and cannot see values computed at run time | do not rely on auto mode to protect specifications; the hook does that |
| A `PreToolUse` hook that times out refuses the call; one that fails another way lets the call continue unless `onFailure` is `"block"` | set `"onFailure": "block"` in project settings, as this repository does |
| A command can reach a hook as `cd 'dir' && cmd` | the shell guard follows `cd` within a compound command |
| Waited-on code stops after ten minutes; background code may run for two hours | long proof searches belong in background code |

Not established from the documentation: whether `PostToolUse` fires for each individual tool
call inside a script. The plugin does not depend on it. The `REPL`-level check and the stop
hook cover the case either way.

To read what a script did, press `Ctrl+O` and expand the Code row.

## Headless and CI use

`claude -p` treats the folder as trusted and runs committed hooks without a prompt. With these
hooks an unattended agent can implement and prove, cannot edit a specification (the `ask`
becomes a denial), and cannot finish on unverified work without writing `MBP-UNRESOLVED`. Grep
its output for that marker.

## Version notes

- `onFailure` on a hook handler and the `REPL` tool are recent. On an older Claude Code, remove
  `"onFailure"` from `.claude/settings.json` if the file is rejected.
- `MultiEdit` is listed in the matchers for older versions that have it; it is harmless where
  the tool does not exist.
## What has and has not been tested

Checked with Claude Code 2.1.334:

- `claude plugin validate ./plugin` and `claude plugin validate .` both pass, including with
  `--strict`;
- `claude plugin marketplace add` followed by `claude plugin install
  merge-by-proof@merge-by-proof` installs and enables the plugin, and `claude plugin details`
  lists its seven skills and four hooks (about 600 tokens of always-on context).

Not yet observed: the hooks firing inside a live session. They are tested by feeding the
handlers the JSON the hooks reference documents and checking the JSON they return
(`tests/test_hooks.py`), and by invoking them through a shell the way a command hook is run.
Confirming it takes two minutes: run `/hooks`, then ask the agent to change a `.spec.dfy` file
and check that you are prompted.

The validator notes that the plugin has no licence file. That only matters for submitting it
to a plugin directory, and choosing a licence is the repository owner's call.
