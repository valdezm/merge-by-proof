"""The parsers, run against output captured from Dafny 4.11.0, Lean 4.36.0 and fast-check 4."""
import unittest

from helpers import fixture, read_fixture

from mbp import explain


class DafnyParsing(unittest.TestCase):
    def test_clean_run(self):
        parsed = explain.parse_dafny(read_fixture("dafny_ok.txt"))
        self.assertEqual(parsed["failures"], [])
        self.assertEqual((parsed["verified"], parsed["errors"]), (23, 0))

    def test_failure_kinds_and_related_locations(self):
        parsed = explain.parse_dafny(read_fixture("dafny_fail_cex.txt"))
        kinds = [f.kind for f in parsed["failures"]]
        self.assertEqual(kinds, ["postcondition", "postcondition", "invariant-entry",
                                 "invariant-maintenance", "precondition", "assertion"])
        self.assertEqual((parsed["verified"], parsed["errors"]), (2, 6))
        first = parsed["failures"][0]
        self.assertEqual((first.file, first.line), ("probe/fail.dfy", 4))
        self.assertEqual(first.related[0].line, 3)
        self.assertIn("postcondition", first.related[0].message)

    def test_counterexample_states(self):
        parsed = explain.parse_dafny(read_fixture("dafny_fail_cex.txt"))
        states = parsed["failures"][0].counterexample["states"]
        self.assertEqual(states[0]["label"], "initial state")
        self.assertEqual(states[0]["values"], {"x": "-1"})
        self.assertEqual(states[1]["values"], {"x": "-1", "y": "-1"})
        self.assertFalse(parsed["failures"][0].counterexample["confirmed"])

    def test_loop_counterexample_reads_the_imagined_state(self):
        # The exercise with the missing invariant: the solver imagines s == 1 after zero iterations.
        parsed = explain.parse_dafny(read_fixture("dafny_exercise_sum_to.txt"))
        states = parsed["failures"][0].counterexample["states"]
        self.assertEqual(states[-1]["label"], "after some loop iterations")
        self.assertEqual(states[-1]["values"], {"n": "0", "i": "0", "s": "1"})

    def test_datatype_values_keep_their_parentheses(self):
        parsed = explain.parse_dafny(read_fixture("dafny_buggy_order.txt"))
        first = parsed["failures"][0]
        values = first.counterexample["states"][0]["values"]
        self.assertEqual(values["a"], "OrderImpl.Action.Ship")
        self.assertTrue(values["o"].startswith("OrderImpl.Order.Order("))
        # Dafny names the clause of the invariant that broke.
        self.assertIn("this proposition could not be proved", [r.message for r in first.related])

    def test_unimplemented_obligation_is_a_fatal_warning(self):
        parsed = explain.parse_dafny(read_fixture("dafny_missing_obligation.txt"))
        self.assertTrue(parsed["warnings_fatal"])
        self.assertEqual([f.kind for f in parsed["failures"]], ["unproved-claim"])
        self.assertEqual(parsed["failures"][0].file, "probe/missing/Order.spec.dfy")

    def test_weakened_refinement_is_rejected(self):
        parsed = explain.parse_dafny(read_fixture("dafny_refine_weaken.txt"))
        self.assertEqual([f.kind for f in parsed["failures"]], ["refinement"])
        self.assertEqual(parsed["resolution_errors"], 1)

    def test_audit_findings(self):
        findings = explain.parse_dafny_audit(read_fixture("dafny_audit.txt"))
        text = " | ".join(f.message for f in findings)
        self.assertEqual(len(findings), 4)
        for needle in ("`assume` statement", "{:axiom}", "{:verify false}", "decreases *"):
            self.assertIn(needle, text)
        self.assertEqual(explain.parse_dafny_audit(read_fixture("dafny_audit_clean.txt")), [])

    def test_csv_obligations(self):
        rows = explain.parse_dafny_csv(fixture("dafny_order.csv"))
        self.assertEqual(len(rows), 23)
        self.assertTrue(all(r["outcome"] == "passed" for r in rows))
        self.assertIn("OrderImpl.StepPreservesInv (correctness)", [r["name"] for r in rows])


class LeanParsing(unittest.TestCase):
    def test_build_failure_with_goal(self):
        parsed = explain.parse_lean(read_fixture("lean_build_fail.txt"))
        errors = [f for f in parsed["failures"] if f.kind == "unsolved-goals"]
        self.assertEqual(len(errors), 1)
        self.assertEqual((errors[0].file, errors[0].line), ("MergeByProof/Orders/Solution.lean", 31))
        self.assertIn("⊢ ¬amount✝ = total", errors[0].detail)

    def test_sorry_is_reported_with_its_file(self):
        parsed = explain.parse_lean(read_fixture("lean_build_fail.txt"))
        files = {f.file for f in parsed["failures"] if f.kind == "placeholder"}
        self.assertIn("MergeByProof/Orders/Challenge.lean", files)
        self.assertIn("MergeByProof/Probe/CheatSorry.lean", files)

    def test_deprecations_are_warnings_not_failures(self):
        parsed = explain.parse_lean(read_fixture("lean_build_fail.txt"))
        self.assertTrue(any("deprecated" in w.message for w in parsed["warnings"]))
        self.assertFalse(any("deprecated" in f.message for f in parsed["failures"]))

    def test_plain_lean_output(self):
        parsed = explain.parse_lean(read_fixture("lean_plain_fail.txt"))
        self.assertEqual([f.kind for f in parsed["failures"]],
                         ["arithmetic", "false-claim", "unsolved-goals", "false-claim"])
        self.assertEqual(parsed["axioms"], {"uses_cheat": ["cheat"]})
        self.assertIsNotNone(parsed["failures"][0].counterexample)

    def test_json_output(self):
        parsed = explain.parse_lean_json(read_fixture("lean_json_fail.txt"))
        self.assertEqual([f.kind for f in parsed["failures"]],
                         ["arithmetic", "false-claim", "unsolved-goals", "false-claim"])
        self.assertEqual(parsed["failures"][2].line, 3)
        self.assertEqual(parsed["axioms"], {"uses_cheat": ["cheat"]})

    def test_comparator_verdicts(self):
        self.assertEqual([f.kind for f in explain.parse_lean(read_fixture("lean_comparator_mismatch.txt"))["failures"]
                          if f.kind != "placeholder"], ["statement-mismatch"])
        for name in ("lean_comparator_axiom.txt", "lean_comparator_sorry.txt"):
            kinds = [f.kind for f in explain.parse_lean(read_fixture(name))["failures"] if f.kind != "placeholder"]
            self.assertEqual(kinds, ["forbidden-axiom"], name)


class TestOutputParsing(unittest.TestCase):
    def test_fast_check_counterexamples(self):
        failures = explain.parse_test_output(read_fixture("fastcheck_fail.txt"))
        self.assertEqual(len(failures), 4)
        self.assertEqual(failures[0].message, "property failed: every action keeps the order legal")
        self.assertTrue(failures[0].counterexample["confirmed"])
        self.assertEqual(failures[0].counterexample["replay"], {"seed": 1881514112, "path": "0"})
        self.assertIn('"type":"ship"', failures[0].counterexample["raw"])

    def test_unrecognised_output_still_reports(self):
        failures = explain.parse_test_output("boom\nsomething broke\n")
        self.assertEqual(failures[0].kind, "test")
        self.assertIn("something broke", failures[0].detail)


class Rendering(unittest.TestCase):
    def test_a_failure_with_no_location_does_not_invent_one(self):
        failure = explain.parse_test_output(read_fixture("fastcheck_fail.txt"))[0]
        text = explain.render_failure(failure, "/nonexistent")
        self.assertTrue(text.startswith("**test**\n"))
        self.assertIn("found by running the code", text)
        self.assertIn('Replay with seed 1881514112, path "0".', text)

    def test_omega_counterexample_is_shown_once(self):
        failure = explain.parse_lean(read_fixture("lean_plain_fail.txt"))["failures"][0]
        text = explain.render_failure(failure, "/nonexistent")
        self.assertEqual(text.count("a possible counterexample may satisfy the constraints"), 1)

    def test_render_mentions_hint_and_unconfirmed_counterexample(self):
        failure = explain.parse_dafny(read_fixture("dafny_fail_cex.txt"))["failures"][0]
        text = explain.render_failure(failure, "/nonexistent")
        self.assertIn("**postcondition** at `probe/fail.dfy:4`", text)
        self.assertIn("NOT yet confirmed", text)
        self.assertIn("x = -1, y = -1", text)


if __name__ == "__main__":
    unittest.main()
