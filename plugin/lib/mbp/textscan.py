"""Fast text scan for the ways a proof can be made to pass without proving anything.

The verifiers are the authority (Dafny fails on unmarked assumptions, `lake comparator` rejects
forbidden axioms). This scan exists because it needs no toolchain and runs in milliseconds, so a
hook can refuse an edit before it lands, and because some escapes are silent: Dafny accepts
`{:axiom}` without a warning.

Three severities:

  forbidden    never acceptable in a checked module. Refused at edit time.
  placeholder  acceptable while a proof is in progress, never at the end of a turn or in CI.
  note         not a hole, but worth showing in the ledger.
"""

import re
from dataclasses import dataclass
from typing import List

LANG_BY_EXT = {
    ".dfy": "dafny",
    ".lean": "lean",
    ".ts": "js", ".tsx": "js", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js",
    ".py": "python",
}


@dataclass
class Finding:
    path: str
    line: int
    severity: str   # forbidden | placeholder | note
    rule: str
    text: str
    why: str

    def as_dict(self):
        return {"path": self.path, "line": self.line, "severity": self.severity,
                "rule": self.rule, "text": self.text, "why": self.why}


# (rule, severity, regex, why)
RULES = {
    "dafny": [
        ("axiom-attribute", "forbidden", r"\{\s*:\s*axiom\b",
         "{:axiom} tells Dafny to accept the claim without proof, and silences the warning that would say so."),
        ("verify-false", "forbidden", r"\{\s*:\s*verify\s+false\s*\}",
         "{:verify false} switches the verifier off for this declaration."),
        ("extern", "forbidden", r"\{\s*:\s*extern\b",
         "{:extern} code is outside the verifier. Its contract is trusted, not proved. List it under `trusted` if that is intended."),
        ("decreases-star", "forbidden", r"\bdecreases\s+\*",
         "`decreases *` gives up on termination, so the contract only holds if the code happens to finish."),
        ("assume", "placeholder", r"\bassume\b",
         "`assume` asserts a fact without proving it. Everything after it is proved relative to that assumption."),
        ("expect", "note", r"\bexpect\b",
         "`expect` moves a check to run time. The verifier assumes it from then on."),
    ],
    "lean": [
        ("axiom", "forbidden", r"^\s*(?:(?:private|protected|noncomputable|unsafe|partial)\s+)*axiom\b",
         "An `axiom` is a claim accepted without proof."),
        ("native-decide", "forbidden", r"\bnative_decide\b",
         "`native_decide` trusts the compiler and runtime instead of the kernel."),
        ("skip-kernel", "forbidden", r"debug\.skipKernelTC",
         "debug.skipKernelTC turns the kernel check off."),
        ("implemented-by", "forbidden", r"\bimplemented_by\b",
         "@[implemented_by] swaps in code the proofs say nothing about."),
        ("extern", "forbidden", r"@\[[^\]]*\bextern\b",
         "@[extern] code is outside the kernel's reach."),
        ("unsafe", "forbidden", r"\bunsafe\b",
         "`unsafe` definitions bypass the checks the proofs rely on."),
        ("sorry", "placeholder", r"\bsorry\b",
         "`sorry` closes any goal without proving it."),
        ("admit", "placeholder", r"\badmit\b",
         "`admit` closes any goal without proving it."),
    ],
    "js": [
        ("skipped-test", "forbidden", r"\b(?:it|test|describe)\.skip\s*\(|\bx(?:it|describe|test)\s*\(",
         "A skipped test checks nothing."),
        ("focused-test", "forbidden", r"\b(?:it|test|describe)\.only\s*\(",
         "A focused test silently disables every other test in the file."),
        ("todo-test", "note", r"\b(?:it|test)\.todo\s*\(",
         "A todo test checks nothing yet."),
        ("vacuous-property", "forbidden", r"\bfc\.pre\s*\(\s*false\s*\)",
         "fc.pre(false) discards every generated case, so the property passes without running."),
    ],
    "python": [
        ("skipped-test", "forbidden", r"@pytest\.mark\.skip\b|\bpytest\.skip\s*\(|@unittest\.skip",
         "A skipped test checks nothing."),
    ],
}

_COMPILED = {lang: [(rule, sev, re.compile(rx), why) for rule, sev, rx, why in rules]
             for lang, rules in RULES.items()}


def language_of(path: str) -> str:
    for ext, lang in LANG_BY_EXT.items():
        if path.endswith(ext):
            return lang
    return ""


def strip_comments(text: str, lang: str) -> str:
    """Blank out comments and string contents, keeping every newline so line numbers survive."""
    if lang == "dafny":
        line_open, block_open, block_close, nests = "//", "/*", "*/", True
    elif lang == "lean":
        line_open, block_open, block_close, nests = "--", "/-", "-/", True
    elif lang == "js":
        line_open, block_open, block_close, nests = "//", "/*", "*/", False
    elif lang == "python":
        line_open, block_open, block_close, nests = "#", None, None, False
    else:
        return text

    out = []
    i, n, depth = 0, len(text), 0
    in_string = ""
    while i < n:
        c = text[i]
        if depth:
            if block_open and nests and text.startswith(block_open, i):
                depth += 1
                out.append("  ")
                i += 2
            elif text.startswith(block_close, i):
                depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        if in_string:
            if c == "\\" and i + 1 < n:
                out.append("  " if text[i + 1] != "\n" else " \n")
                i += 2
            elif c == in_string:
                in_string = ""
                out.append(c)
                i += 1
            else:
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        if block_open and text.startswith(block_open, i):
            depth = 1
            out.append("  ")
            i += 2
        elif text.startswith(line_open, i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c == '"' or (c in "'`" and lang in ("js", "python")):
            in_string = c
            out.append(c)
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def scan_text(text: str, path: str, lang: str = "", skip_rules=()) -> List[Finding]:
    lang = lang or language_of(path)
    rules = _COMPILED.get(lang)
    if not rules:
        return []
    stripped = strip_comments(text, lang).split("\n")
    original = text.split("\n")
    findings = []
    for lineno, line in enumerate(stripped, start=1):
        if not line.strip():
            continue
        for rule, severity, regex, why in rules:
            if rule in skip_rules:
                continue
            if regex.search(line):
                shown = original[lineno - 1].strip() if lineno - 1 < len(original) else line.strip()
                findings.append(Finding(path, lineno, severity, rule, shown[:200], why))
    return findings


def scan_file(abs_path: str, rel_path: str, skip_rules=()) -> List[Finding]:
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    return scan_text(text, rel_path, skip_rules=skip_rules)
