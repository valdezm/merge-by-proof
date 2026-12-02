import json
import os
import unittest

from helpers import CONFIG, ProjectCase

from mbp import config


class Globs(unittest.TestCase):
    def test_star_does_not_cross_directories(self):
        self.assertTrue(config.glob_to_regex("a/*.dfy").match("a/x.dfy"))
        self.assertFalse(config.glob_to_regex("a/*.dfy").match("a/b/x.dfy"))

    def test_double_star_does(self):
        self.assertTrue(config.glob_to_regex("a/**/*.dfy").match("a/b/c/x.dfy"))
        self.assertTrue(config.glob_to_regex("a/**/*.dfy").match("a/x.dfy"))
        self.assertTrue(config.glob_to_regex(".claude/**").match(".claude/hooks/x.py"))


class Classification(ProjectCase):
    def test_classes(self):
        expect = {
            "order/Order.spec.dfy": ("spec", "order"),
            "order/Order.examples.dfy": ("spec", "order"),
            "order/READBACK.md": ("spec", "order"),
            "order/Order.impl.dfy": ("impl", "order"),
            "lean/comparator.json": ("spec", "lean-orders"),
            "lean/MergeByProof/Orders/Solution.lean": ("impl", "lean-orders"),
            "lean/lakefile.toml": ("protected", None),
            "lean/lean-toolchain": ("protected", None),
            "mbp.json": ("protected", None),
            ".github/workflows/ci.yml": ("protected", None),
            ".claude/settings.json": ("protected", None),
            ".mbp/state.json": ("protected", None),
            "exercises/ex1.dfy": ("learner", None),
            "notes.txt": ("uncovered", None),
        }
        for path, (cls, module) in expect.items():
            got_cls, got_module = self.cfg.classify(path)
            self.assertEqual((got_cls, got_module.name if got_module else None), (cls, module), path)

    def test_paths_are_normalised(self):
        self.assertEqual(self.cfg.classify("./order/../order/Order.spec.dfy")[0], "spec")

    def test_files_lists_what_exists(self):
        m = self.cfg.module("order")
        self.assertEqual(self.cfg.files(m, "impl"), ["order/Order.impl.dfy"])
        self.assertEqual(self.cfg.files(m, "spec"),
                         ["order/Order.examples.dfy", "order/Order.spec.dfy", "order/READBACK.md"])


class Validation(ProjectCase):
    def reload(self, change):
        raw = json.loads(json.dumps(CONFIG))
        change(raw)
        self.write("mbp.json", json.dumps(raw))
        return config.load(self.root)

    def test_a_test_command_cannot_claim_to_be_a_proof(self):
        with self.assertRaises(config.ConfigError):
            self.reload(lambda raw: raw["modules"][2].update(tier="proved"))

    def test_unknown_verifier(self):
        with self.assertRaises(config.ConfigError):
            self.reload(lambda raw: raw["modules"][0].update(verifier="vibes"))

    def test_duplicate_module(self):
        with self.assertRaises(config.ConfigError):
            self.reload(lambda raw: raw["modules"].append(dict(raw["modules"][0])))

    def test_missing_config(self):
        os.remove(os.path.join(self.root, "mbp.json"))
        os.environ.pop("MBP_ROOT")
        self.assertIsNone(config.find_root(self.root))


if __name__ == "__main__":
    unittest.main()
