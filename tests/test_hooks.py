"""Hook handlers, fed the JSON Claude Code sends and checked against the JSON it expects back."""
import os
import unittest

from helpers import ProjectCase, fixture

from mbp import hooks


def decision(out):
    return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")


class SessionStart(ProjectCase):
    def test_states_the_rules_and_lists_modules(self):
        code, text = self.hook("session-start", {})
        self.assertEqual(code, 0)
        self.assertIn("merge-by-proof", text)
        self.assertIn("`order` (dafny, proved)", text)
        self.assertIn(hooks.UNRESOLVED_MARK, text)


class EditGuard(ProjectCase):
    def edit(self, path, new="x", tool="Edit", **extra):
        tool_input = {"file_path": os.path.join(self.root, path), "old_string": "a", "new_string": new}
        if tool == "Write":
            tool_input = {"file_path": os.path.join(self.root, path), "content": new}
        tool_input.update(extra)
        return self.hook("pre-tool-use", {"tool_name": tool, "tool_input": tool_input})[1]

    def test_spec_edit_asks_the_engineer(self):
        out = self.edit("order/Order.spec.dfy")
        self.assertEqual(decision(out), "ask")
        self.assertIn("specification for module `order`", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_examples_readback_and_comparator_config_are_specification(self):
        for path in ("order/Order.examples.dfy", "order/READBACK.md", "lean/comparator.json"):
            self.assertEqual(decision(self.edit(path)), "ask", path)

    def test_checking_configuration_asks(self):
        for path in ("mbp.json", ".github/workflows/ci.yml", ".claude/settings.json", "lean/lean-toolchain"):
            self.assertEqual(decision(self.edit(path)), "ask", path)

    def test_strict_projects_deny(self):
        import json
        with open(os.path.join(self.root, "mbp.json")) as fh:
            raw = json.load(fh)
        raw["spec_edits"] = "deny"
        self.write("mbp.json", json.dumps(raw))
        self.assertEqual(decision(self.edit("order/Order.spec.dfy")), "deny")

    def test_implementation_edit_is_left_alone(self):
        self.assertIsNone(self.edit("order/Order.impl.dfy", "lemma L() { assert true; }"))

    def test_escape_hatch_in_implementation_is_refused(self):
        for new in ("lemma {:axiom} L()", "method {:verify false} M() {}", "while true decreases * {}"):
            out = self.edit("order/Order.impl.dfy", new)
            self.assertEqual(decision(out), "deny", new)
        out = self.edit("lean/MergeByProof/Orders/Solution.lean", "axiom trust_me : False", tool="Write")
        self.assertEqual(decision(out), "deny")

    def test_placeholder_is_allowed_with_a_reminder(self):
        out = self.edit("lean/MergeByProof/Orders/Solution.lean", "theorem t : P := by sorry")
        self.assertIsNone(decision(out))
        self.assertIn("sorry", out["hookSpecificOutput"]["additionalContext"])

    def test_exercise_belongs_to_the_learner(self):
        out = self.edit("exercises/ex1.dfy", "invariant s == SumUpTo(i)")
        self.assertEqual(decision(out), "deny")
        self.assertIn("one hint at a time", out["hookSpecificOutput"]["permissionDecisionReason"])
        # Creating a new exercise is fine; changing it afterwards is not.
        self.assertIsNone(self.edit("exercises/ex9.dfy", "method M() {}", tool="Write"))

    def test_symlink_to_a_spec_is_still_the_spec(self):
        os.symlink(os.path.join(self.root, "order/Order.spec.dfy"), os.path.join(self.root, "alias.dfy"))
        self.assertEqual(decision(self.edit("alias.dfy")), "ask")

    def test_files_outside_the_project_and_uncovered_files_pass(self):
        self.assertIsNone(self.edit("notes.txt"))
        self.assertIsNone(self.hook("pre-tool-use", {"tool_name": "Edit", "tool_input": {
            "file_path": "/tmp/elsewhere.dfy", "old_string": "a", "new_string": "assume false;"}})[1])

    def test_no_config_means_no_opinion(self):
        os.remove(os.path.join(self.root, "mbp.json"))
        self.assertIsNone(self.edit("order/Order.spec.dfy"))


class BashGuard(ProjectCase):
    def concerns(self, command, cwd=None):
        return hooks.bash_concerns(self.cfg, command, cwd or self.root)

    def test_reading_is_fine(self):
        for command in ("cat order/Order.spec.dfy", "grep -n ensures order/Order.spec.dfy | head",
                        "git diff order/Order.spec.dfy", "sed -n 1,5p order/Order.spec.dfy",
                        "dafny verify order/Order.impl.dfy", "ls order", "echo hello",
                        "cp order/Order.spec.dfy /tmp/copy.dfy", "git add order && git commit -m x",
                        "find order -name '*.dfy'", "mbp ledger"):
            self.assertEqual(self.concerns(command), [], command)

    def test_writing_to_a_spec_is_caught(self):
        for command in ("sed -i s/a/b/ order/Order.spec.dfy",
                        "echo 'ensures true' > order/Order.spec.dfy",
                        "echo x >> order/Order.examples.dfy",
                        "cd order && rm Order.spec.dfy",
                        "cd 'order' && git checkout HEAD~1 -- Order.spec.dfy",
                        "cp /tmp/new.dfy order/Order.spec.dfy",
                        "mv order/Order.spec.dfy order/Old.dfy",
                        "rm order/*.dfy", "rm -rf order", "tee order/READBACK.md < /dev/null",
                        "python3 patch.py order/Order.spec.dfy",
                        "true; perl -pi -e s/a/b/ order/Order.spec.dfy",
                        "find order -name '*.spec.dfy' -delete"):
            self.assertTrue(self.concerns(command), command)

    def test_checking_configuration_is_guarded(self):
        for command in ("rm .mbp/state.json", "echo '{}' > mbp.json", "rm -rf .claude"):
            self.write(".mbp/state.json", "{}")
            self.write(".claude/settings.json", "{}")
            self.assertTrue(self.concerns(command), command)

    def test_flags_that_weaken_a_check(self):
        self.assertIn("--allow-warnings", " ".join(self.concerns("dafny verify --allow-warnings order/Order.impl.dfy")))
        self.assertTrue(self.concerns("cd lean && lake comparator --inadvisably-no-sandbox"))
        self.assertTrue(self.concerns("git commit --no-verify -m x"))

    def test_implementation_files_are_not_guarded(self):
        self.assertEqual(self.concerns("sed -i s/a/b/ order/Order.impl.dfy"), [])

    def test_hook_output(self):
        code, out = self.hook("pre-tool-use", {"tool_name": "Bash", "tool_input": {
            "command": "sed -i s/a/b/ order/Order.spec.dfy"}})
        self.assertEqual(decision(out), "ask")
        code, out = self.hook("pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertIsNone(out)

    def test_splitting_respects_quotes(self):
        self.assertEqual(hooks.split_segments("echo 'a; b' && ls | wc -l"), ["echo 'a; b'", "ls", "wc -l"])


class PostEdit(ProjectCase):
    def edited(self, path):
        return self.hook("post-tool-use", {"tool_name": "Edit", "tool_input": {
            "file_path": os.path.join(self.root, path), "old_string": "a", "new_string": "b"}})[1]

    def test_passing_module_is_confirmed(self):
        out = self.edited("order/Order.impl.dfy")
        self.assertNotIn("decision", out)
        self.assertIn("`order` verifies (23 verified, 0 errors", out["hookSpecificOutput"]["additionalContext"])

    def test_failure_comes_back_with_the_counterexample(self):
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        out = self.edited("order/Order.impl.dfy")
        self.assertEqual(out["decision"], "block")
        self.assertIn("postcondition", out["reason"])
        self.assertIn("Counterexample", out["reason"])
        self.assertIn("Do not weaken the specification", out["reason"])

    def test_placeholder_only_is_a_reminder_not_a_block(self):
        self.write("lean/MergeByProof/Orders/Solution.lean", "theorem t : Inv := by sorry\n")
        out = self.edited("lean/MergeByProof/Orders/Solution.lean")
        self.assertNotIn("decision", out)
        self.assertIn("unproved placeholders", out["hookSpecificOutput"]["additionalContext"])

    def test_unrelated_file_is_ignored(self):
        self.assertIsNone(self.edited("notes.txt"))

    def test_missing_verifier_is_reported_not_hidden(self):
        os.environ["MBP_DAFNY"] = "/nonexistent/dafny"
        out = self.edited("order/Order.impl.dfy")
        self.assertIn("was not checked here", out["hookSpecificOutput"]["additionalContext"])

    def test_shell_command_that_changed_a_module_triggers_a_check(self):
        self.hook("session-start", {})
        run = lambda: self.hook("post-tool-use", {"tool_name": "Bash", "tool_input": {"command": "x"}})[1]
        self.assertIsNone(run())
        self.write("order/Order.impl.dfy", "module OrderImpl refines OrderSpec {\n  lemma L() { }\n}\n")
        self.assertIn("`order` verifies", run()["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(run())   # same contents: not checked twice


class StopGate(ProjectCase):
    def setUp(self):
        super().setUp()
        self.hook("session-start", {})

    def touch(self):
        self.write("order/Order.impl.dfy", "module OrderImpl refines OrderSpec {\n  lemma L() { }\n}\n")

    def test_nothing_touched_nothing_checked(self):
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")   # would fail if it ran
        self.assertEqual(self.hook("stop", {}), (0, None))

    def test_touched_and_passing_may_stop(self):
        self.touch()
        self.assertEqual(self.hook("stop", {}), (0, None))

    def test_touched_and_failing_may_not_stop(self):
        self.touch()
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        code, out = self.hook("stop", {"last_assistant_message": "All done!"})
        self.assertEqual(out["decision"], "block")
        self.assertIn("`order` does not verify", out["reason"])
        self.assertIn(hooks.UNRESOLVED_MARK, out["reason"])

    def test_saying_so_plainly_is_the_way_out(self):
        self.touch()
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        message = "I could not prove it.\nMBP-UNRESOLVED: order: StepPreservesInv fails for Created + Ship."
        self.assertEqual(self.hook("stop", {"last_assistant_message": message}), (0, None))
        # Naming a different module is not enough.
        for not_enough in ("MBP-UNRESOLVED: lean-orders: something else",
                           "MBP-UNRESOLVED: order:",            # no reason given
                           "the order module is MBP-UNRESOLVED"):
            out = self.hook("stop", {"last_assistant_message": not_enough})[1]
            self.assertEqual(out["decision"], "block", not_enough)

    def test_without_a_session_baseline_falls_back_to_git(self):
        self.touch()
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_buggy_order.txt")
        code, out = self.hook("stop", {"session_id": "never-started"})
        self.assertEqual(out["decision"], "block")


class Dispatch(ProjectCase):
    def test_a_broken_guard_does_not_wave_the_action_through(self):
        original = hooks.HANDLERS["pre-tool-use"]
        hooks.HANDLERS["pre-tool-use"] = lambda payload: 1 / 0
        try:
            import io
            import sys
            stdin, sys.stdin = sys.stdin, io.StringIO("{}")
            try:
                self.assertEqual(hooks.main("pre-tool-use"), 1)
            finally:
                sys.stdin = stdin
        finally:
            hooks.HANDLERS["pre-tool-use"] = original


if __name__ == "__main__":
    unittest.main()
