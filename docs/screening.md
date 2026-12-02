# Screening with a fast decision model

A small decision model such as TypeSafe's Jev answers narrow, typed questions in a fraction of
a second for a fraction of a cent. It returns a probability. That makes it wrong for one job
and right for another.

**Wrong job: deciding whether code is correct.** A probability is not a proof. Nothing in this
toolkit lets a screener turn a failing module into a passing one, or a change that needs review
into one that does not.

**Right job: deciding where a person should look first.** Some questions in this workflow have
no formal answer and come up on every change:

| Question | When it is asked | What a "yes" does |
|---|---|---|
| Does this diff weaken the specification? | a specification file changed | adds a flag to the ledger, so the reviewer reads that diff first |
| Could a do-nothing implementation satisfy this specification? | a specification file changed | adds a flag: check for missing progress obligations |
| Does this diff change state, money, permissions or data integrity? | a changed file is covered by no module | adds a flag: this probably deserves a specification |

The rule is one-directional. A screener may add a reason to look. It may never remove one.
`mbp ledger --screen` enforces that: a flag can move a verdict from eligible to review
required, and nothing it returns can move a verdict the other way.

## Wiring one in

`mbp` does not talk to any model directly. It runs a command you configure and exchanges JSON
with it, so any model, CLI or gateway fits behind a few lines of adapter.

```json
{ "screener": { "command": ["python3", "tools/screener.py"] } }
```

The command receives on stdin:

```json
{
  "protocol": "mbp-screen/1",
  "items": [
    {
      "id": "weakens_spec:specs/Order.spec.dfy",
      "question": "Does this diff make the specification accept behaviour it previously rejected? ...",
      "type": "boolean",
      "input": "<the diff of that file>"
    }
  ]
}
```

and prints on stdout:

```json
{
  "answers": {
    "weakens_spec:specs/Order.spec.dfy": { "value": true, "confidence": 0.93 }
  }
}
```

`value` is `true`, `false` or `null` for "cannot say". `confidence` is between 0 and 1. Anything
missing or malformed is treated as no answer.

`mbp screen --dry-run` prints the request for the current change without sending it, which is
the quickest way to build and test an adapter.

## A skeleton adapter

Fill in `ask` with a call to your model. The rest is the protocol.

```python
#!/usr/bin/env python3
import json
import sys


def ask(question: str, text: str):
    """Return (value, confidence). Call your decision model here."""
    raise NotImplementedError


request = json.load(sys.stdin)
answers = {}
for item in request["items"]:
    try:
        value, confidence = ask(item["question"], item["input"])
        answers[item["id"]] = {"value": value, "confidence": confidence}
    except Exception:
        answers[item["id"]] = {"value": None, "confidence": 0.0}
json.dump({"answers": answers}, sys.stdout)
```

No adapter for a specific vendor ships here, on purpose: this repository has not been tested
against one, and an untested client that silently returns "no concern" is worse than none.

## Calibrate before you rely on it

A threshold only means something if the confidence is calibrated on your kind of diff. Before
trusting flags at 0.7:

1. Collect a few dozen past specification diffs and label each: weakening or not.
2. Run them through `mbp screen --json` at a few thresholds.
3. Look at what it missed. A screener that misses weakenings is still useful, because every
   specification change is reviewed anyway. One that floods the ledger with false flags trains
   people to ignore it.

## Other places it fits

These are not built in. They are natural extensions of the same adapter.

- **Routing a failure.** "Is this verification failure more likely a bug in the code, a missing
  invariant, or a wrong specification?" as a first guess before the agent spends effort.
- **Choosing a rung.** "Does this file contain a state machine?" across a codebase, to shortlist
  candidates for a first verified module.
- **Triage of `MBP-UNRESOLVED`.** Sorting unresolved items by whether they look like
  specification problems, which need a person, or proof problems, which need more attempts.

In each, the pattern is the same: the model sorts, the checker decides, and a person owns the
specification.
