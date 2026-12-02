"""Optional screening by a fast decision model (for example TypeSafe's Jev).

A screener answers narrow, typed questions about a diff, quickly and cheaply. It returns a
probability, so it can never stand in for a checker. Its only job here is triage:

  * point a reviewer at specification changes that look like weakenings;
  * flag specifications that a do-nothing implementation might satisfy;
  * notice unverified changes to logic that probably deserves a proof.

A screener can add a reason to look. It can never remove one, and it never changes a verdict from
review-required to eligible.

Protocol (so any model or CLI can be wrapped in a few lines):

  stdin   {"protocol": "mbp-screen/1",
           "items": [{"id": "...", "question": "...", "type": "boolean", "input": "<diff>"}]}
  stdout  {"answers": {"<id>": {"value": true | false | null, "confidence": 0.0-1.0}}}

Configure it in mbp.json:   "screener": {"command": ["python3", "tools/my_screener.py"]}
"""

import json
import subprocess
from typing import Dict, List, Optional

from . import ledger as ledger_mod
from .config import Config

QUESTIONS = {
    "weakens_spec": {
        "applies": "spec",
        "question": "Does this diff make the specification accept behaviour it previously rejected? "
                    "Examples: a weaker postcondition or invariant, a stronger precondition, a "
                    "removed obligation, a removed example.",
        "flag": "looks like it weakens the specification",
    },
    "vacuous": {
        "applies": "spec",
        "question": "After this diff, could an implementation that does nothing at all satisfy "
                    "every obligation in the specification?",
        "flag": "may be satisfiable by an implementation that does nothing",
    },
    "needs_proof": {
        "applies": "uncovered",
        "question": "Does this diff change state transitions, money, permissions or data "
                    "integrity logic?",
        "flag": "changes logic that probably deserves a specification",
    },
}

MAX_INPUT = 12000


def build_items(cfg: Config, base: Optional[str]) -> List[Dict]:
    base = ledger_mod.resolve_base(cfg, base)
    items = []
    for path, _status in sorted(ledger_mod.changed_files(cfg, base).items()):
        cls, _module = cfg.classify(path)
        if cls not in ("spec", "uncovered"):
            continue
        if base:
            _rc, diff = ledger_mod.git(cfg, "diff", base, "--", path)
        else:
            _rc, diff = ledger_mod.git(cfg, "diff", "--no-index", "/dev/null", path)
        if not diff.strip():
            continue
        for qid, q in QUESTIONS.items():
            if q["applies"] == cls:
                items.append({"id": "%s:%s" % (qid, path), "question": q["question"],
                              "type": "boolean", "input": diff[:MAX_INPUT]})
    return items


def run_screener(cfg: Config, items: List[Dict], timeout: int = 120) -> Dict:
    if not cfg.screener:
        raise RuntimeError("no screener configured (add `screener.command` to mbp.json)")
    payload = json.dumps({"protocol": "mbp-screen/1", "items": items})
    proc = subprocess.run(cfg.screener, cwd=cfg.root, input=payload, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError("screener exited with %s: %s" % (proc.returncode, proc.stderr.strip()[:500]))
    try:
        answers = json.loads(proc.stdout).get("answers", {})
    except (ValueError, AttributeError):
        raise RuntimeError("screener did not print the expected JSON")
    return answers if isinstance(answers, dict) else {}


def flags(items: List[Dict], answers: Dict, threshold: float = 0.7) -> List[Dict]:
    """Items the screener answered `true` with at least `threshold` confidence."""
    out = []
    for item in items:
        answer = answers.get(item["id"]) or {}
        confidence = answer.get("confidence")
        if answer.get("value") is True and isinstance(confidence, (int, float)) and confidence >= threshold:
            qid, path = item["id"].split(":", 1)
            out.append({"path": path, "question": qid, "confidence": round(float(confidence), 2),
                        "message": "`%s` %s (screener, %.0f%% confident)" % (
                            path, QUESTIONS[qid]["flag"], 100 * float(confidence))})
    return out
