"""The verdict: when may a change merge without a person reading the code?"""
import os
import unittest

from helpers import ProjectCase, fixture

from mbp import ledger, verify


class Verdict(ProjectCase):
    def build(self):
        return ledger.build(self.cfg, base="main")

    def test_nothing_changed(self):
        led = self.build()
        self.assertEqual((led.verdict, led.reasons), ("eligible", []))

    def test_change_inside_a_proved_implementation_is_eligible(self):
        self.write("order/Order.impl.dfy", "module OrderImpl refines OrderSpec {\n  lemma L() { }\n}\n")
        led = self.build()
        self.assertEqual(led.verdict, "eligible", led.reasons)
        self.assertEqual([(c["path"], c["class"]) for c in led.changes], [("order/Order.impl.dfy", "impl")])

    def test_specification_change_needs_a_person(self):
        self.write("order/Order.spec.dfy", "abstract module OrderSpec {\n  lemma L()\n    ensures 1 == 1\n}\n")
        led = self.build()
        self.assertEqual(led.verdict, "review-required")
        text = " ".join(led.reasons)
        self.assertIn("specification changed: `order/Order.spec.dfy`", text)
        self.assertIn("readback for `order` is stale", text)

    def test_tested_is_not_proved(self):
        self.write("ts/reducer.ts", "export const y = 3;\n")
        led = self.build()
        self.assertEqual(led.verdict, "review-required")
        self.assertIn("which is tested, not proved", led.reasons[0])

    def test_uncovered_file_needs_a_person(self):
        self.write("notes.txt", "changed\n")
        self.write("new_service.py", "print('no proof covers me')\n")
        led = self.build()
        self.assertEqual(led.verdict, "review-required")
        self.assertEqual(sorted(led.reasons), ["no proof covers `new_service.py`", "no proof covers `notes.txt`"])

    def test_checking_configuration_change_needs_a_person(self):
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.assertIn("checking configuration changed", self.build().reasons[0])

    def test_failure_blocks(self):
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        led = self.build()
        self.assertEqual(led.verdict, "blocked")
        self.assertIn("module `order` does not verify", led.blockers[0])

    def test_missing_checker_is_not_a_pass(self):
        os.environ["MBP_LAKE"] = "/nonexistent/lake"
        self.assertEqual(self.build().verdict, "unverified")

    def test_review_exempt_paths_do_not_block(self):
        self.cfg.review_exempt.append("notes.txt")
        self.write("notes.txt", "changed\n")
        self.assertEqual(self.build().verdict, "eligible")

    def test_dangling_readback_reference(self):
        info_before = ledger.check_readback(self.cfg, self.cfg.module("order"))
        self.assertEqual((info_before["status"], info_before["dangling"]), ("fresh", []))
        path = os.path.join(self.root, "order/READBACK.md")
        with open(path, "a") as fh:
            fh.write("- Refunds work. Checked by `Requires_Refund`.\n")
        self.assertEqual(ledger.check_readback(self.cfg, self.cfg.module("order"))["dangling"], ["Requires_Refund"])

    def test_no_base_means_everything_is_new(self):
        led = ledger.build(self.cfg, base="does-not-exist")
        # Falls back to the default candidates, which find `main`.
        self.assertEqual(led.base, "main")

    def test_render(self):
        self.write("order/Order.spec.dfy", "abstract module OrderSpec {\n  lemma L()\n    ensures 1 == 1\n}\n")
        text = ledger.render(self.build(), self.cfg)
        self.assertIn("**REVIEW REQUIRED.", text)
        self.assertIn("| `order` | proved | passed: 23 verified, 0 errors | 23/23 | dafny 4.11.0 | stale |", text)
        self.assertIn("| `order/Order.spec.dfy` | modified | spec | `order` |", text)
        self.assertIn("The specifications say what was wanted. No tool checks that.", text)

    def test_state_directory_is_never_a_change(self):
        verify.verify_all(self.cfg)   # writes .mbp/state.json
        self.assertEqual(self.build().changes, [])


if __name__ == "__main__":
    unittest.main()
