"""The runners, driven by fake `dafny` and `lake` that replay real captured output."""
import os
import sys
import unittest

from helpers import ProjectCase, fixture

from mbp import verify


class Dafny(ProjectCase):
    def test_pass(self):
        res = verify.verify_module(self.cfg, self.cfg.module("order"))
        self.assertEqual((res.status, res.summary), ("passed", "23 verified, 0 errors"))
        self.assertEqual(res.judge, "dafny 4.11.0")
        self.assertEqual(len(res.obligations), 23)

    def test_pass_is_cached_until_a_file_changes(self):
        m = self.cfg.module("order")
        verify.verify_module(self.cfg, m)
        self.assertTrue(verify.verify_module(self.cfg, m).cached)
        self.assertFalse(verify.is_dirty(self.cfg, m))
        self.write("order/Order.impl.dfy", "module OrderImpl refines OrderSpec {\n  lemma L() { }\n}\n")
        self.assertTrue(verify.is_dirty(self.cfg, m))
        self.assertFalse(verify.verify_module(self.cfg, m).cached)

    def test_verification_failure(self):
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        res = verify.verify_module(self.cfg, self.cfg.module("order"), counterexamples=True)
        self.assertEqual(res.status, "failed")
        self.assertEqual({f.kind for f in res.failures}, {"postcondition"})
        self.assertIsNotNone(res.failures[0].counterexample)

    def test_a_failure_is_never_served_from_cache_as_a_pass(self):
        m = self.cfg.module("order")
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        verify.verify_module(self.cfg, m)
        self.assertEqual(verify.verify_module(self.cfg, m).status, "failed")

    def test_unimplemented_obligation_fails(self):
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_missing_obligation.txt")
        res = verify.verify_module(self.cfg, self.cfg.module("order"))
        self.assertEqual(res.status, "failed")
        self.assertEqual([f.kind for f in res.failures], ["unproved-claim"])

    def test_audit_finding_fails_a_run_that_verified(self):
        os.environ["FAKE_DAFNY_AUDIT"] = fixture("dafny_audit.txt")
        res = verify.verify_module(self.cfg, self.cfg.module("order"))
        self.assertEqual(res.status, "failed")
        self.assertTrue(all(f.kind == "cheat" for f in res.failures))

    def test_source_scan_fails_a_run_that_verified(self):
        self.write("order/Order.impl.dfy",
                   "module OrderImpl refines OrderSpec {\n  lemma {:axiom} L()\n}\n")
        res = verify.verify_module(self.cfg, self.cfg.module("order"))
        self.assertEqual(res.status, "failed")
        self.assertIn("axiom-attribute", res.failures[0].message)

    def test_missing_tool_is_unavailable_not_passed(self):
        os.environ["MBP_DAFNY"] = "/nonexistent/dafny"
        res = verify.verify_module(self.cfg, self.cfg.module("order"))
        self.assertEqual(res.status, "unavailable")


class Lean(ProjectCase):
    def test_comparator_accepts(self):
        res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"))
        self.assertEqual(res.status, "passed", [f.as_dict() for f in res.failures])
        self.assertIn("no sandbox", res.judge)
        self.assertEqual(res.obligations, [{"name": "MergeByProof.Orders.step_meets_spec", "outcome": "passed"}])
        self.assertEqual(res.permitted_axioms, ["propext", "Quot.sound", "Classical.choice"])

    def test_comparator_rejects_each_cheat(self):
        expected = {"lean_comparator_mismatch.txt": "statement-mismatch",
                    "lean_comparator_axiom.txt": "forbidden-axiom",
                    "lean_comparator_sorry.txt": "forbidden-axiom"}
        for name, kind in expected.items():
            os.environ["FAKE_LAKE_COMPARATOR"] = fixture(name)
            res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"), use_cache=False)
            self.assertEqual(res.status, "failed", name)
            self.assertIn(kind, [f.kind for f in res.failures], name)

    def test_hole_in_the_challenge_is_not_a_placeholder(self):
        # The challenge file contains `sorry` by design; the solution does not.
        res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"))
        self.assertFalse(any(f.kind in ("placeholder", "cheat") for f in res.failures))

    def test_sorry_in_the_solution_fails_even_if_the_judge_accepts(self):
        self.write("lean/MergeByProof/Orders/Solution.lean", "theorem helper : 1 = 1 := by sorry\n")
        res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"))
        self.assertEqual(res.status, "failed")
        self.assertIn("sorry", res.failures[0].message)

    def test_sandbox_falls_back_when_it_cannot_start(self):
        fake_bin = os.path.join(self.root, "bin")
        os.makedirs(fake_bin)
        bwrap = os.path.join(fake_bin, "bwrap")
        with open(bwrap, "w") as fh:
            fh.write("#!/bin/sh\nexit 1\n")
        os.chmod(bwrap, 0o755)
        os.environ["PATH"] = fake_bin + os.pathsep + os.environ["PATH"]
        os.environ["FAKE_LAKE_COMPARATOR"] = fixture("lean_comparator_bwrap.txt")
        os.environ["FAKE_LAKE_COMPARATOR_NOSANDBOX"] = fixture("lean_comparator_ok.txt")
        os.environ["MBP_LEAN_SANDBOX"] = "auto"
        res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"))
        self.assertEqual(res.status, "passed")
        self.assertIn("no sandbox", res.judge)
        os.environ["MBP_LEAN_SANDBOX"] = "require"
        res = verify.verify_module(self.cfg, self.cfg.module("lean-orders"), use_cache=False)
        self.assertEqual(res.status, "failed")
        self.assertEqual(res.failures[0].kind, "sandbox")


class Command(ProjectCase):
    def test_pass_is_tested_not_proved(self):
        res = verify.verify_module(self.cfg, self.cfg.module("tests"))
        self.assertEqual((res.status, res.tier), ("passed", "tested"))

    def test_failure(self):
        self.cfg.module("tests").command[:] = [sys.executable, "-c", "print('not ok 1 - x'); raise SystemExit(1)"]
        res = verify.verify_module(self.cfg, self.cfg.module("tests"), use_cache=False)
        self.assertEqual(res.status, "failed")
        self.assertEqual(res.failures[0].message, "test failed: x")

    def test_disabled_test_fails_the_module(self):
        self.write("ts/spec.ts", 'test.skip("x", () => {});\n')
        res = verify.verify_module(self.cfg, self.cfg.module("tests"))
        self.assertEqual(res.status, "failed")


if __name__ == "__main__":
    unittest.main()
