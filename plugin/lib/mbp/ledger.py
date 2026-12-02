"""The trust ledger: what was proved, what was only tested, what nobody checked, and whether a
change may merge without a human reading the code.

The verdict is deliberately conservative. A change is ELIGIBLE only when all of these hold:

  1. every module's checker accepts it, with no escape hatches in the source;
  2. no specification, readback or checking configuration changed;
  3. every changed file belongs to the implementation of a module in an eligible tier;
  4. every readback still matches its specification.

Anything else is REVIEW REQUIRED, with the reason. A proof says the code matches the
specification. It says nothing about files it does not cover, and nothing about whether the
specification is the one you wanted.
"""

import os
import re
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import explain, textscan, verify
from .config import Config, Module, STATE_DIR


# ---------------------------------------------------------------- git

def git(cfg: Config, *args: str) -> Tuple[int, str]:
    try:
        proc = subprocess.run(["git"] + list(args), cwd=cfg.root, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, errors="replace")
        return proc.returncode, proc.stdout
    except (FileNotFoundError, PermissionError):
        return 127, ""


def _commit(cfg: Config, ref: str) -> Optional[str]:
    rc, out = git(cfg, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    return out.strip() if rc == 0 and out.strip() else None


def resolve_base(cfg: Config, explicit: Optional[str] = None) -> Optional[str]:
    """First of: --base, $MBP_BASE_REF, the pull request's base, config, then common defaults."""
    candidates = [explicit, os.environ.get("MBP_BASE_REF")]
    if os.environ.get("GITHUB_BASE_REF"):
        candidates.append("origin/" + os.environ["GITHUB_BASE_REF"])
    candidates += [cfg.base_ref, "origin/HEAD", "origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        if ref and not set(ref) <= set("0") and _commit(cfg, ref):
            return ref
    return None


def changed_files(cfg: Config, base: Optional[str]) -> Dict[str, str]:
    """Paths that differ from the merge base with `base`, including uncommitted and untracked
    files. With no base, every file counts as new."""
    changes: Dict[str, str] = {}
    head = _commit(cfg, "HEAD")
    if base and head:
        rc, out = git(cfg, "merge-base", base, "HEAD")
        start = out.strip() if rc == 0 and out.strip() else base
        rc, out = git(cfg, "diff", "--name-status", "--no-renames", start)
        for line in out.split("\n"):
            parts = line.split("\t")
            if len(parts) >= 2:
                changes[parts[-1]] = parts[0][:1]
    else:
        rc, out = git(cfg, "ls-files")
        for path in out.split("\n"):
            if path:
                changes[path] = "A"
    rc, out = git(cfg, "ls-files", "--others", "--exclude-standard")
    for path in out.split("\n"):
        if path:
            changes[path] = "A"
    # The tool's own cache is never part of a change.
    return {p: s for p, s in changes.items() if not p.startswith(STATE_DIR + "/")}


def uncommitted(cfg: Config) -> List[str]:
    """Paths that differ from HEAD (staged, unstaged or untracked)."""
    rc, out = git(cfg, "status", "--porcelain", "--untracked-files=all", "--no-renames")
    return [line[3:].strip().strip('"') for line in out.split("\n") if len(line) > 3]


# ---------------------------------------------------------------- readback

_STAMP = re.compile(r"spec-sha256:\s*`?([0-9a-f]{64})`?")
_REF = re.compile(r"`([^`]+)`")
_DECL = {
    "dafny": re.compile(r"\b(?:lemma|method|function|predicate|const)\b(?:\s*\{[^}]*\})*\s+([A-Za-z_][\w']*)"),
    "lean": re.compile(r"\b(?:theorem|lemma|def|abbrev|structure|inductive)\s+([^\s:({\[]+)"),
    "js": re.compile(r"\b(?:test|it)\s*\(\s*[\"'`]([^\"'`]+)[\"'`]"),
}


def declared_names(cfg: Config, m: Module) -> set:
    names = set()
    for rel in cfg.files(m, "spec") + cfg.files(m, "impl"):
        lang = textscan.language_of(rel)
        regex = _DECL.get(lang)
        if not regex:
            continue
        try:
            with open(cfg.abspath(rel), "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if lang != "js":
            text = textscan.strip_comments(text, lang)
        for name in regex.findall(text):
            names.add(name)
            names.add(name.split(".")[-1])
    return names


def check_readback(cfg: Config, m: Module) -> Dict:
    """Is the plain-language reading of the specification still about this specification?"""
    if not m.readback:
        return {"status": "none", "dangling": []}
    rel = m.under_root(m.readback)
    try:
        with open(cfg.abspath(rel), "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return {"status": "missing", "dangling": [], "path": rel}
    stamp = _STAMP.search(text)
    current = verify.spec_hash(cfg, m)
    status = "unstamped" if not stamp else ("fresh" if stamp.group(1) == current else "stale")
    declared = declared_names(cfg, m)
    dangling = []
    for line in text.split("\n"):
        if "hecked by" not in line:
            continue
        for ref in _REF.findall(line.split("hecked by", 1)[1]):
            if ref not in declared and ref.split(".")[-1] not in declared:
                dangling.append(ref)
    return {"status": status, "dangling": dangling, "path": rel, "expected": current}


# ---------------------------------------------------------------- ledger

@dataclass
class Ledger:
    verdict: str                               # eligible | review-required | blocked | unverified
    base: Optional[str]
    base_sha: Optional[str]
    head_sha: Optional[str]
    results: List[verify.ModuleResult]
    changes: List[Dict] = field(default_factory=list)
    readbacks: Dict[str, Dict] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)
    blockers: List[str] = field(default_factory=list)
    trusted: List[Dict] = field(default_factory=list)

    def as_dict(self):
        return {
            "verdict": self.verdict, "base": self.base, "base_sha": self.base_sha,
            "head_sha": self.head_sha, "reasons": self.reasons, "blockers": self.blockers,
            "modules": [r.as_dict() for r in self.results], "changes": self.changes,
            "readbacks": self.readbacks, "trusted": self.trusted,
        }


def build(cfg: Config, base: Optional[str] = None, use_cache: bool = False,
          results: Optional[List[verify.ModuleResult]] = None) -> Ledger:
    base = resolve_base(cfg, base)
    results = results if results is not None else verify.verify_all(cfg, use_cache=use_cache)
    by_name = {r.module: r for r in results}
    reasons: List[str] = []
    blockers: List[str] = []

    for r in results:
        if r.status == "failed":
            blockers.append("module `%s` does not verify: %s" % (r.module, r.summary or "failed"))
        elif r.status == "unavailable":
            blockers.append("module `%s` was not checked: %s" % (r.module, r.summary))

    if base is None:
        reasons.append("no base branch to compare against, so every file counts as new")

    changes = []
    for path, status in sorted(changed_files(cfg, base).items()):
        cls, module = cfg.classify(path)
        name = module.name if module else ""
        changes.append({"path": path, "status": status, "class": cls, "module": name})
        if cls == "spec":
            reasons.append("specification changed: `%s` (module `%s`)" % (path, name))
        elif cls == "protected":
            reasons.append("checking configuration changed: `%s`" % path)
        elif cls == "learner":
            reasons.append("exercise file changed: `%s`" % path)
        elif cls == "uncovered":
            reasons.append("no proof covers `%s`" % path)
        elif cls == "impl" and module.tier not in cfg.eligible_tiers:
            reasons.append("`%s` is in module `%s`, which is %s, not %s" % (
                path, name, module.tier, " or ".join(cfg.eligible_tiers)))

    readbacks = {}
    for m in cfg.modules:
        info = check_readback(cfg, m)
        readbacks[m.name] = info
        if info["status"] in ("stale", "unstamped", "missing"):
            reasons.append("readback for `%s` is %s: it no longer describes the specification" % (
                m.name, info["status"]))
        for ref in info["dangling"]:
            reasons.append("readback for `%s` cites `%s`, which does not exist" % (m.name, ref))

    unavailable = any(r.status == "unavailable" for r in results)
    failed = any(r.status == "failed" for r in results)
    if failed:
        verdict = "blocked"
    elif unavailable:
        verdict = "unverified"
    elif reasons:
        verdict = "review-required"
    else:
        verdict = "eligible"
    return Ledger(verdict, base, _commit(cfg, base) if base else None, _commit(cfg, "HEAD"),
                  results, changes, readbacks, reasons, blockers, list(cfg.trusted))


MAX_REASONS = 15

VERDICT_LINE = {
    "eligible": "ELIGIBLE. Every change is inside a proved module and no specification changed. "
                "The proofs are the review.",
    "review-required": "REVIEW REQUIRED. Everything verifies, but the proofs do not cover all of "
                       "this change. A person needs to look at the items below.",
    "blocked": "BLOCKED. Something does not verify.",
    "unverified": "UNVERIFIED. A checker was not available, so no verdict was reached.",
}


def render(ledger: Ledger, cfg: Config, failures: bool = True) -> str:
    out = ["## merge-by-proof ledger", "", "**%s**" % VERDICT_LINE[ledger.verdict], ""]
    for item in ledger.blockers:
        out.append("- %s" % item)
    if ledger.verdict in ("review-required", "blocked", "unverified"):
        for item in ledger.reasons[:MAX_REASONS]:
            out.append("- %s" % item)
        if len(ledger.reasons) > MAX_REASONS:
            out.append("- and %d more: see the table of changed files below" % (
                len(ledger.reasons) - MAX_REASONS))
    if ledger.blockers or ledger.reasons:
        out.append("")
    head = (ledger.head_sha or "no commits")[:10]
    if ledger.base:
        out.append("Comparing the working tree at `%s` with `%s` (`%s`)." % (
            head, ledger.base, (ledger.base_sha or "")[:10]))
    else:
        out.append("Working tree at `%s`. No base branch found." % head)

    out += ["", "### Modules", "", "| Module | Tier | Result | Obligations | Judge | Readback |",
            "|---|---|---|---|---|---|"]
    for r in ledger.results:
        result = {"passed": "passed", "failed": "FAILED", "unavailable": "not checked"}[r.status]
        if r.summary:
            result += ": " + r.summary
        if r.cached:
            result += " (cached)"
        passed = sum(1 for o in r.obligations if o.get("outcome") == "passed")
        obligations = "%d/%d" % (passed, len(r.obligations)) if r.obligations else "-"
        readback = ledger.readbacks.get(r.module, {}).get("status", "none")
        out.append("| `%s` | %s | %s | %s | %s | %s |" % (
            r.module, r.tier, result, obligations, r.judge or "-", readback))

    if ledger.changes:
        out += ["", "### Changed files", "", "| File | Change | Class | Module |", "|---|---|---|---|"]
        label = {"A": "added", "M": "modified", "D": "deleted", "T": "type changed"}
        for c in ledger.changes[:200]:
            out.append("| `%s` | %s | %s | %s |" % (
                c["path"], label.get(c["status"], c["status"]), c["class"],
                ("`%s`" % c["module"]) if c["module"] else "-"))
        if len(ledger.changes) > 200:
            out.append("| ... | | | %d more |" % (len(ledger.changes) - 200))

    out += ["", "### What the result rests on", ""]
    judges = sorted({r.judge for r in ledger.results if r.judge})
    for judge in judges:
        out.append("- The checker itself: %s." % judge)
    axioms = sorted({a for r in ledger.results for a in r.permitted_axioms})
    if axioms:
        out.append("- Lean axioms the proofs may use: %s." % ", ".join("`%s`" % a for a in axioms))
    for t in ledger.trusted:
        out.append("- Trusted, not proved: %s. %s" % (t.get("what", "?"), t.get("why", "")))
    for r in ledger.results:
        for note in r.notes:
            out.append("- `%s`: %s" % (r.module, note))
    out.append("- The specifications say what was wanted. No tool checks that.")

    if failures:
        shown = [(r, f) for r in ledger.results for f in r.failures]
        if shown:
            out += ["", "### Failures", ""]
            for r, f in shown[:20]:
                out += ["#### `%s`" % r.module, "", explain.render_failure(f, cfg.root), ""]
            if len(shown) > 20:
                out.append("%d more failures not shown." % (len(shown) - 20))
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- GitHub Actions

def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def github_report(ledger: Ledger, cfg: Config) -> List[str]:
    """Write the job summary and outputs when running in GitHub Actions. Returns annotation
    lines for the caller to print."""
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write(render(ledger, cfg) + "\n")
        except OSError:
            pass
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        try:
            with open(output, "a", encoding="utf-8") as fh:
                fh.write("verdict=%s\n" % ledger.verdict)
        except OSError:
            pass
    lines = []
    for r in ledger.results:
        for f in r.failures[:10]:
            where = ""
            if f.file:
                where = " file=%s" % f.file + (",line=%d" % f.line if f.line else "")
            title = "merge-by-proof: %s (%s)" % (r.module, f.kind)
            lines.append("::error%s,title=%s::%s" % (where, _escape(title), _escape(f.message))
                         if where else "::error title=%s::%s" % (_escape(title), _escape(f.message)))
    return lines
