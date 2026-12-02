"""Shared test scaffolding: a throwaway project with a config, and fake verifiers."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plugin", "lib"))

FIXTURES = os.path.join(HERE, "fixtures")
FAKE = os.path.join(HERE, "fake")


def fixture(name: str) -> str:
    return os.path.join(FIXTURES, name)


def read_fixture(name: str) -> str:
    with open(fixture(name), encoding="utf-8") as fh:
        return fh.read()


CONFIG = {
    "version": 1,
    "learner_owned": ["exercises/ex*.dfy"],
    "modules": [
        {"name": "order", "verifier": "dafny", "root": "order",
         "spec": ["Order.spec.dfy", "Order.examples.dfy"], "impl": ["Order.impl.dfy"],
         "readback": "READBACK.md"},
        {"name": "lean-orders", "verifier": "lean", "root": "lean",
         "spec": ["MergeByProof/Orders/Spec.lean", "MergeByProof/Orders/Challenge.lean"],
         "impl": ["MergeByProof/Orders/Solution.lean"],
         "comparator": "comparator.json"},
        {"name": "tests", "verifier": "command", "root": "ts", "spec": ["spec.ts"],
         "impl": ["reducer.ts"], "command": [sys.executable, "-c", "import sys; sys.exit(0)"]},
    ],
}

FILES = {
    "order/Order.spec.dfy": "abstract module OrderSpec {\n  lemma L()\n    ensures true\n}\n",
    "order/Order.examples.dfy": "module Examples {\n  lemma Requires_HappyPath() ensures true {}\n}\n",
    "order/Order.impl.dfy": "module OrderImpl refines OrderSpec {\n  lemma L() {}\n}\n",
    "order/READBACK.md": "# Readback\n\nspec-sha256: `%s`\n\n- The happy path works. Checked by `Requires_HappyPath`.\n",
    "exercises/ex1.dfy": "method M() {}\n",
    "lean/lakefile.toml": "name = \"x\"\n",
    "lean/comparator.json": json.dumps({
        "challenge_module": "MergeByProof.Orders.Challenge",
        "solution_module": "MergeByProof.Orders.Solution",
        "theorem_names": ["MergeByProof.Orders.step_meets_spec"],
        "definition_names": ["MergeByProof.Orders.step"],
        "permitted_axioms": ["propext", "Quot.sound", "Classical.choice"]}),
    "lean/MergeByProof/Orders/Spec.lean": "def Inv : Prop := True\n",
    "lean/MergeByProof/Orders/Challenge.lean": "theorem step_meets_spec : Inv := sorry\n",
    "lean/MergeByProof/Orders/Solution.lean": "theorem step_meets_spec : Inv := trivial\n",
    "ts/spec.ts": "export const x = 1;\n",
    "ts/reducer.ts": "export const y = 2;\n",
    "notes.txt": "hello\n",
}


class ProjectCase(unittest.TestCase):
    """A temporary git repository laid out like a small merge-by-proof project."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self._tmp.name)
        self.write("mbp.json", json.dumps(CONFIG, indent=2))
        for rel, text in FILES.items():
            self.write(rel, text)
        self._env = dict(os.environ)
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ["MBP_ROOT"] = self.root
        os.environ["MBP_DAFNY"] = os.path.join(FAKE, "dafny")
        os.environ["MBP_LAKE"] = os.path.join(FAKE, "lake")
        os.environ["MBP_LEAN_SANDBOX"] = "off"
        os.environ["FAKE_DAFNY_VERIFY"] = fixture("dafny_ok.txt")
        os.environ["FAKE_DAFNY_AUDIT"] = fixture("dafny_audit_clean.txt")
        os.environ["FAKE_DAFNY_CSV"] = fixture("dafny_order.csv")
        os.environ["FAKE_LAKE_COMPARATOR"] = fixture("lean_comparator_ok.txt")
        os.environ["FAKE_LAKE_BUILD"] = fixture("lean_build_ok.txt")
        from mbp import config, verify
        verify._VERSIONS.clear()
        self.cfg = config.load(self.root)
        # Stamp the readback with the real specification hash.
        stamped = FILES["order/READBACK.md"] % verify.spec_hash(self.cfg, self.cfg.module("order"))
        self.write("order/READBACK.md", stamped)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                 "commit", "-q", "-m", "base")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def git(self, *args: str) -> str:
        return subprocess.run(["git"] + list(args), cwd=self.root, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout

    def hook(self, event: str, payload: dict):
        """Run a hook handler. Returns (exit code, parsed JSON output or raw text)."""
        from mbp import hooks
        payload = dict({"cwd": self.root, "session_id": "s1"}, **payload)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = hooks.HANDLERS[event](payload)
        text = buf.getvalue().strip()
        try:
            return code, json.loads(text) if text else None
        except ValueError:
            return code, text
