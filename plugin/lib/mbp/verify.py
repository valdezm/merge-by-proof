"""Run the right checker for each module and report what it said.

Three checkers, in decreasing strength:

  dafny     `dafny verify`, then `dafny audit`. Warnings are errors, so an unproved claim fails.
  lean      `lake comparator` judges the solution against the protected challenge file. Modules
            without a challenge are built and their named theorems checked for axioms.
  command   any test command. Passing means "tested", never "proved".

A module passes only if its checker accepts it AND the source scan finds no way the result was
obtained without proof.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import explain, textscan
from .config import Config, Module, STATE_DIR
from .explain import Failure

STANDARD_AXIOMS = ["propext", "Quot.sound", "Classical.choice"]


@dataclass
class ModuleResult:
    module: str
    verifier: str
    tier: str
    status: str                      # passed | failed | unavailable
    summary: str = ""
    judge: str = ""
    failures: List[Failure] = field(default_factory=list)
    obligations: List[Dict] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    permitted_axioms: List[str] = field(default_factory=list)
    duration: float = 0.0
    cached: bool = False
    output_tail: str = ""

    def as_dict(self):
        return {
            "module": self.module, "verifier": self.verifier, "tier": self.tier,
            "status": self.status, "summary": self.summary, "judge": self.judge,
            "failures": [f.as_dict() for f in self.failures], "obligations": self.obligations,
            "notes": self.notes, "permitted_axioms": self.permitted_axioms,
            "duration": round(self.duration, 2), "cached": self.cached,
        }


# ---------------------------------------------------------------- processes

def run(cmd: List[str], cwd: str, timeout: Optional[int]) -> Tuple[Optional[int], str, bool]:
    """Return (exit code, combined output, timed out). Exit code is None if the tool is missing."""
    try:
        proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, text=True, errors="replace")
        return proc.returncode, proc.stdout or "", False
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return 124, out, True
    except (FileNotFoundError, PermissionError):
        return None, "", False


def find_tool(name: str) -> Optional[str]:
    override = os.environ.get("MBP_" + name.upper())
    if override:
        return override if (os.path.isfile(override) or shutil.which(override)) else None
    return shutil.which(name)


_VERSIONS: Dict[Tuple[str, str], Tuple[bool, str]] = {}


def tool_version(tool: str, cwd: str) -> Tuple[bool, str]:
    """(works, version or reason). Cached per process."""
    key = (tool, cwd)
    if key not in _VERSIONS:
        rc, out, timed_out = run([tool, "--version"], cwd, 180)
        text = out.strip().split("\n")
        if rc == 0 and text and text[-1].strip():
            _VERSIONS[key] = (True, text[-1].strip())
        else:
            errors = [l.strip() for l in text if l.startswith("error:")] or \
                     [l.strip() for l in text if "could not" in l.lower() or "not found" in l.lower()]
            reason = "timed out" if timed_out else ((errors[0] if errors else text[-1].strip())[:300] or "did not run")
            _VERSIONS[key] = (False, reason)
    return _VERSIONS[key]


def _tail(text: str, lines: int = 30) -> str:
    return "\n".join(text.strip().split("\n")[-lines:])


# ---------------------------------------------------------------- cache

def _state_path(cfg: Config) -> str:
    return os.path.join(cfg.root, STATE_DIR, "state.json")


def load_state(cfg: Config) -> Dict:
    try:
        with open(_state_path(cfg), "r", encoding="utf-8") as fh:
            state = json.load(fh)
            return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(cfg: Config, state: Dict) -> None:
    path = _state_path(cfg)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix="state.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        pass   # the cache is an optimisation; never fail a check because of it


def module_hash(cfg: Config, m: Module) -> str:
    """Hash of everything that determines a module's result: its config entry and its files."""
    h = hashlib.sha256()
    entry = next((e for e in cfg.raw.get("modules", []) if e.get("name") == m.name), {})
    h.update(json.dumps(entry, sort_keys=True).encode("utf-8"))
    for rel in cfg.files(m, "all"):
        h.update(b"\0" + rel.encode("utf-8") + b"\0")
        try:
            with open(cfg.abspath(rel), "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()


def spec_hash(cfg: Config, m: Module) -> str:
    """Hash of a module's specification files, excluding the readback that describes them.

    File names are taken relative to the module's root, so the hash does not change when the
    project is moved or the module is listed by a config higher up the tree."""
    h = hashlib.sha256()
    readback = m.under_root(m.readback) if m.readback else None
    for rel in cfg.files(m, "spec"):
        if rel == readback:
            continue
        inside = os.path.relpath(rel, m.root).replace(os.sep, "/") if m.root else rel
        h.update(b"\0" + inside.encode("utf-8") + b"\0")
        try:
            with open(cfg.abspath(rel), "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()


def is_dirty(cfg: Config, m: Module, state: Optional[Dict] = None) -> bool:
    """True unless the module's current contents are recorded as having passed."""
    state = load_state(cfg) if state is None else state
    entry = state.get("modules", {}).get(m.name, {})
    return not (entry.get("status") == "passed" and entry.get("hash") == module_hash(cfg, m))


# ---------------------------------------------------------------- scan

def _lean_module_name(m: Module, rel: str) -> str:
    inside = os.path.relpath(rel, m.root) if m.root else rel
    return inside[:-len(".lean")].replace(os.sep, ".").replace("/", ".")


def _comparator_config(cfg: Config, m: Module) -> Dict:
    if not m.comparator:
        return {}
    try:
        with open(cfg.abspath(m.under_root(m.comparator)), "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def scan_module(cfg: Config, m: Module) -> List[textscan.Finding]:
    """Source scan over a module's spec and impl files."""
    challenge_file = None
    if m.verifier == "lean":
        challenge = _comparator_config(cfg, m).get("challenge_module")
        if challenge:
            challenge_file = m.under_root(challenge.replace(".", "/") + ".lean")
    findings = []
    for rel in cfg.files(m, "spec") + cfg.files(m, "impl"):
        # In a Lean challenge file, `sorry` marks a hole to be filled. It is not a proof.
        skip = ("sorry", "admit") if rel == challenge_file else ()
        findings.extend(textscan.scan_file(cfg.abspath(rel), rel, skip_rules=skip))
    return findings


# ---------------------------------------------------------------- dafny

def _verify_dafny(cfg: Config, m: Module, timeout: int, counterexamples: bool) -> ModuleResult:
    res = ModuleResult(m.name, m.verifier, m.tier, "unavailable")
    dafny = find_tool("dafny")
    if not dafny:
        res.summary = "dafny is not installed here"
        return res
    ok, version = tool_version(dafny, cfg.root)
    if not ok:
        res.summary = "dafny did not start: " + version
        return res
    res.judge = "dafny " + version.split("+")[0]

    if m.entry:
        files = [m.under_root(e) for e in m.entry]
    else:
        files = [f for f in cfg.files(m, "spec") + cfg.files(m, "impl") if f.endswith(".dfy")]
    if not files:
        res.status, res.summary = "failed", "no .dfy files matched"
        res.failures.append(Failure("error", "module %s matches no Dafny files" % m.name))
        return res

    batches = [[f] for f in files] if m.separate else [files]
    verified = errors = 0
    outputs = []
    for batch in batches:
        fd, csv_path = tempfile.mkstemp(prefix="mbp-dafny-", suffix=".csv")
        os.close(fd)
        try:
            cmd = [dafny, "verify", "--show-snippets:false",
                   "--log-format", "csv;LogFileName=" + csv_path]
            if counterexamples:
                cmd.append("--extract-counterexample")
            cmd += m.args + batch
            rc, out, timed_out = run(cmd, cfg.root, timeout)
            outputs.append(out)
            parsed = explain.parse_dafny(out)
            res.failures.extend(parsed["failures"])
            verified += parsed["verified"] or 0
            errors += parsed["errors"] or 0
            res.obligations.extend(explain.parse_dafny_csv(csv_path))
            if timed_out:
                res.failures.append(Failure("timeout", "dafny verify did not finish in %ss" % timeout))
            elif rc != 0 and not parsed["failures"]:
                res.failures.append(Failure("error", "dafny verify exited with code %s" % rc,
                                            detail=_tail(out)))
            if rc == 0 and not timed_out:
                # Verification passed. Ask Dafny what the result rests on.
                rc2, out2, _ = run([dafny, "audit"] + batch, cfg.root, timeout)
                res.failures.extend(explain.parse_dafny_audit(out2))
        finally:
            try:
                os.remove(csv_path)
            except OSError:
                pass

    res.output_tail = _tail("\n".join(outputs))
    res.summary = "%d verified, %d error%s" % (verified, errors, "" if errors == 1 else "s")
    res.status = "failed" if res.failures else "passed"
    return res


# ---------------------------------------------------------------- lean

def _sandbox_mode(cfg: Config) -> str:
    return os.environ.get("MBP_LEAN_SANDBOX") or cfg.lean_sandbox


def _verify_lean(cfg: Config, m: Module, timeout: int) -> ModuleResult:
    res = ModuleResult(m.name, m.verifier, m.tier, "unavailable")
    lake = find_tool("lake")
    root = cfg.abspath(m.root) if m.root else cfg.root
    if not lake:
        res.summary = "lake (Lean) is not installed here"
        return res
    ok, version = tool_version(lake, root)
    if not ok:
        res.summary = "lake did not start: " + version
        return res

    comparator = _comparator_config(cfg, m)
    if m.comparator and not comparator:
        res.status, res.summary = "failed", "comparator config is missing or not valid JSON"
        res.failures.append(Failure("error", "cannot read " + m.under_root(m.comparator)))
        return res

    if comparator:
        return _lean_comparator(cfg, m, res, lake, root, version, comparator, timeout)
    return _lean_build(cfg, m, res, lake, root, version, timeout)


def _lean_build_step(cfg, m, res, lake, root, timeout, challenge_file=None) -> bool:
    """Build the module's own Lean files. Returns True if the build succeeded cleanly."""
    files = [f for f in cfg.files(m, "spec") + cfg.files(m, "impl") if f.endswith(".lean")]
    modules = [_lean_module_name(m, f) for f in files]
    targets = m.targets or ["+" + name for name in modules]
    rc, out, timed_out = run([lake, "build"] + targets, root, timeout)
    res.output_tail = _tail(out)
    parsed = explain.parse_lean(out)
    own = {os.path.relpath(f, m.root) if m.root else f for f in files}
    for failure in parsed["failures"]:
        if failure.kind == "placeholder" and (failure.file == challenge_file or failure.file not in own):
            continue   # a hole in the challenge, or a file that belongs to another module
        if failure.file:
            failure.file = m.under_root(failure.file)
        res.failures.append(failure)
    if timed_out:
        res.failures.append(Failure("timeout", "lake build did not finish in %ss" % timeout))
    elif rc != 0 and not res.failures:
        res.failures.append(Failure("error", "lake build failed (exit %s)" % rc, detail=_tail(out)))
    return rc == 0 and not res.failures


def _lean_comparator(cfg, m, res, lake, root, version, comparator, timeout) -> ModuleResult:
    mode = _sandbox_mode(cfg)
    res.permitted_axioms = list(comparator.get("permitted_axioms", []))
    names = list(comparator.get("theorem_names", []))
    challenge_file = comparator.get("challenge_module", "").replace(".", "/") + ".lean"
    res.obligations = [{"name": n, "outcome": "failed"} for n in names]

    # Build first: errors read better from the compiler than from the judge, and files beside
    # the challenge and solution (examples, the specification itself) get checked too.
    res.judge = "lake build (%s)" % version
    if not _lean_build_step(cfg, m, res, lake, root, timeout, challenge_file):
        res.status, res.summary = "failed", "does not build"
        return res

    def attempt(sandboxed: bool):
        cmd = [lake, "comparator", "--config", m.comparator]
        if not sandboxed:
            cmd.append("--inadvisably-no-sandbox")
        return run(cmd, root, timeout)

    sandboxed = mode != "off" and shutil.which(os.environ.get("COMPARATOR_BWRAP", "bwrap")) is not None
    if mode == "require" and not sandboxed:
        res.status, res.summary = "failed", "sandbox required but bwrap is not installed"
        res.failures.append(Failure("sandbox", "lean.sandbox is `require` and bwrap was not found"))
        return res
    rc, out, timed_out = attempt(sandboxed)
    if sandboxed and rc != 0 and "bwrap:" in out and "Building " not in out:
        # The sandbox itself could not start (commonly: unprivileged user namespaces are disabled).
        if mode == "require":
            res.status, res.summary = "failed", "sandbox required but could not start"
            res.failures.append(Failure("sandbox", "bwrap could not start", detail=_tail(out, 8)))
            return res
        sandboxed = False
        rc, out, timed_out = attempt(False)

    res.judge = "lake comparator, %s (%s)" % ("sandboxed" if sandboxed else "no sandbox", version)
    if not sandboxed:
        res.notes.append("Lean judge ran without its sandbox. Fine for a trusted checkout; "
                         "CI should run it sandboxed.")
    res.output_tail = _tail(out)
    if "unknown command" in out and "comparator" in out:
        res.status, res.summary = "failed", "this Lean toolchain has no `lake comparator` (needs 4.35 or later)"
        res.failures.append(Failure("error", res.summary))
        return res

    accepted = rc == 0 and "Your solution is okay" in out
    if not accepted:
        for failure in explain.parse_lean(out)["failures"]:
            if failure.kind == "placeholder":
                continue   # already judged by the build step; the verdict line says what matters
            if failure.file:
                failure.file = m.under_root(failure.file)
            res.failures.append(failure)
        if timed_out:
            res.failures.append(Failure("timeout", "lake comparator did not finish in %ss" % timeout))
        elif not res.failures:
            res.failures.append(Failure("error", "lake comparator rejected the solution (exit %s)" % rc,
                                        detail=_tail(out)))
    res.obligations = [{"name": n, "outcome": "passed" if accepted else "failed"} for n in names]
    res.status = "passed" if accepted and not res.failures else "failed"
    res.summary = ("%d theorem(s) match the challenge; kernel accepts" % len(names)) if res.status == "passed" \
        else "rejected"
    return res


def _lean_build(cfg, m, res, lake, root, version, timeout) -> ModuleResult:
    res.judge = "lake build + axiom check (%s)" % version
    res.permitted_axioms = list(STANDARD_AXIOMS)
    files = [f for f in cfg.files(m, "spec") + cfg.files(m, "impl") if f.endswith(".lean")]
    modules = [_lean_module_name(m, f) for f in files]
    built = _lean_build_step(cfg, m, res, lake, root, timeout)

    if built and m.theorems:
        fd, check = tempfile.mkstemp(prefix="mbp-axioms-", suffix=".lean")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("".join("import %s\n" % name for name in modules))
            fh.write("".join("#print axioms %s\n" % t for t in m.theorems))
        try:
            rc2, out2, _ = run([lake, "env", "lean", "--json", check], root, timeout)
        finally:
            try:
                os.remove(check)
            except OSError:
                pass
        checked = explain.parse_lean_json(out2)
        for theorem in m.theorems:
            if theorem not in checked["axioms"]:
                res.failures.append(Failure("error", "no theorem named %s was found" % theorem,
                                            detail=_tail(out2, 12)))
                res.obligations.append({"name": theorem, "outcome": "failed"})
                continue
            extra = [a for a in checked["axioms"][theorem] if a not in STANDARD_AXIOMS]
            if extra:
                res.failures.append(Failure("forbidden-axiom",
                                            "%s depends on %s" % (theorem, ", ".join(extra))))
            res.obligations.append({"name": theorem, "outcome": "failed" if extra else "passed"})

    res.status = "failed" if res.failures else "passed"
    res.summary = ("built; %d theorem(s) use only standard axioms" % len(m.theorems)) \
        if res.status == "passed" else "failed"
    return res


# ---------------------------------------------------------------- command

def _verify_command(cfg: Config, m: Module, timeout: int) -> ModuleResult:
    res = ModuleResult(m.name, m.verifier, m.tier, "unavailable")
    root = cfg.abspath(m.root) if m.root else cfg.root
    res.judge = " ".join(m.command)
    if m.setup and not (m.setup_marker and os.path.exists(os.path.join(root, m.setup_marker))):
        rc, out, timed_out = run(m.setup, root, timeout)
        if rc is None:
            res.summary = "setup command not found: " + m.setup[0]
            return res
        if rc != 0:
            res.summary = "setup failed: " + " ".join(m.setup)
            res.output_tail = _tail(out)
            return res
    rc, out, timed_out = run(m.command, root, timeout)
    if rc is None:
        res.summary = "command not found: " + m.command[0]
        return res
    res.output_tail = _tail(out)
    if timed_out:
        res.failures.append(Failure("timeout", "test command did not finish in %ss" % timeout))
    elif rc != 0:
        res.failures.extend(explain.parse_test_output(out))
    res.status = "failed" if res.failures else "passed"
    res.summary = "tests pass" if res.status == "passed" else "tests fail"
    return res


# ---------------------------------------------------------------- entry points

def verify_module(cfg: Config, m: Module, use_cache: bool = True, counterexamples: bool = False,
                  fast: bool = False) -> ModuleResult:
    state = load_state(cfg)
    digest = module_hash(cfg, m)
    entry = state.get("modules", {}).get(m.name, {})
    if use_cache and entry.get("hash") == digest and entry.get("status") == "passed":
        return ModuleResult(m.name, m.verifier, m.tier, "passed", summary=entry.get("summary", ""),
                            judge=entry.get("judge", ""), obligations=entry.get("obligations", []),
                            notes=entry.get("notes", []),
                            permitted_axioms=entry.get("permitted_axioms", []), cached=True)

    timeout = min(m.timeout, cfg.fast_timeout) if fast else m.timeout
    started = time.time()
    if m.verifier == "dafny":
        res = _verify_dafny(cfg, m, timeout, counterexamples)
    elif m.verifier == "lean":
        res = _verify_lean(cfg, m, timeout)
    else:
        res = _verify_command(cfg, m, timeout)
    res.duration = time.time() - started

    if res.status != "unavailable":
        for finding in scan_module(cfg, m):
            if finding.severity == "note":
                res.notes.append("%s:%d: %s" % (finding.path, finding.line, finding.why))
            else:
                res.failures.append(Failure("cheat", "%s: %s" % (finding.rule, finding.why),
                                            file=finding.path, line=finding.line,
                                            detail=finding.text))
        if res.failures:
            res.status = "failed"

    if res.status in ("passed", "failed"):
        state = load_state(cfg)
        state.setdefault("modules", {})[m.name] = {
            "hash": digest, "status": res.status, "summary": res.summary, "judge": res.judge,
            "obligations": res.obligations, "notes": res.notes,
            "permitted_axioms": res.permitted_axioms, "at": int(time.time()),
        }
        save_state(cfg, state)
    return res


def verify_all(cfg: Config, names: Optional[List[str]] = None, **kwargs) -> List[ModuleResult]:
    modules = [cfg.module(n) for n in names] if names else cfg.modules
    return [verify_module(cfg, m, **kwargs) for m in modules]
