"""Turn verifier output into structured failures a person (or an agent) can act on.

The formats parsed here were captured from real runs of Dafny 4.11.0 and Lean 4.36.0. Samples
live in tests/fixtures.

A failure answers four questions:

  kind            which sort of obligation failed
  where           the line of code the verifier was standing on
  related         the line of the specification that could not be established
  counterexample  the states the verifier imagined, when it reports them
"""

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# What each kind of failure means, phrased as what to look at next.
HINTS = {
    "postcondition":
        "The code can reach this return in a state the specification rules out. Either the code is "
        "wrong on this path, or it is right and the verifier has not been told enough (usually a "
        "missing or weak loop invariant, or a lemma that was not called).",
    "invariant-entry":
        "The loop invariant is already false before the first iteration. Look at how the "
        "variables are initialised just above the loop.",
    "invariant-maintenance":
        "One pass through the loop body can break the invariant. Either the body is wrong, or the "
        "invariant is true but not inductive: it does not carry enough information to re-establish "
        "itself, and needs strengthening.",
    "precondition":
        "The code calls something without establishing what that call requires. The related "
        "location is the requirement.",
    "assertion":
        "An `assert` could not be proved from what is known at that point.",
    "termination":
        "The verifier cannot see that this loop or recursion ends. It needs a `decreases` measure "
        "that gets smaller each time and is bounded below.",
    "wellformedness":
        "The expression itself may be undefined here (index out of range, division by zero, null "
        "dereference). This is about whether the code may be evaluated at all, before any contract.",
    "refinement":
        "The implementation tried to change the contract it inherits from the specification. A "
        "refinement may not add preconditions or drop postconditions.",
    "unproved-claim":
        "A lemma or method has a contract but no body, so its claim is assumed, not proved. In a "
        "refinement this means an obligation from the specification was left unimplemented.",
    "assumption":
        "An `assume` or equivalent accepts a fact without proof.",
    "resolution":
        "The program does not type-check or resolve. Nothing was verified.",
    "timeout":
        "The solver ran out of time. This is not a counterexample: the claim may be true but too "
        "hard as stated. Break the proof into smaller steps or lemmas.",
    "unsolved-goals":
        "The proof script ended with something still to prove. The goal shown is exactly what is "
        "missing.",
    "false-claim":
        "The checker evaluated the claim and it is false. The statement, not the proof, is wrong.",
    "arithmetic":
        "`omega` could not derive the arithmetic fact from the hypotheses. The constraints it "
        "prints describe a possible counterexample.",
    "placeholder":
        "A `sorry` (or `admit`) stands where a proof should be.",
    "forbidden-axiom":
        "The proof depends on an axiom outside the permitted list, so it proves nothing new.",
    "statement-mismatch":
        "The theorem that was proved is not the theorem that was asked for. The statement in the "
        "solution differs from the one in the protected challenge file.",
    "test":
        "A test failed. If a counterexample is shown it is real: the test ran the code on it.",
    "cheat":
        "The source contains a construct that makes a check pass without proving anything.",
    "sandbox":
        "The judge could not start its sandbox, so no verdict was reached.",
    "error":
        "The checker reported an error.",
}


@dataclass
class Location:
    file: str
    line: int
    col: int = 0
    message: str = ""

    def as_dict(self):
        return {"file": self.file, "line": self.line, "col": self.col, "message": self.message}


@dataclass
class Failure:
    kind: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    col: Optional[int] = None
    related: List[Location] = field(default_factory=list)
    detail: str = ""
    counterexample: Optional[Dict] = None
    severity: str = "error"

    def as_dict(self):
        return {
            "kind": self.kind, "message": self.message, "file": self.file, "line": self.line,
            "col": self.col, "related": [r.as_dict() for r in self.related], "detail": self.detail,
            "counterexample": self.counterexample, "severity": self.severity,
            "hint": HINTS.get(self.kind, ""),
        }


# ---------------------------------------------------------------- Dafny

_DAFNY_LOC = re.compile(r"^(?P<file>[^\s(][^(]*)\((?P<line>\d+),(?P<col>\d+)\):\s?(?P<rest>.*)$")
_DAFNY_SUMMARY = re.compile(r"Dafny program verifier finished with (\d+) verified, (\d+) errors?")
_DAFNY_RESOLUTION = re.compile(r"(\d+) resolution/type errors? detected in")


def classify_dafny(message: str, severity: str) -> str:
    m = message.lower()
    if severity == "warning":
        if "bodyless" in m or "has no body" in m:
            return "unproved-claim"
        if "assume statement" in m or "{:verify false}" in m:
            return "assumption"
        return "error"
    if "postcondition could not be proved" in m:
        return "postcondition"
    if "could not be proved on entry" in m:
        return "invariant-entry"
    if "could not be proved to be maintained" in m:
        return "invariant-maintenance"
    if "precondition for this call could not be proved" in m or "function precondition" in m:
        return "precondition"
    if "assertion might not hold" in m:
        return "assertion"
    if "decreases" in m or "termination" in m:
        return "termination"
    if "refining" in m:
        return "refinement"
    if "timed out" in m or "time limit" in m or "out of resource" in m:
        return "timeout"
    for needle in ("index out of range", "division by zero", "might be null", "out of bounds",
                   "subset constraints", "upper bound", "lower bound", "might not be allocated"):
        if needle in m:
            return "wellformedness"
    return "resolution" if "unresolved" in m or "type" in m or "expected" in m else "error"


def _split_top(text: str, sep: str) -> List[str]:
    """Split on `sep` outside parentheses, brackets and braces."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        c = text[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and text.startswith(sep, i):
            parts.append(text[start:i])
            i += len(sep)
            start = i
            continue
        i += 1
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


_IDENT = re.compile(r"^[A-Za-z_|][\w'.|\[\]]*$")
_GUARD = re.compile(r"^counterexampleLoopGuard\d+\s*(?:==>|:=)\s*")


def parse_dafny_state(text: str) -> Dict:
    """Parse one counterexample line such as `assume -1 == x && 5 == y;` into named values."""
    body = text.strip().rstrip(";").strip()
    if body.startswith("assume "):
        body = body[len("assume "):].strip()
    body = _GUARD.sub("", body)
    facts = _split_top(body, " && ")
    values = {}
    for fact in facts:
        sides = _split_top(fact, " == ")
        if len(sides) != 2:
            continue
        left, right = sides
        # Dafny prints `value == name`. Accept either order.
        if _IDENT.match(right) and not _IDENT.match(left):
            values[right] = left
        elif _IDENT.match(left) and not _IDENT.match(right):
            values[left] = right
        elif _IDENT.match(right):
            values[right] = left
    return {"values": values, "facts": facts}


def parse_dafny(output: str) -> Dict:
    """Parse `dafny verify --show-snippets:false [--extract-counterexample]` output."""
    failures: List[Failure] = []
    current: Optional[Failure] = None
    in_cex = False
    state: Optional[Dict] = None
    verified = errors = None
    resolution_errors = 0
    warnings_fatal = False

    for raw in output.split("\n"):
        line = raw.rstrip("\r")
        m_sum = _DAFNY_SUMMARY.search(line)
        if m_sum:
            verified, errors = int(m_sum.group(1)), int(m_sum.group(2))
            in_cex = False
            continue
        m_res = _DAFNY_RESOLUTION.search(line)
        if m_res:
            resolution_errors += int(m_res.group(1))
            continue
        if "warnings were found and --allow-warnings is false" in line:
            warnings_fatal = True
            continue

        if in_cex and current is not None:
            if not line.startswith(" ") or not line.strip():
                in_cex = False
                state = None
                if not line.strip():
                    continue
            else:
                body = line[1:]
                if body.startswith("WARNING:") or body.startswith("Temporary variables") \
                        or body.startswith("ghost var "):
                    continue
                m_state = _DAFNY_LOC.match(body)
                if m_state and not m_state.group("rest").startswith(("Error", "Warning", "Related")):
                    state = {"file": m_state.group("file"), "line": int(m_state.group("line")),
                             "col": int(m_state.group("col")),
                             "label": m_state.group("rest").rstrip(":").strip(),
                             "values": {}, "facts": []}
                    current.counterexample["states"].append(state)
                    continue
                if state is not None:
                    parsed = parse_dafny_state(body)
                    state["values"].update(parsed["values"])
                    state["facts"].extend(parsed["facts"])
                current.counterexample["raw"] += body + "\n"
                continue

        m = _DAFNY_LOC.match(line)
        if m:
            rest = m.group("rest")
            loc = (m.group("file"), int(m.group("line")), int(m.group("col")))
            if rest.startswith("Error: ") or rest.startswith("Warning: "):
                severity = "error" if rest.startswith("Error") else "warning"
                message = rest.split(": ", 1)[1]
                # `dafny audit` repeats warnings as "<Name>: <issue>. Possible mitigation: ..."
                current = Failure(kind=classify_dafny(message, severity), message=message,
                                  file=loc[0], line=loc[1], col=loc[2], severity=severity)
                failures.append(current)
                continue
            if rest.startswith("Related location: ") and current is not None:
                current.related.append(Location(loc[0], loc[1], loc[2],
                                                rest[len("Related location: "):]))
                continue
        stripped = line.strip()
        if current is not None and stripped.startswith("Related message: "):
            current.detail = (current.detail + "\n" + stripped[len("Related message: "):]).strip()
            continue
        if current is not None and stripped == "Related counterexample:":
            current.counterexample = {"states": [], "raw": "", "confirmed": False}
            in_cex = True
            state = None
            continue

    return {"failures": failures, "verified": verified, "errors": errors,
            "resolution_errors": resolution_errors, "warnings_fatal": warnings_fatal}


def parse_dafny_audit(output: str) -> List[Failure]:
    """Findings from `dafny audit`: `<file>(l,c): Warning: <Name>: <issue>. Possible mitigation: <m>`."""
    findings = []
    for line in output.split("\n"):
        m = _DAFNY_LOC.match(line.rstrip("\r"))
        if not m or not m.group("rest").startswith("Warning: "):
            continue
        message = m.group("rest")[len("Warning: "):]
        if "Possible mitigation:" not in message:
            continue   # the plain compiler warning; the audit line that follows carries the detail
        findings.append(Failure(kind="cheat", message=message, file=m.group("file"),
                                line=int(m.group("line")), col=int(m.group("col")),
                                severity="error"))
    return findings


def parse_dafny_csv(path: str) -> List[Dict]:
    """Per-obligation outcomes from `--log-format csv;LogFileName=...`."""
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return rows
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) >= 2 and parts[0]:
            rows.append({"name": parts[0], "outcome": parts[1].lower()})
    return sorted(rows, key=lambda r: r["name"])


# ---------------------------------------------------------------- Lean

# `lake build`:      error: Path.lean:26:15: message
# `lake env lean`:   Path.lean:26:15: error: message
_LEAN_BUILD = re.compile(r"^(?P<sev>error|warning|info): (?P<file>[^:\s][^:]*\.lean):(?P<line>\d+):(?P<col>\d+): (?P<msg>.*)$")
_LEAN_PLAIN = re.compile(r"^(?P<file>[^:\s][^:]*\.lean):(?P<line>\d+):(?P<col>\d+): (?P<sev>error|warning|info): (?P<msg>.*)$")
_LEAN_STOP = re.compile(r"^(error|warning|info|trace): |^[✖✔⚠ℹ] \[|^Some required targets|^Build completed|^Exporting |^Building |^Resolving |^Running |^WARNING: ")
_LEAN_AXIOMS = re.compile(r"'(?P<name>[^']+)' depends on axioms: \[(?P<axioms>[^\]]*)\]")
_LEAN_NO_AXIOMS = re.compile(r"'(?P<name>[^']+)' does not depend on any axioms")


def classify_lean(message: str, severity: str) -> str:
    m = message.lower()
    if "declaration uses `sorry`" in m or "declaration uses 'sorry'" in m:
        return "placeholder"
    if "unsolved goals" in m:
        return "unsolved-goals"
    if "omega could not prove" in m:
        return "arithmetic"
    if "is false" in m and ("proved that the proposition" in m or "evaluated that the proposition" in m):
        return "false-claim"
    if "illegal axiom" in m:
        return "forbidden-axiom"
    if "statement do not match" in m or "statement does not match" in m:
        return "statement-mismatch"
    if "unknown identifier" in m or "unknown constant" in m or "type mismatch" in m:
        return "resolution"
    return "error"


def parse_lean(output: str) -> Dict:
    """Parse text from `lake build`, `lake env lean` or `lake comparator`."""
    failures: List[Failure] = []
    warnings: List[Failure] = []
    axioms: Dict[str, List[str]] = {}
    current: Optional[Failure] = None

    def close():
        nonlocal current
        if current is not None:
            current.detail = current.detail.rstrip()
            lowered = (current.message + "\n" + current.detail).lower()
            if current.kind == "error":
                current.kind = classify_lean(lowered, current.severity)
            (failures if current.severity == "error" or current.kind == "placeholder" else warnings).append(current)
        current = None

    for raw in output.split("\n"):
        line = raw.rstrip("\r")
        for regex in (_LEAN_AXIOMS, _LEAN_NO_AXIOMS):
            m_ax = regex.search(line)
            if m_ax:
                found = m_ax.groupdict().get("axioms") or ""
                axioms[m_ax.group("name")] = [a.strip() for a in found.split(",") if a.strip()]
        m = _LEAN_BUILD.match(line) or _LEAN_PLAIN.match(line)
        if m:
            close()
            if m.group("sev") == "info":
                continue
            current = Failure(kind=classify_lean(m.group("msg"), m.group("sev")), message=m.group("msg"),
                              file=m.group("file"), line=int(m.group("line")), col=int(m.group("col")),
                              severity=m.group("sev"))
            continue
        if line.startswith("error: "):
            # An error with no source position, such as a comparator verdict.
            close()
            message = line[len("error: "):]
            if message.strip() == "build failed" or message.startswith("Child exited"):
                continue
            kind = classify_lean(message, "error")
            failures.append(Failure(kind=kind, message=message))
            continue
        if _LEAN_STOP.match(line):
            close()
            continue
        if current is not None:
            current.detail += line + "\n"
    close()

    for failure in failures:
        if failure.kind == "arithmetic" and "counterexample" in failure.detail:
            failure.counterexample = {"states": [], "raw": failure.detail, "confirmed": False}
    return {"failures": failures, "warnings": warnings, "axioms": axioms}


def parse_lean_json(output: str) -> Dict:
    """Parse `lake env lean --json` output (one JSON message per line)."""
    failures, warnings, axioms = [], [], {}
    for line in output.split("\n"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        data = msg.get("data", "")
        for regex in (_LEAN_AXIOMS, _LEAN_NO_AXIOMS):
            m_ax = regex.search(data)
            if m_ax:
                found = m_ax.groupdict().get("axioms") or ""
                axioms[m_ax.group("name")] = [a.strip() for a in found.split(",") if a.strip()]
        severity = {"information": "info"}.get(msg.get("severity", ""), msg.get("severity", ""))
        if severity not in ("error", "warning"):
            continue
        head, _, rest = data.partition("\n")
        pos = msg.get("pos") or {}
        failure = Failure(kind=classify_lean(data, severity), message=head, file=msg.get("fileName"),
                          line=pos.get("line"), col=pos.get("column"), detail=rest, severity=severity)
        if failure.kind == "arithmetic" and "counterexample" in rest:
            failure.counterexample = {"states": [], "raw": rest, "confirmed": False}
        (failures if severity == "error" or failure.kind == "placeholder" else warnings).append(failure)
    return {"failures": failures, "warnings": warnings, "axioms": axioms}


# ---------------------------------------------------------------- tests

_FC_COUNTER = re.compile(r"Counterexample:\s*(?P<value>.*)")
_FC_SEED = re.compile(r"seed:\s*(-?\d+),\s*path:\s*\"([^\"]*)\"")
_TAP_FAIL = re.compile(r"^\s*not ok \d+ - (?P<name>.*)$")


def parse_test_output(output: str) -> List[Failure]:
    """Best effort for a failing test command. Understands TAP test names and fast-check's
    report, which looks like:

        not ok 2 - every action keeps the order legal
            Property failed after 1 tests
            { seed: 1881514112, path: "0", endOnFailure: true }
            Counterexample: [[{"status":"created",...},{"type":"ship"}]]
    """
    lines = output.split("\n")
    failures: List[Failure] = []
    name, seed = "", None
    for line in lines:
        m_name = _TAP_FAIL.match(line)
        if m_name:
            name, seed = m_name.group("name").strip(), None
            continue
        m_seed = _FC_SEED.search(line)
        if m_seed:
            seed = {"seed": int(m_seed.group(1)), "path": m_seed.group(2)}
            continue
        m = _FC_COUNTER.search(line)
        if m:
            counterexample = {"states": [], "raw": m.group("value").strip(), "confirmed": True}
            if seed:
                counterexample["replay"] = seed
            failures.append(Failure(kind="test", message="property failed: " + (name or "unnamed test"),
                                    counterexample=counterexample))
            name, seed = "", None
    if failures:
        return failures
    failed_tests = [m.group("name").strip() for m in map(_TAP_FAIL.match, lines) if m]
    tail = "\n".join(output.strip().split("\n")[-40:])
    if failed_tests:
        return [Failure(kind="test", message="test failed: " + t, detail=tail if i == 0 else "")
                for i, t in enumerate(failed_tests[:20])]
    return [Failure(kind="test", message="test command failed", detail=tail)]


# ---------------------------------------------------------------- rendering

def _source_line(root: str, file: Optional[str], line: Optional[int]) -> str:
    if not file or not line:
        return ""
    path = file if os.path.isabs(file) else os.path.join(root, file)
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return ""
    return lines[line - 1].rstrip() if 0 < line <= len(lines) else ""


def render_failure(failure: Failure, root: str = ".") -> str:
    out = []
    if failure.file:
        out.append("**%s** at `%s:%s`" % (failure.kind, failure.file, failure.line))
    else:
        out.append("**%s**" % failure.kind)
    out.append("")
    out.append("> %s" % failure.message)
    src = _source_line(root, failure.file, failure.line)
    if src:
        out += ["", "```", "%s | %s" % (failure.line, src), "```"]
    for rel in failure.related:
        if rel.message == "refining module":
            continue
        out.append("")
        out.append("Specification clause, `%s:%s` (%s):" % (rel.file, rel.line, rel.message))
        rsrc = _source_line(root, rel.file, rel.line)
        if rsrc:
            out += ["```", "%s | %s" % (rel.line, rsrc), "```"]
    hint = HINTS.get(failure.kind)
    if hint:
        out += ["", "What this means: " + hint]
    cex = failure.counterexample
    repeats = bool(cex) and cex.get("raw", "").strip() == failure.detail.strip()
    if failure.detail and not repeats and failure.kind in (
            "unsolved-goals", "arithmetic", "false-claim", "test", "error", "resolution"):
        out += ["", "```", failure.detail.strip()[:3000], "```"]
    if cex:
        confirmed = cex.get("confirmed")
        out.append("")
        out.append("Counterexample (%s):" % (
            "found by running the code" if confirmed else
            "reported by the solver and NOT yet confirmed: replay it before relying on it"))
        if cex.get("states"):
            for i, st in enumerate(cex["states"], start=1):
                label = (" " + st["label"]) if st.get("label") else ""
                values = ", ".join("%s = %s" % kv for kv in st["values"].items()) or "; ".join(st["facts"])
                out.append("%d. line %s%s: %s" % (i, st["line"], label, values))
        elif cex.get("raw"):
            out += ["```", cex["raw"].strip()[:2000], "```"]
        if cex.get("replay"):
            out.append("Replay with seed %s, path \"%s\"." % (cex["replay"]["seed"], cex["replay"]["path"]))
    return "\n".join(out)
