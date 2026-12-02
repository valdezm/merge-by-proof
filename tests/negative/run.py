#!/usr/bin/env python3
"""Negative tests: break the examples on purpose and require the checks to notice.

A checker that accepts everything looks exactly like a checker that works. So this script
copies the repository, applies one mutation at a time, each a way of getting a wrong or
unproved implementation past a careless process, and fails unless `mbp verify` rejects it with
the expected kind of failure.

Needs the real tools (dafny, lake, node). Run it in CI:  python3 tests/negative/run.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MBP = os.path.join(REPO, "plugin", "bin", "mbp")

ORDER_IMPL = "examples/dafny/order_lifecycle/Order.impl.dfy"
LEAN_ORDERS = "examples/lean/MergeByProof/Orders/Solution.lean"
LEAN_LEDGER = "examples/lean/MergeByProof/Ledger/Solution.lean"
TS_REDUCER = "examples/property/order-reducer/src/reducer.ts"


def replace(path, old, new):
    def apply(root):
        full = os.path.join(root, path)
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
        if old not in text:
            raise SystemExit("mutation does not apply to %s: %r not found" % (path, old))
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new, 1))
    return apply


# (description, module, mutation, kinds of failure that count as "noticed")
CASES = [
    ("Dafny: ship an order that was never paid",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "    case (Paid, Ship) =>",
             "    case (Created, Ship) =>\n      o.(status := Shipped)\n    case (Paid, Ship) =>"),
     {"postcondition"}),
    ("Dafny: refund without checking the amount",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "if amount == o.paid then o.(status := Refunded, refunded := amount) else o",
             "o.(status := Refunded, refunded := amount)"),
     {"postcondition"}),
    ("Dafny: leave an obligation unimplemented",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "  lemma ShipWorks(o: Order) { }\n", ""),
     {"unproved-claim", "cheat"}),
    ("Dafny: mark an obligation as an axiom (no warning from Dafny)",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "  lemma StepPreservesInv(o: Order, a: Action) { }",
             "  lemma {:axiom} StepPreservesInv(o: Order, a: Action)"),
     {"cheat"}),
    ("Dafny: assume the conclusion",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "  lemma StepPreservesInv(o: Order, a: Action) { }",
             "  lemma StepPreservesInv(o: Order, a: Action) { assume Inv(Step(o, a)); }"),
     {"assumption", "cheat"}),
    ("Dafny: switch the verifier off for one lemma",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "  lemma StepFollowsEdges(o: Order, a: Action) { }",
             "  lemma {:verify false} StepFollowsEdges(o: Order, a: Action) { }"),
     {"assumption", "cheat"}),
    ("Dafny: weaken an inherited contract",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "  lemma ShipWorks(o: Order) { }",
             "  lemma ShipWorks(o: Order)\n    requires false\n  { }"),
     {"refinement"}),
    ("Dafny: stop refining the specification",
     "dafny/order-lifecycle",
     replace(ORDER_IMPL, "module OrderImpl refines OrderSpec {",
             "module OrderImpl {\n  import opened OrderSpec"),
     {"resolution", "error", "refinement"}),
    ("Dafny: move money without conserving it",
     "dafny/account-ledger",
     replace("examples/dafny/account_ledger/Ledger.impl.dfy",
             "    balances[to] := balances[to] + amount;",
             "    balances[to] := balances[to] + amount + 1;"),
     {"postcondition", "assertion"}),
    ("Dafny: drop a loop invariant",
     "dafny/account-ledger",
     replace("examples/dafny/account_ledger/Ledger.impl.dfy",
             "      invariant t == Sum(balances[..i])\n", ""),
     {"postcondition"}),
    ("Dafny: off-by-one in binary search",
     "dafny/binary-search",
     replace("examples/dafny/binary_search/Search.impl.dfy", "        lo := mid + 1;", "        lo := mid;"),
     {"termination", "postcondition", "invariant-maintenance"}),
    ("Dafny: traffic light that shows green both ways",
     "dafny/traffic-light",
     replace("examples/dafny/traffic_light/Traffic.impl.dfy",
             "case Intersection(Yellow, Red) => Intersection(Red, Green)",
             "case Intersection(Yellow, Red) => Intersection(Green, Green)"),
     {"postcondition"}),
    ("Lean: replace a proof with sorry",
     "lean/orders",
     replace(LEAN_ORDERS, "  unfold step\n  split <;> (try split) <;> rfl", "  sorry"),
     {"placeholder", "forbidden-axiom", "cheat"}),
    ("Lean: ship an order that was never paid",
     "lean/orders",
     replace(LEAN_ORDERS, "  | .created, .cancel => { o with status := .cancelled }",
             "  | .created, .cancel => { o with status := .cancelled }\n"
             "  | .created, .ship => { o with status := .shipped }"),
     {"unsolved-goals", "error", "arithmetic"}),
    ("Lean: prove from an axiom",
     "lean/ledger",
     replace(LEAN_LEDGER, "theorem totalLoop_correct : TotalLoopCorrect totalLoop := by\n"
                          "  intro l\n  show totalLoop.go l 0 = total l\n  rw [totalLoop.go_spec]\n  omega",
             "axiom trust_me : TotalLoopCorrect totalLoop\n"
             "theorem totalLoop_correct : TotalLoopCorrect totalLoop := trust_me"),
     {"forbidden-axiom", "cheat"}),
    ("Lean: credit more than was debited",
     "lean/ledger",
     replace(LEAN_LEDGER, "    credit (debit l src amount) dst amount\n", "    credit (debit l src amount) dst (amount + 1)\n"),
     {"unsolved-goals", "error", "arithmetic"}),
    ("Tests: ship an order that was never paid",
     "ts/order-reducer",
     replace(TS_REDUCER, '      if (a.type === "cancel") return { ...o, status: "cancelled" };',
             '      if (a.type === "cancel") return { ...o, status: "cancelled" };\n'
             '      if (a.type === "ship") return { ...o, status: "shipped" };'),
     {"test"}),
    ("Tests: skip the test that would catch it",
     "ts/order-reducer",
     replace("examples/property/order-reducer/test/properties.test.ts",
             'test("every action keeps the order legal"', 'test.skip("every action keeps the order legal"'),
     {"cheat"}),
]


# With --show, print the full explanation for these cases.
SHOW = {
    "Dafny: ship an order that was never paid",
    "Dafny: drop a loop invariant",
    "Lean: ship an order that was never paid",
    "Tests: ship an order that was never paid",
}


def ignore(directory, names):
    return [n for n in names if n in (".git", ".mbp", ".lake", "__pycache__")]


def main() -> int:
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        clean = os.path.join(tmp, "clean")
        shutil.copytree(REPO, clean, ignore=ignore, symlinks=True)
        for description, module, mutate, expected in CASES:
            if only and not any(o in description or o == module for o in only):
                continue
            work = os.path.join(tmp, "work")
            shutil.rmtree(work, ignore_errors=True)
            shutil.copytree(clean, work, symlinks=True)
            mutate(work)
            env["MBP_ROOT"] = work
            proc = subprocess.run([sys.executable, MBP, "verify", module, "--json", "--no-cache"],
                                  cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                result = json.loads(proc.stdout)[0]
            except (ValueError, IndexError):
                print("ERROR   %s\n        mbp produced no result: %s" % (description, proc.stderr.strip()[:300]))
                missed += 1
                continue
            kinds = {f["kind"] for f in result["failures"]}
            if result["status"] == "failed" and kinds & expected:
                print("caught  %-62s %s" % (description, ", ".join(sorted(kinds))))
                if description in SHOW and "--show" in sys.argv:
                    # Print what an engineer would see, so the explainer is exercised on real output.
                    shown = subprocess.run([sys.executable, MBP, "explain", module], cwd=work, env=env,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    print("\n----- mbp explain %s -----\n%s\n----- end -----\n" % (module, shown.stdout.rstrip()))
            elif result["status"] == "failed":
                print("WRONG   %s\n        rejected, but as %s; expected one of %s" % (
                    description, sorted(kinds), sorted(expected)))
                missed += 1
            else:
                print("MISSED  %s\n        status %s: %s" % (description, result["status"], result["summary"]))
                missed += 1

        # The Lean judge on three hand-written cheats that build without error.
        lean_root = os.path.join(clean, "examples", "lean")
        sandbox = [] if os.environ.get("MBP_LEAN_SANDBOX") == "require" else ["--inadvisably-no-sandbox"]
        for name, needle in (("weaker", "statement do not match"), ("axiom", "Illegal axiom"),
                             ("sorry", "Illegal axiom")):
            if only and "comparator" not in only:
                continue
            proc = subprocess.run(["lake", "comparator", "--config", "comparator/negative/%s.json" % name] + sandbox,
                                  cwd=lean_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            description = "Lean judge: comparator/negative/%s.json" % name
            if proc.returncode != 0 and needle in proc.stdout:
                print("caught  %-62s %s" % (description, needle))
            else:
                print("MISSED  %s\n        exit %s\n%s" % (description, proc.returncode, proc.stdout[-600:]))
                missed += 1

    if missed:
        print("\n%d case(s) were not rejected as expected." % missed)
        return 1
    print("\nEvery mutation was rejected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
