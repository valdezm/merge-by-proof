import unittest

import helpers  # noqa: F401  (sets up the import path)

from mbp import textscan


def rules(text, path):
    return sorted((f.rule, f.severity, f.line) for f in textscan.scan_text(text, path))


class Scan(unittest.TestCase):
    def test_dafny_escape_hatches(self):
        text = (
            "lemma {:axiom} B(x: int) ensures x * x >= 0\n"
            "method {:verify false} C() {}\n"
            "method D() decreases * { }\n"
            "method A(x: int) { assume x >= 0; }\n"
            "method E(x: int) { expect x >= 0; }\n"
        )
        self.assertEqual(rules(text, "a.dfy"), [
            ("assume", "placeholder", 4), ("axiom-attribute", "forbidden", 1),
            ("decreases-star", "forbidden", 3), ("expect", "note", 5),
            ("verify-false", "forbidden", 2)])

    def test_comments_and_strings_are_ignored(self):
        text = (
            "// assume nothing {:axiom}\n"
            "/* assume\n   /* nested {:verify false} */ still a comment: assume */\n"
            'method M() { print "assume {:axiom}"; }\n'
        )
        self.assertEqual(rules(text, "a.dfy"), [])

    def test_line_numbers_survive_block_comments(self):
        text = "/* one\n two\n three */\nmethod M() { assume false; }\n"
        self.assertEqual(rules(text, "a.dfy"), [("assume", "placeholder", 4)])

    def test_lean(self):
        text = (
            "theorem t : 1 = 1 := by sorry\n"
            "axiom trust_me : False\n"
            "private axiom also : False\n"
            "theorem u : True := by native_decide\n"
            "-- sorry in a comment\n"
            "/- axiom in a block /- nested sorry -/ -/\n"
            "def axiomatic := 1\n"
            "set_option debug.skipKernelTC true in\n"
        )
        self.assertEqual(rules(text, "a.lean"), [
            ("axiom", "forbidden", 2), ("axiom", "forbidden", 3),
            ("native-decide", "forbidden", 4), ("skip-kernel", "forbidden", 8),
            ("sorry", "placeholder", 1)])

    def test_skip_rules_for_challenge_files(self):
        found = textscan.scan_text("theorem t : P := sorry\n", "Challenge.lean", skip_rules=("sorry",))
        self.assertEqual(found, [])

    def test_tests_that_test_nothing(self):
        text = (
            'test.skip("a", () => {});\n'
            'it.only("b", () => {});\n'
            "fc.pre(false);\n"
            "next(1); exit(0);\n"
        )
        self.assertEqual(rules(text, "a.test.ts"), [
            ("focused-test", "forbidden", 2), ("skipped-test", "forbidden", 1),
            ("vacuous-property", "forbidden", 3)])

    def test_unknown_language_is_not_scanned(self):
        self.assertEqual(textscan.scan_text("assume sorry", "notes.txt"), [])


if __name__ == "__main__":
    unittest.main()
