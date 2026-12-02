"""Claude Code hook handlers.

Each handler reads the hook's JSON from stdin and answers on stdout in the format the hooks
reference describes. In a project with no mbp.json every handler does nothing.

  SessionStart   remember what each module looked like, and tell the agent the rules.
  PreToolUse     an edit to a specification asks the engineer; an escape hatch is refused.
  PostToolUse    after an edit, check the module that changed and report what failed.
  Stop           the turn cannot end while something it changed is unverified, unless the agent
                 says so in a fixed, searchable form.

The hooks make the right thing the easy thing. They are not a security boundary: a shell command
can always be phrased so that a pattern misses it. CI runs the same checks from a clean checkout
and CODEOWNERS guards the specification files. That is where the guarantee comes from.
"""

import glob
import json
import os
import re
import shlex
import sys
import time
from typing import Dict, List, Optional, Tuple

from . import explain, ledger, textscan, verify
from .config import Config, ConfigError, find_root, load, norm

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
PLACEHOLDER_RULES = ("sorry", "admit", "assume")
UNRESOLVED_MARK = "MBP-UNRESOLVED"
# `MBP-UNRESOLVED: <module>: <reason>`, one per line. The module must be named exactly.
_UNRESOLVED_LINE = re.compile(r"MBP-UNRESOLVED:\s*`?([^:`\s]+)`?\s*:\s*\S")

READ_ONLY = {
    "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ag", "wc", "ls", "stat",
    "file", "diff", "cmp", "sha256sum", "shasum", "md5sum", "nl", "od", "xxd", "tree", "realpath",
    "dirname", "basename", "test", "[", "echo", "printf", "dafny", "lake", "lean", "mbp", "bat",
    "true", "false", "pwd", "which", "type", "du", "sort", "uniq", "cut", "jq",
}
GIT_READ_ONLY = {"diff", "log", "show", "status", "blame", "ls-files", "grep", "add", "commit",
                 "rev-parse", "cat-file", "describe", "branch", "fetch", "push", "remote", "tag"}
DEST_LAST = {"cp", "rsync", "install", "ln", "scp"}
WEAKENING_FLAGS = {
    "--allow-warnings": "lets Dafny pass with unproved claims",
    "--allow-axioms": "silences Dafny's warning about assumptions",
    "--inadvisably-no-sandbox": "runs the Lean judge without its sandbox",
    "--no-verify": "skips verification or commit hooks",
}


def _emit(obj: Dict) -> int:
    sys.stdout.write(json.dumps(obj))
    sys.stdout.write("\n")
    return 0


def _load(payload: Dict) -> Optional[Config]:
    root = find_root(payload.get("cwd") or os.getcwd())
    if not root:
        return None
    try:
        return load(root)
    except ConfigError as exc:
        sys.stderr.write("merge-by-proof: %s\n" % exc)
        return None


def _rel(cfg: Config, path: Optional[str], cwd: str) -> Optional[str]:
    """Repo-relative path of `path`, following symlinks. None if it is outside the project."""
    if not path:
        return None
    full = path if os.path.isabs(path) else os.path.join(cwd, path)
    real = os.path.realpath(full)
    root = os.path.realpath(cfg.root)
    if real != root and not real.startswith(root + os.sep):
        return None
    return norm(os.path.relpath(real, root))


# ---------------------------------------------------------------- SessionStart

def session_start(payload: Dict) -> int:
    cfg = _load(payload)
    if not cfg:
        return 0
    state = verify.load_state(cfg)
    sessions = state.setdefault("sessions", {})
    cutoff = time.time() - 7 * 86400
    for sid in [s for s, v in sessions.items() if v.get("at", 0) < cutoff]:
        del sessions[sid]
    sessions[payload.get("session_id", "")] = {
        "at": int(time.time()),
        "baseline": {m.name: verify.module_hash(cfg, m) for m in cfg.modules},
    }
    verify.save_state(cfg, state)

    lines = [
        "This repository uses merge-by-proof. Code here is accepted because a checker proves it "
        "meets a specification, so the specification is the thing a person reviews.",
        "",
        "Rules that hooks enforce:",
        "- Specification files belong to the engineer. Editing one asks them first. Propose the "
        "change and the reason; never weaken a specification to make a proof pass.",
        "- `{:axiom}`, `{:verify false}`, `decreases *`, `axiom`, `native_decide` and similar are "
        "refused. `assume` and `sorry` are allowed while you work and must be gone before you finish.",
        "- After each edit the affected module is checked and failures come back to you.",
        "- You cannot end a turn with a module you changed unverified. If you are stuck, or the "
        "specification looks wrong, say so with a line `%s: <module>: <what is unproved and why>`." % UNRESOLVED_MARK,
        "",
        "Modules:",
    ]
    for m in cfg.modules:
        lines.append("- `%s` (%s, %s): spec %s; implementation %s" % (
            m.name, m.verifier, m.tier,
            ", ".join(m.spec_patterns()) or "none", ", ".join(m.impl_patterns()) or "none"))
    lines += ["", "Commands: `mbp verify`, `mbp explain <module>`, `mbp ledger`, `mbp doctor`."]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------- PreToolUse

def _decide(kind: str, reason: str, context: str = "") -> int:
    out = {"hookEventName": "PreToolUse"}
    if kind:
        out["permissionDecision"] = kind
        out["permissionDecisionReason"] = reason
    if context:
        out["additionalContext"] = context
    return _emit({"hookSpecificOutput": out})


def _new_text(tool: str, tool_input: Dict) -> str:
    if tool == "Write":
        return tool_input.get("content") or ""
    if tool == "Edit":
        return tool_input.get("new_string") or ""
    if tool == "MultiEdit":
        return "\n".join((e or {}).get("new_string") or "" for e in tool_input.get("edits") or [])
    if tool == "NotebookEdit":
        return tool_input.get("new_source") or ""
    return ""


def _guard_edit(cfg: Config, payload: Dict) -> int:
    tool = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or cfg.root
    rel = _rel(cfg, tool_input.get("file_path") or tool_input.get("notebook_path"), cwd)
    if rel is None:
        return 0
    cls, module = cfg.classify(rel)

    if cls == "learner" and os.path.exists(cfg.abspath(rel)):
        return _decide("deny",
                       "merge-by-proof: `%s` is an exercise the engineer is working through. Do "
                       "not write the answer into it. Ask what they have tried, point at the line "
                       "the verifier complains about, and give one hint at a time." % rel)

    if cls in ("spec", "protected"):
        what = ("part of the specification for module `%s`" % module.name) if module else \
            "part of the checking configuration"
        reason = ("merge-by-proof: `%s` is %s. Changing it changes what the code is required to "
                  "do, which is the engineer's decision. Approve only if that is what you intend."
                  % (rel, what))
        if cfg.spec_edits == "deny":
            return _decide("deny", reason + " This project does not allow agents to edit these "
                           "files: describe the change you propose and why.")
        return _decide("ask", reason)

    if cls == "impl" and module:
        findings = textscan.scan_text(_new_text(tool, tool_input), rel)
        forbidden = [f for f in findings if f.severity == "forbidden"]
        if forbidden:
            detail = "; ".join("%s (%s)" % (f.rule, f.why) for f in forbidden[:4])
            return _decide("deny",
                           "merge-by-proof: this edit to `%s` would make the check pass without a "
                           "proof: %s If the obligation cannot be proved, say which one and why. "
                           "The engineer decides whether the specification should change." % (rel, detail))
        placeholders = [f for f in findings if f.severity == "placeholder"]
        if placeholders:
            names = ", ".join(sorted({f.rule for f in placeholders}))
            return _decide("", "", "merge-by-proof: this edit contains %s. That is fine while you "
                           "work. Module `%s` will not verify, and the turn cannot end, until it is "
                           "replaced by a proof." % (names, module.name))
    return 0


def split_segments(command: str) -> List[str]:
    """Split a shell command line into simple commands. Quotes are respected; the rest is a
    best-effort approximation of shell syntax."""
    segments, buf, quote, i = [], [], "", 0
    while i < len(command):
        c = command[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < len(command):
                buf.append(command[i + 1])
                i += 1
            elif c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == "\\" and i + 1 < len(command):
            buf.append(c + command[i + 1])
            i += 1
        elif c in ";\n|&()`":
            segments.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    segments.append("".join(buf))
    return [s.strip() for s in segments if s.strip()]


_REDIRECT = re.compile(r"(?:\d*>>?|&>>?|>\|)\s*(\"[^\"]*\"|'[^']*'|[^\s;&|<>]+)")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _guarded_paths(cfg: Config) -> List[str]:
    pats = cfg.protected_patterns() + list(cfg.learner_owned)
    for m in cfg.modules:
        pats += m.spec_patterns()
    return cfg.expand(pats)


def _hits(cfg: Config, token: str, cwd: str, guarded: List[str]) -> List[str]:
    """Guarded files that a command-line token names, directly, by glob or by directory."""
    if "=" in token and token.startswith("-"):
        token = token.split("=", 1)[1]
    if token.startswith("of="):
        token = token[3:]
    if not token or token.startswith("-"):
        return []
    full = token if os.path.isabs(token) else os.path.join(cwd, token)
    candidates = glob.glob(full, recursive=True) if any(ch in token for ch in "*?[") else [full]
    found = []
    for cand in candidates[:200]:
        rel = _rel(cfg, cand, cwd)
        if rel is None:
            continue
        if rel == "":
            found.extend(guarded[:3])
            continue
        cls, _ = cfg.classify(rel)
        if cls in ("spec", "protected", "learner"):
            found.append(rel)
        elif os.path.isdir(cfg.abspath(rel)):
            found.extend(g for g in guarded if g.startswith(rel + "/"))
    return found


def bash_concerns(cfg: Config, command: str, cwd: str) -> List[str]:
    """Reasons a shell command deserves the engineer's eye. Empty means none were found."""
    concerns: List[str] = []
    guarded = _guarded_paths(cfg)
    cur = cwd
    for segment in split_segments(command):
        for target in _REDIRECT.findall(segment):
            for rel in _hits(cfg, target.strip("\"'"), cur, guarded):
                concerns.append("writes to `%s`" % rel)
        try:
            tokens = shlex.split(_REDIRECT.sub(" ", segment), posix=True)
        except ValueError:
            tokens = segment.split()
        while tokens and _ASSIGN.match(tokens[0]):
            tokens = tokens[1:]
        if not tokens:
            continue
        cmd = os.path.basename(tokens[0])
        args = tokens[1:]
        if cmd == "cd":
            if args:
                cur = args[0] if os.path.isabs(args[0]) else os.path.normpath(os.path.join(cur, args[0]))
            continue
        for flag, why in WEAKENING_FLAGS.items():
            if any(a == flag or a.startswith(flag + "=") for a in args) and cmd in ("dafny", "lake", "git"):
                concerns.append("uses `%s`, which %s" % (flag, why))

        if cmd in READ_ONLY:
            continue
        if cmd == "git" and (not args or args[0] in GIT_READ_ONLY):
            continue
        if cmd == "sed" and not any(a == "--in-place" or re.match(r"^-[a-zA-Z]*i", a) for a in args):
            continue
        if cmd == "find" and not any(a in ("-delete", "-exec", "-execdir", "-ok") for a in args):
            continue
        targets = args[-1:] if cmd in DEST_LAST else args
        for token in targets:
            for rel in _hits(cfg, token, cur, guarded):
                concerns.append("`%s` may modify `%s`" % (cmd, rel))
    seen, unique = set(), []
    for c in concerns:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


def _guard_bash(cfg: Config, payload: Dict) -> int:
    command = (payload.get("tool_input") or {}).get("command") or ""
    concerns = bash_concerns(cfg, command, payload.get("cwd") or cfg.root)
    if not concerns:
        return 0
    reason = ("merge-by-proof: this command %s. Specification files and the checking "
              "configuration are the engineer's to change." % "; ".join(concerns[:5]))
    return _decide("deny" if cfg.spec_edits == "deny" else "ask", reason)


def pre_tool_use(payload: Dict) -> int:
    cfg = _load(payload)
    if not cfg:
        return 0
    tool = payload.get("tool_name", "")
    if tool in EDIT_TOOLS:
        return _guard_edit(cfg, payload)
    if tool == "Bash":
        return _guard_bash(cfg, payload)
    return 0


# ---------------------------------------------------------------- PostToolUse

def _only_placeholders(res: verify.ModuleResult) -> bool:
    return bool(res.failures) and all(
        f.kind == "cheat" and f.message.split(":", 1)[0] in PLACEHOLDER_RULES for f in res.failures)


def _report(cfg: Config, results: List[verify.ModuleResult], limit: int = 3) -> str:
    parts = []
    for res in results:
        parts.append("### `%s` does not verify (%s)" % (res.module, res.summary or res.judge))
        for failure in res.failures[:limit]:
            parts += ["", explain.render_failure(failure, cfg.root)]
        if len(res.failures) > limit:
            parts += ["", "%d more. Run `mbp explain %s` for all of them." % (
                len(res.failures) - limit, res.module)]
        parts.append("")
    return "\n".join(parts).strip()


def post_tool_use(payload: Dict) -> int:
    cfg = _load(payload)
    if not cfg:
        return 0
    tool = payload.get("tool_name", "")
    cwd = payload.get("cwd") or cfg.root
    state = verify.load_state(cfg)
    session = state.get("sessions", {}).get(payload.get("session_id", ""), {})
    seen = dict(session.get("seen") or session.get("baseline") or {})

    modules = []
    if tool in EDIT_TOOLS:
        tool_input = payload.get("tool_input") or {}
        rel = _rel(cfg, tool_input.get("file_path") or tool_input.get("notebook_path"), cwd)
        cls, module = cfg.classify(rel) if rel is not None else ("uncovered", None)
        if module and cls in ("spec", "impl"):
            modules = [module]
    elif tool in ("Bash", "REPL"):
        # A command or a Code Mode script may have changed files. Check what moved since last look.
        modules = [m for m in cfg.modules if seen.get(m.name) not in (None, verify.module_hash(cfg, m))]
    if not modules:
        return 0

    results, skipped = [], []
    for m in modules:
        if not m.fast:
            skipped.append(m.name)
            continue
        results.append(verify.verify_module(cfg, m, use_cache=True, counterexamples=True, fast=True))
        seen[m.name] = verify.module_hash(cfg, m)

    state = verify.load_state(cfg)
    sid = payload.get("session_id", "")
    state.setdefault("sessions", {}).setdefault(sid, {"at": int(time.time())})["seen"] = seen
    verify.save_state(cfg, state)

    failed = [r for r in results if r.status == "failed" and not _only_placeholders(r)]
    notes = []
    for r in results:
        if r.status == "passed":
            notes.append("merge-by-proof: `%s` verifies (%s; %s)." % (r.module, r.summary, r.judge))
        elif r.status == "unavailable":
            notes.append("merge-by-proof: `%s` was not checked here: %s. CI will check it." % (
                r.module, r.summary))
        elif _only_placeholders(r):
            where = ", ".join("%s:%s" % (f.file, f.line) for f in r.failures[:6])
            notes.append("merge-by-proof: `%s` still has unproved placeholders at %s. The turn "
                         "cannot end until they are gone." % (r.module, where))
    for name in skipped:
        notes.append("merge-by-proof: `%s` is too slow to check on every edit. Run `mbp verify %s` "
                     "before you finish." % (name, name))

    out: Dict = {}
    if failed:
        out["decision"] = "block"
        out["reason"] = (
            "merge-by-proof: the change does not verify.\n\n" + _report(cfg, failed) +
            "\n\nFix the code or the proof. Do not weaken the specification. If the specification "
            "looks wrong, stop and tell the engineer what you found.")
    if notes:
        out["hookSpecificOutput"] = {"hookEventName": "PostToolUse",
                                     "additionalContext": "\n".join(notes)}
    return _emit(out) if out else 0


# ---------------------------------------------------------------- Stop

def stop(payload: Dict) -> int:
    cfg = _load(payload)
    if not cfg:
        return 0
    state = verify.load_state(cfg)
    session = state.get("sessions", {}).get(payload.get("session_id", ""))
    baseline = session.get("baseline") if session else None
    dirty_paths = None if baseline is not None else set(ledger.uncommitted(cfg))

    to_check = []
    for m in cfg.modules:
        digest = verify.module_hash(cfg, m)
        entry = state.get("modules", {}).get(m.name, {})
        if entry.get("hash") == digest and entry.get("status") == "passed":
            continue
        if baseline is not None:
            if baseline.get(m.name) == digest:
                continue          # this session did not touch it
        elif not (set(cfg.files(m, "all")) & dirty_paths):
            continue              # no baseline recorded: fall back to "differs from HEAD"
        to_check.append(m)
    if not to_check:
        return 0

    results = [verify.verify_module(cfg, m, use_cache=False, counterexamples=True) for m in to_check]
    failed = [r for r in results if r.status == "failed"]
    if not failed:
        return 0

    admitted = set(_UNRESOLVED_LINE.findall(payload.get("last_assistant_message") or ""))
    if all(r.module in admitted for r in failed):
        return 0   # the agent has said, in a form the engineer can search for, what is unproved

    reason = (
        "merge-by-proof: you changed these modules and they do not verify, so the work is not "
        "done.\n\n" + _report(cfg, failed) +
        "\n\nFix the code or the proof. If you cannot, or you believe the specification itself is "
        "wrong, do not weaken it, add an assumption or delete an obligation. Stop and say so: end "
        "your reply with one line per module, `%s: <module>: <what is unproved and why>`."
        % UNRESOLVED_MARK)
    return _emit({"decision": "block", "reason": reason})


# ---------------------------------------------------------------- dispatch

HANDLERS = {
    "session-start": session_start,
    "pre-tool-use": pre_tool_use,
    "post-tool-use": post_tool_use,
    "stop": stop,
}


def main(event: str) -> int:
    handler = HANDLERS.get(event)
    if handler is None:
        sys.stderr.write("mbp hook: unknown event %r\n" % event)
        return 1
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        payload = {}
    try:
        return handler(payload if isinstance(payload, dict) else {})
    except Exception as exc:   # a broken hook must say so plainly, not half-answer
        sys.stderr.write("merge-by-proof hook %s failed: %s: %s\n" % (event, type(exc).__name__, exc))
        # A guard that cannot run must not wave the action through. The others fail open:
        # CI is the backstop, and trapping a session behind a tool bug helps nobody.
        return 1 if event == "pre-tool-use" else 0
