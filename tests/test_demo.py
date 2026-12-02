"""The todo-app demo, without a checker: the hooks decide as its script expects, the project it
builds is the one committed under demo/todo-app, the committed transcript is a run of it, and
the committed video was drawn from that transcript."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import HERE

DEMO = os.path.join(os.path.dirname(HERE), "demo")
REPLAY = os.path.join(DEMO, "replay.py")


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class DemoReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="mbp-demo-test-")
        events = os.path.join(cls.tmp, "events.json")
        cls.proc = subprocess.run([sys.executable, REPLAY, "--check", "--no-checker", "--events", events],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        cls.now = load(events) if os.path.exists(events) else []
        cls.captured = load(os.path.join(DEMO, "session.json"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_replay_goes_as_scripted_without_a_checker(self):
        tail = self.proc.stdout[-3000:]
        self.assertEqual(self.proc.returncode, 0, tail)
        self.assertIn("The replay went as scripted", tail)
        # Without a checker nothing may be reported as verified.
        self.assertNotIn("verifies (", self.proc.stdout)
        self.assertIn("was not checked here", self.proc.stdout)

    def test_the_committed_session_is_a_run_of_this_script(self):
        def steps(events):                 # what the script does, whatever the checker says
            return [(e["kind"], e["text"]) for e in events if e["kind"] in ("heading", "tool")]

        def asked(events):                 # decisions that need no checker
            return [e["summary"] for e in events if e["kind"] == "hook" and e.get("event") == "pre"]

        self.assertEqual(steps(self.now), steps(self.captured))
        self.assertEqual(asked(self.now), asked(self.captured))
        # With no checker the agent leaves out what it could only say about a result.
        said = iter([(e["who"], e["text"]) for e in self.captured if e["kind"] == "say"])
        for e in self.now:
            if e["kind"] == "say":
                line = (e["who"], e["text"])
                self.assertTrue(any(line == other for other in said), "not in demo/session.json: %r" % (line,))

    def test_the_captured_session_ran_with_a_checker(self):
        hooks = [e for e in self.captured if e["kind"] == "hook"]
        self.assertTrue(any("verifies (" in e["text"] for e in hooks))
        self.assertTrue(any("does not verify" in e["text"] for e in hooks))
        verdicts = [e.get("verdict") for e in self.captured if e["kind"] == "output" and e.get("verdict")]
        self.assertEqual(verdicts, ["review-required", "review-required", "eligible", "review-required"])

    def test_the_transcript_is_the_captured_session(self):
        with open(os.path.join(DEMO, "TRANSCRIPT.md"), encoding="utf-8") as fh:
            transcript = fh.read()
        for e in self.captured:
            if e["kind"] in ("say", "heading"):
                self.assertIn(e["text"], transcript)

    def test_the_published_video_was_drawn_from_this_session_by_this_script(self):
        video = os.path.join(DEMO, "video")
        record = load(os.path.join(video, "rendered.json"))
        self.assertEqual(record["session_sha256"], sha256(os.path.join(DEMO, "session.json")),
                         "demo/session.json changed after the video was made: run make_video.py --publish")
        self.assertEqual(record["script_sha256"], sha256(os.path.join(video, "make_video.py")),
                         "make_video.py changed after the video was made: run it with --publish")
        self.assertIn("merge-by-proof-todo-demo.mp4", record["files"])
        for name, digest in record["files"].items():
            self.assertEqual(digest, sha256(os.path.join(video, name)), name)

    def test_the_video_script_still_fits_the_session(self):
        if importlib.util.find_spec("PIL") is None:
            self.skipTest("Pillow is not installed")
        spec = importlib.util.spec_from_file_location("make_video", os.path.join(DEMO, "video", "make_video.py"))
        video = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(video)
        try:
            video.font("ui", 20), video.font("mono", 20)
        except SystemExit:
            self.skipTest("no usable fonts")
        script, closing = video.build_script(self.captured)
        self.assertEqual([s.act for s in script.scenes], [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(script.state["merged"]), 4)
        self.assertIn("Proved", closing)


if __name__ == "__main__":
    unittest.main()
