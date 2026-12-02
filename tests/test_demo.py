"""The todo-app demo replays without a checker: the hooks decide as its script expects, and
the project it builds is the one committed under demo/todo-app."""
import os
import subprocess
import sys
import unittest

from helpers import HERE

REPLAY = os.path.join(os.path.dirname(HERE), "demo", "replay.py")


class DemoReplay(unittest.TestCase):
    def test_replay_goes_as_scripted_without_a_checker(self):
        proc = subprocess.run([sys.executable, REPLAY, "--check", "--no-checker"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        tail = proc.stdout[-3000:]
        self.assertEqual(proc.returncode, 0, tail)
        self.assertIn("The replay went as scripted", tail)
        # Without a checker nothing may be reported as verified.
        self.assertNotIn("verifies (", proc.stdout)
        self.assertIn("was not checked here", proc.stdout)


if __name__ == "__main__":
    unittest.main()
