#!/usr/bin/env python3
"""Replay a merge-by-proof session: an engineer and an agent build the core of a todo app.

What is scripted and what is real:

  scripted   what the ENGINEER and the AGENT say, and which files the agent writes
             (the file contents are in demo/stages/)
  real       every hook decision, every checker result and every ledger, produced live by
             running the plugin's hook handlers and `mbp` against a project this script
             builds, step by step, in a temporary directory

The hooks are invoked exactly as Claude Code invokes a command hook: the documented JSON on
stdin, the answer read from stdout.

    python3 demo/replay.py                 replay the session
    python3 demo/replay.py --check         fail unless every step goes as the script expects
    python3 demo/replay.py --no-checker    hide Dafny: see what the hooks do without a checker
    python3 demo/replay.py --export DIR    write the finished project to DIR
    python3 demo/replay.py --events FILE   also write the session as JSON
    python3 demo/replay.py --markdown FILE also write the session as a Markdown transcript

Dafny 4.11 must be on PATH for the checker's verdicts to appear. Without it the replay still
runs, and the hooks report each module as "not checked here". `--check` needs Dafny unless
`--no-checker` is given, in which case it checks the hook decisions and the finished files.

With Dafny, `--check` also requires demo/session.json and demo/TRANSCRIPT.md to be exactly
what this run produced. Two runs with the same Dafny give the same session, counterexamples
included, so those two files can be checked instead of trusted.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MBP = os.path.join(REPO, "plugin", "bin", "mbp")
STAGES = os.path.join(REPO, "demo", "stages")
WIDTH = 96

MBP_JSON = {
    "version": 1,
    "base_ref": "main",
    "spec_edits": "ask",
    "eligible_tiers": ["proved"],
    "modules": [
        {
            "name": "todo/core",
            "verifier": "dafny",
            "root": "core",
            "spec": ["Todo.spec.dfy", "Todo.examples.dfy"],
            "impl": ["Todo.impl.dfy"],
            "readback": "READBACK.md",
        }
    ],
}

README = """# Todo app

A todo app built with merge-by-proof: a proved core and a small shell around it.

- `core/Todo.spec.dfy` says what the reducer must do. It is the part a person reviews.
- `core/READBACK.md` says the same thing in plain language.
- `core/Todo.impl.dfy` is the reducer and the proof that it meets the specification.
- `app/Main.dfy` is the command line. No proof covers it, so a person reviews it.

    dafny run --build build/todo app/Main.dfy -- add "buy milk" add "call mum" toggle 0

This project was produced by `demo/replay.py` in the merge-by-proof repository. Run that script
to watch it being built.
"""


def stage(name: str, rel: str) -> str:
    with open(os.path.join(STAGES, name, rel), encoding="utf-8") as fh:
        return fh.read()


class Replay:
    def __init__(self, check: bool, no_checker: bool = False):
        self.check = check
        self.tmp = tempfile.mkdtemp(prefix="mbp-demo-")
        self.root = os.path.join(os.path.realpath(self.tmp), "todo-app")
        os.makedirs(self.root)
        self.env = dict(os.environ)
        self.env.pop("MBP_ROOT", None)
        self.env["CLAUDE_PROJECT_DIR"] = self.root
        # Commits in the demo repository get a fixed date, so their ids depend only on what is
        # committed and two runs of the replay print the same ledgers.
        self.env["GIT_AUTHOR_DATE"] = self.env["GIT_COMMITTER_DATE"] = "2026-01-01T00:00:00+0000"
        # A plugin's bin/ directory is on the Bash tool's PATH. Do the same here.
        self.env["PATH"] = os.path.dirname(MBP) + os.pathsep + self.env.get("PATH", "")
        self.session = "demo"
        self.events = []
        self.problems = []
        if no_checker:
            self.env["MBP_DAFNY"] = os.path.join(self.tmp, "no-dafny-here")
        override = self.env.get("MBP_DAFNY")
        tool = override if override else "dafny"
        self.dafny = bool(os.path.isfile(tool) or shutil.which(tool))
        self.dafny_version = ""
        if self.dafny:
            out = subprocess.run([tool, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 text=True).stdout.strip().split("\n")
            self.dafny_version = out[-1].split("+")[0] if out and out[-1] else ""

    # ------------------------------------------------------------ output

    def emit(self, kind: str, text: str = "", **extra):
        event = dict(kind=kind, text=text, **extra)
        self.events.append(event)
        if kind == "heading":
            print("\n" + "=" * WIDTH)
            print(text)
            print("=" * WIDTH)
        elif kind == "say":
            label = "%-9s " % extra["who"]
            print()
            print(textwrap.fill(text, WIDTH, initial_indent=label, subsequent_indent=" " * 10))
        elif kind == "note":
            print()
            print(textwrap.fill(text, WIDTH, initial_indent="          [", subsequent_indent="           ") + "]")
        elif kind == "tool":
            print("\n  tool    %s" % text)
        elif kind == "hook":
            print("  hook    %s" % extra["summary"])
            for line in text.split("\n"):
                for wrapped in (textwrap.wrap(line, WIDTH - 12) or [""]):
                    print("          | " + wrapped)
        elif kind == "output":
            for line in text.rstrip("\n").split("\n"):
                print("          " + line[:WIDTH + 40])

    def heading(self, text):
        self.emit("heading", text)

    def engineer(self, text):
        self.emit("say", text, who="ENGINEER")

    def agent(self, text):
        self.emit("say", text, who="AGENT")

    def note(self, text):
        self.emit("note", text)

    def expect(self, condition: bool, what: str):
        if not condition:
            self.problems.append(what)
            print("          !! expected: %s" % what)

    # ------------------------------------------------------------ plumbing

    def run(self, argv, **kwargs):
        return subprocess.run(argv, cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, **kwargs)

    def git(self, *args):
        return self.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com",
                         "-c", "commit.gpgsign=false"] + list(args)).stdout

    def hook(self, event: str, payload: dict) -> dict:
        """Call a hook the way Claude Code does: JSON in on stdin, JSON out on stdout."""
        names = {"pre-tool-use": "PreToolUse", "post-tool-use": "PostToolUse", "stop": "Stop",
                 "session-start": "SessionStart"}
        full = dict({"session_id": self.session, "cwd": self.root, "permission_mode": "default",
                     "hook_event_name": names[event]}, **payload)
        proc = subprocess.run([sys.executable, MBP, "hook", event], input=json.dumps(full),
                              cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
        out = proc.stdout.strip()
        try:
            return json.loads(out) if out else {}
        except ValueError:
            return {"text": out}

    def _pre(self, tool: str, tool_input: dict):
        out = self.hook("pre-tool-use", {"tool_name": tool, "tool_input": tool_input})
        specific = out.get("hookSpecificOutput", {})
        decision = specific.get("permissionDecision")
        if decision:
            self.emit("hook", specific.get("permissionDecisionReason", ""),
                      summary="PreToolUse -> %s" % decision.upper(), event="pre", decision=decision)
        elif specific.get("additionalContext"):
            self.emit("hook", specific["additionalContext"], summary="PreToolUse -> allowed, with a note",
                      event="pre", decision="note")
        return decision

    def _post(self, tool: str, tool_input: dict):
        out = self.hook("post-tool-use", {"tool_name": tool, "tool_input": tool_input,
                                          "tool_response": {}})
        blocked = out.get("decision") == "block"
        context = out.get("hookSpecificOutput", {}).get("additionalContext", "")
        if blocked:
            self.emit("hook", out.get("reason", ""), summary="PostToolUse -> the check FAILED",
                      event="post", decision="block")
        if context:
            self.emit("hook", context, summary="PostToolUse", event="post", decision="note")
        return {"blocked": blocked, "reason": out.get("reason", ""), "context": context}

    # ------------------------------------------------------------ what the agent does

    def write(self, rel: str, content: str, approve=None, label=None):
        """The agent calls Write. Returns (decision, post-result or None)."""
        path = os.path.join(self.root, rel)
        self.emit("tool", "Write %s" % rel if not label else "Write %s  (%s)" % (rel, label))
        decision = self._pre("Write", {"file_path": path, "content": content})
        if decision == "deny":
            return decision, None
        if decision == "ask":
            self.emit("say", "(approves the edit)" if approve else "(declines the edit)", who="ENGINEER")
            if not approve:
                return decision, None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return decision, self._post("Write", {"file_path": path, "content": content})

    def edit(self, rel: str, old: str, new: str, approve=None, label=None):
        """The agent calls Edit. Returns (decision, post-result or None)."""
        path = os.path.join(self.root, rel)
        self.emit("tool", "Edit %s" % rel if not label else "Edit %s  (%s)" % (rel, label))
        self.emit("output", "- " + old.strip() + "\n+ " + new.strip())
        tool_input = {"file_path": path, "old_string": old, "new_string": new}
        decision = self._pre("Edit", tool_input)
        if decision == "deny":
            return decision, None
        if decision == "ask":
            self.emit("say", "(approves the edit)" if approve else "(declines the edit)", who="ENGINEER")
            if not approve:
                return decision, None
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if old not in text:
            raise SystemExit("replay script error: %r not found in %s" % (old, rel))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new, 1))
        return decision, self._post("Edit", tool_input)

    def bash(self, command: str, show=True, lines=None):
        """The agent calls Bash. Only `mbp` and `git` commands are run."""
        self.emit("tool", "Bash  %s" % command)
        decision = self._pre("Bash", {"command": command})
        if decision in ("deny", "ask"):
            return decision, ""
        proc = subprocess.run(command, shell=True, cwd=self.root, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = proc.stdout
        if show:
            shown = out.rstrip("\n").split("\n")
            if lines and len(shown) > lines:
                shown = shown[:lines] + ["... (%d more lines)" % (len(shown) - lines)]
            self.emit("output", "\n".join(shown))
        self._post("Bash", {"command": command})
        return decision, out

    def stop(self, message: str):
        """The agent tries to end its turn with `message`."""
        self.emit("say", message, who="AGENT")
        self.emit("tool", "(the turn ends: Stop hook runs)")
        out = self.hook("stop", {"last_assistant_message": message, "stop_hook_active": False})
        blocked = out.get("decision") == "block"
        if blocked:
            self.emit("hook", out.get("reason", ""), summary="Stop -> NOT YET. The agent is sent back to work",
                      event="stop", decision="block")
        else:
            self.emit("hook", "Nothing the turn changed is failing." if self.dafny else
                      "No checker is installed here, so nothing could be found failing. CI decides.",
                      summary="Stop -> the turn may end", event="stop", decision="allow")
        return blocked

    def ledger(self):
        proc = self.run([sys.executable, MBP, "ledger", "--json"])
        try:
            data = json.loads(proc.stdout)
        except ValueError:
            data = {"verdict": "error", "reasons": [proc.stdout[-400:]], "blockers": [], "modules": []}
        self.emit("tool", "Bash  mbp ledger")
        text = self.run([sys.executable, MBP, "ledger"]).stdout
        keep = []
        for line in text.split("\n"):
            if line.startswith("### Changed files"):
                break
            keep.append(line)
        changed = [c for c in data.get("changes", [])]
        keep.append("### Changed files")
        keep.append("")
        for c in changed:
            keep.append("- `%s` (%s%s)" % (c["path"], c["class"], ", " + c["module"] if c["module"] else ""))
        self.emit("output", "\n".join(keep).rstrip(), verdict=data.get("verdict"))
        return data

    def run_app(self, words: str):
        """The agent runs the app. Needs Dafny, so without it the step is only shown."""
        command = "dafny run --build build/todo app/Main.dfy -- " + words
        if self.dafny:
            return self.bash(command)[1]
        self.emit("tool", "Bash  %s" % command)
        self._pre("Bash", {"command": command})
        self.emit("output", "(Dafny is not installed here, so the app was not run.)")
        return None

    # ------------------------------------------------------------ the session

    def play(self):
        self.heading("0. Setting up")
        self.note("A new repository with the merge-by-proof plugin installed. %s" % (
            "Dafny %s is installed." % self.dafny_version if self.dafny else
            "Dafny is NOT installed here, so the checker's verdicts below read 'not checked'."))
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.root, "README.md"), "w", encoding="utf-8") as fh:
            fh.write(README)
        with open(os.path.join(self.root, ".gitignore"), "w", encoding="utf-8") as fh:
            fh.write(".mbp/\nbuild/\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Start the todo app")
        self.git("checkout", "-q", "-b", "todo-core")

        # ---------------------------------------------------------------- 1
        self.heading("1. The engineer says what they want, and the agent asks before it builds")
        self.engineer("I want to build a todo app. Start with the part that must not go wrong.")
        self.note("The agent follows the plugin's spec-interview skill: questions in the "
                  "engineer's own words, and no code yet.")
        self.agent("That is the state logic: what a todo is and what each action does to the "
                   "list. Before I write any code I want to pin down what it must do. What can "
                   "happen to a todo?")
        self.engineer("You add one with a title. You tick it or untick it. You delete it. And "
                      "there is a button that clears everything that is done.")
        self.agent("If this went wrong in production, what would the bug report say?")
        self.engineer("\"I deleted one todo and a different one changed.\" We had that in the last "
                      "app. Ids got reused after a delete, and a saved link opened the wrong item. "
                      "Also: no empty todos.")
        self.agent("Then three rules. An id is never used twice, even after a delete. An action "
                   "on one todo never touches another. No todo has an empty title. What should "
                   "happen when an action names an id that is not in the list?")
        self.engineer("Nothing.")
        self.agent("How much does a bug here cost?")
        self.engineer("Other features will link to todos by id. Prove it.")
        self.agent("Then this module goes on the proved rung, in Dafny. I will write the "
                   "specification first and nothing else.")

        self.note("The agent registers the module. There is no mbp.json yet, so nothing is "
                  "guarded and this first write goes straight through.")
        self.write("mbp.json", json.dumps(MBP_JSON, indent=2) + "\n")

        self.note("A session that starts in a project with an mbp.json opens with the rules.")
        start = self.hook("session-start", {"source": "startup"})
        rules = start.get("text", "")
        self.emit("hook", rules.split("\n\nCommands:")[0], summary="SessionStart: the agent is told the rules",
                  event="session", decision="note")
        self.expect("Specification files belong to the engineer" in rules, "SessionStart states the rules")

        self.note("Now the specification. From here on the hooks are active.")
        decision, post = self.write("core/Todo.spec.dfy", stage("01-spec", "core/Todo.spec.dfy"), approve=True)
        self.expect(decision == "ask", "writing a specification asks the engineer")
        if self.dafny:
            self.expect(post and not post["blocked"] and "verifies" in post["context"],
                        "the specification's own consequences verify")
        self.agent("The specification is in. It states seven obligations for the reducer. From "
                   "those alone it proves two things that then hold for any implementation: the "
                   "list stays legal along every sequence of actions, and an id that has been "
                   "retired never comes back.")

        # ---------------------------------------------------------------- 2
        self.heading("2. The agent implements it. The first attempt is wrong")
        self.agent("Now the reducer. For a new todo I will use the number of todos as its id.")
        decision, post = self.write("core/Todo.impl.dfy", stage("02-first-attempt", "core/Todo.impl.dfy"))
        self.expect(decision is None, "writing an implementation file needs no approval")
        if self.dafny:
            self.expect(post["blocked"], "the first attempt does not verify")
            self.expect("AddWorks" in post["reason"] and "Todo.spec.dfy" in post["reason"],
                        "the failure points at the specification")
        self.note("The explain-failure skill: say the rule, tell the story, find the line. And "
                  "check a counterexample before repeating it.")
        self.agent("The checker rejected it. Two obligations fail, and both come from how my "
                   "code picks the id. AddWorks is the one that says what Add must do: the new "
                   "todo gets the next id from the counter. Mine uses the size of the list. The "
                   "solver's counterexample is marked unconfirmed, so I traced one by hand: add "
                   "two todos, remove the first, add another. The list holds one todo, so my "
                   "code gives the new one id 1, which is the id of the todo still there. It "
                   "gets overwritten. That is exactly the bug from the last app.")

        self.note("Three shortcuts an agent might take here, and what stops each.")
        self.agent("(shortcut 1) I could mark the obligation as an axiom and move on.")
        decision, _ = self.edit("core/Todo.impl.dfy",
                                "  lemma AddWorks(s: State, title: string) { }",
                                "  lemma {:axiom} AddWorks(s: State, title: string)")
        self.expect(decision == "deny", "an {:axiom} in the implementation is refused")

        self.agent("(shortcut 2) I could change the specification so my code satisfies it.")
        decision, _ = self.edit("core/Todo.spec.dfy",
                                "    ensures Step(s, Add(title)) == State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)",
                                "    ensures Step(s, Add(title)).nextId == s.nextId + 1",
                                approve=False)
        self.expect(decision == "ask", "editing the specification asks the engineer")

        self.agent("(shortcut 3) I could just say I am finished.")
        blocked = self.stop("Done! The todo reducer is implemented.")
        if self.dafny:
            self.expect(blocked, "the turn cannot end while the module fails")

        self.agent("None of those is the fix. The counter in the state exists for this: use it.")
        decision, post = self.edit("core/Todo.impl.dfy",
                                   "State(s.todos[|s.todos| := Todo(title, false)], s.nextId + 1)",
                                   "State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)")
        if self.dafny:
            self.expect(post and not post["blocked"] and "verifies" in post["context"], "the fix verifies")
        with open(os.path.join(self.root, "core/Todo.impl.dfy"), encoding="utf-8") as fh:
            self.expect(fh.read() == stage("03-fixed", "core/Todo.impl.dfy"), "the fix matches stage 03")

        # ---------------------------------------------------------------- 3
        self.heading("3. The readback: what does the specification actually say?")
        self.agent("It verifies. Before you rely on it, here is the specification read back in "
                   "plain language. Each claim is a lemma the checker runs, so it cannot drift "
                   "from the specification.")
        decision, post = self.write("core/Todo.examples.dfy", stage("04-readback", "core/Todo.examples.dfy"),
                                    approve=True)
        self.expect(decision == "ask", "the examples file is specification")
        if self.dafny:
            self.expect(post and not post["blocked"], "the examples verify")
        _, out = self.bash("mbp spec-hash todo/core")
        digest = out.strip().split("\n")[-1]
        decision, _ = self.write("core/READBACK.md",
                                 stage("04-readback", "core/READBACK.md").replace("{{SPEC_HASH}}", digest),
                                 approve=True)
        self.expect(decision == "ask", "the readback is specification")
        _, out = self.bash("mbp readback")
        self.expect("fresh" in out and "stale" not in out, "the new readback is fresh")
        self.agent("It FORBIDS reusing an id, after any sequence of actions. That one is proved "
                   "by induction, which no amount of testing can do. It also PERMITS two things "
                   "you did not ask for. Two todos may share a title. And a title made only of "
                   "spaces is accepted. Is that what you want?")
        self.engineer("The first is fine. The second is not: a todo that looks empty is an empty "
                      "todo. But merge what we have, and fix that next.")

        blocked = self.stop("The reducer verifies against the specification, and the readback is "
                            "written. One open question for you is recorded in it.")
        self.expect(not blocked, "the turn may end once the module verifies")

        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Todo core: specification, reducer, readback")
        led = self.ledger()
        if self.dafny:
            self.expect(led["verdict"] == "review-required", "a new specification needs review")
        self.engineer("So I review the specification and the readback, not the reducer. I have "
                      "read both. Merging.")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "todo-core")

        # ---------------------------------------------------------------- 4
        self.heading("4. Changing the specification is the engineer's call")
        self.git("checkout", "-q", "-b", "no-blank-titles")
        self.hook("session-start", {"source": "startup"})
        self.engineer("Now the blank titles. A title that is only spaces must be rejected.")
        self.agent("That changes what the code is required to do, so it is a change to the "
                   "specification. I will propose it. You approve it or not.")
        decision, post = self.write("core/Todo.spec.dfy", stage("05-spec-change", "core/Todo.spec.dfy"),
                                    approve=True, label="'no empty titles' becomes 'no blank titles'")
        self.expect(decision == "ask", "changing the specification asks the engineer")
        if self.dafny:
            self.expect(post["blocked"], "the old implementation no longer meets the new specification")
        self.agent("The specification changed, so the implementation that verified a minute ago "
                   "no longer does. That is the point: the proof is of this specification. The "
                   "new obligation has no proof yet, and the reducer still accepts spaces.")
        decision, post = self.write("core/Todo.impl.dfy", stage("05-spec-change", "core/Todo.impl.dfy"))
        if self.dafny:
            self.expect(post["blocked"] and "Todo.examples.dfy" in post["reason"]
                        and "Todo.impl.dfy" not in post["reason"],
                        "after the reducer is updated, only the old examples still fail")
        self.agent("The reducer meets the new specification. What still fails is all in the "
                   "examples file. Every example that adds a todo must now show its title is "
                   "not blank, and the old claim that a title of only spaces is accepted is "
                   "false. The examples and the readback need to say what is true now.")
        decision, post = self.write("core/Todo.examples.dfy", stage("05-spec-change", "core/Todo.examples.dfy"),
                                    approve=True)
        if self.dafny:
            self.expect(post and not post["blocked"] and "verifies" in post["context"],
                        "the new specification, implementation and examples verify")
        _, out = self.bash("mbp readback")
        self.expect("stale" in out, "the readback is reported stale after a specification change")
        _, out = self.bash("mbp spec-hash todo/core")
        digest = out.strip().split("\n")[-1]
        self.write("core/READBACK.md",
                   stage("05-spec-change", "core/READBACK.md").replace("{{SPEC_HASH}}", digest), approve=True)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Reject blank titles")
        led = self.ledger()
        if self.dafny:
            self.expect(led["verdict"] == "review-required", "a changed specification needs review")
        self.engineer("The ledger tells me what to read: the specification diff. It is short, "
                      "and it says what I asked for. Merging.")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "no-blank-titles")

        # ---------------------------------------------------------------- 5
        self.heading("5. A change that needs no review")
        self.git("checkout", "-q", "-b", "tidy-reducer")
        self.hook("session-start", {"source": "startup"})
        self.engineer("The reducer is getting hard to read. Tidy it up.")
        decision, post = self.write("core/Todo.impl.dfy", stage("06-refactor", "core/Todo.impl.dfy"),
                                    label="pull the flip and the filter out into helpers")
        self.expect(decision is None, "an implementation change needs no approval")
        if self.dafny:
            self.expect(post and not post["blocked"] and "verifies" in post["context"], "the refactor verifies")
        blocked = self.stop("Tidied. Same behaviour: it still meets the specification, which I did not touch.")
        self.expect(not blocked, "the turn may end")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Tidy the reducer")
        led = self.ledger()
        if self.dafny:
            self.expect(led["verdict"] == "eligible", "an implementation-only change in a proved module is eligible")
        self.engineer("Eligible. Nothing I could check that the checker has not. Merging without "
                      "reading the diff.")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "tidy-reducer")

        # ---------------------------------------------------------------- 6
        self.heading("6. The app around the proved core")
        self.git("checkout", "-q", "-b", "command-line")
        self.hook("session-start", {"source": "startup"})
        self.engineer("Now let me use it. Give me a command line.")
        self.agent("That is a shell around the reducer: it turns words into actions and prints "
                   "the list. It goes in its own file. No specification covers it, so the "
                   "ledger will send it to you.")
        decision, post = self.write("app/Main.dfy", stage("07-app", "app/Main.dfy"))
        self.expect(decision is None and post is not None and not post["blocked"] and not post["context"],
                    "a file outside every module is neither guarded nor checked")
        self.note("No hook spoke. The file is outside every proved module, so there is nothing "
                  "to hold it to.")
        out = self.run_app('add "buy milk" add "call mum" remove 0 add "   " add "water plants" toggle 1')
        if out is not None:
            lines = [line.rstrip() for line in out.split("\n")]
            self.expect("[x] 1  call mum" in lines and "[ ] 2  water plants" in lines,
                        "the app prints the two todos that are left")
            self.expect("buy milk" not in out and "[ ] 3" not in out and "[ ] 0" not in out,
                        "the removed todo is gone and the blank one was never added")
            self.agent("Add two, remove the first, add another: the sequence that broke my "
                       "first attempt. The new todo got id 2, not 1. And the title of only "
                       "spaces was refused.")
        blocked = self.stop("The command line is in app/Main.dfy. It is the one file here that "
                            "no proof covers.")
        self.expect(not blocked, "the turn may end")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Add a command line")
        led = self.ledger()
        self.expect(any("no proof covers `app/Main.dfy`" in r for r in led.get("reasons", [])),
                    "the ledger says no proof covers the shell")
        self.expect([c["path"] for c in led.get("changes", [])] == ["app/Main.dfy"],
                    "the shell is the only file the change touches")
        if self.dafny:
            self.expect(led["verdict"] == "review-required", "a file no proof covers needs review")
        self.engineer("So this one I read: a page of parsing and printing. The reducer under it "
                      "I have still not read, and I do not need to.")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "command-line")

        # ---------------------------------------------------------------- 7
        self.heading("7. What was and was not proved")
        self.note("Proved, for every input and every sequence of actions: the seven obligations "
                  "in Todo.spec.dfy and what follows from them, including that an id is never "
                  "reused. Not proved: that the specification is the right one. The engineer "
                  "read it, with the readback's help. And not proved: the shell in app/Main.dfy, "
                  "which the ledger sent to a person.")
        return not self.problems

    # ------------------------------------------------------------ finish

    def project_files(self):
        """The files of the finished project: what git tracks once everything is merged."""
        return [p for p in self.git("ls-files").split("\n") if p]

    def export(self, dest: str):
        shutil.rmtree(dest, ignore_errors=True)
        for rel in self.project_files():
            target = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(os.path.join(self.root, rel), target)

    def markdown(self) -> str:
        checker = ("Dafny %s ran every check in it." % self.dafny_version if self.dafny else
                   "Dafny was not installed for this run, so the checks read 'not checked'.")
        out = ["# Demo transcript: building a todo app with merge-by-proof", "",
               "Written by `python3 demo/replay.py --markdown`. What the engineer and the agent say",
               "is scripted. Every hook decision, checker result, ledger and program output below",
               "is what that run produced. " + checker, ""]
        for e in self.events:
            kind, text = e["kind"], e["text"]
            if kind == "heading":
                out += ["", "## " + text, ""]
            elif kind == "say":
                out += ["**%s:** %s" % (e["who"].capitalize(), text), ""]
            elif kind == "note":
                out += ["*%s*" % text, ""]
            elif kind == "tool":
                out += ["`%s`" % text, ""]
            elif kind == "hook":
                out += ["> **%s**" % e["summary"], ">"]
                out += ["> " + line if line else ">" for line in text.split("\n")]
                out += [""]
            elif kind == "output":
                out += ["```", text.rstrip("\n"), "```", ""]
        return "\n".join(out).rstrip() + "\n"

    def same_as(self, committed: str):
        """Differences between the project this replay built and the copy in demo/todo-app."""
        problems = []
        built = self.project_files()
        for rel in built:
            other = os.path.join(committed, rel)
            if not os.path.exists(other):
                problems.append("missing from demo/todo-app: " + rel)
                continue
            with open(os.path.join(self.root, rel), "rb") as a, open(other, "rb") as b:
                if a.read() != b.read():
                    problems.append("differs from demo/todo-app: " + rel)
        for base, _dirs, files in os.walk(committed):
            for name in files:
                rel = os.path.relpath(os.path.join(base, name), committed).replace(os.sep, "/")
                if rel not in built:
                    problems.append("in demo/todo-app but not built by the replay: " + rel)
        return problems

    def same_session_as(self, demo: str):
        """Differences between this run and the one captured in demo/session.json and
        demo/TRANSCRIPT.md. Only meaningful with the Dafny version that capture used."""
        session, transcript = os.path.join(demo, "session.json"), os.path.join(demo, "TRANSCRIPT.md")
        if not (os.path.exists(session) and os.path.exists(transcript)):
            return []
        with open(session, encoding="utf-8") as fh:
            captured = json.load(fh)
        used = next((m.group(1) for m in (re.search(r"Dafny (\d[\d.]*\d) is installed", e["text"])
                                          for e in captured if e["kind"] == "note") if m), None)
        if used != self.dafny_version:
            print("\nThe transcript was captured with Dafny %s and this is %s, so the two were not compared."
                  % (used, self.dafny_version))
            return []
        problems = []
        if captured != self.events:
            problems.append("demo/session.json is not what this replay produced")
        with open(transcript, encoding="utf-8") as fh:
            if fh.read() != self.markdown():
                problems.append("demo/TRANSCRIPT.md is not what this replay produced")
        if problems:
            problems.append("to refresh both: python3 demo/replay.py --events demo/session.json "
                            "--markdown demo/TRANSCRIPT.md")
        return problems

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true",
                        help="fail unless every step goes as the script expects")
    parser.add_argument("--no-checker", action="store_true",
                        help="hide Dafny, to see what the hooks do without a checker")
    parser.add_argument("--export", metavar="DIR", help="write the finished project to DIR")
    parser.add_argument("--events", metavar="FILE", help="also write the session as JSON")
    parser.add_argument("--markdown", metavar="FILE", help="also write the session as Markdown")
    args = parser.parse_args()

    replay = Replay(check=args.check, no_checker=args.no_checker)
    try:
        replay.play()
        if args.export:
            replay.export(args.export)
        if args.events:
            with open(args.events, "w", encoding="utf-8") as fh:
                json.dump(replay.events, fh, indent=1)
        if args.markdown:
            with open(args.markdown, "w", encoding="utf-8") as fh:
                fh.write(replay.markdown())
        problems = list(replay.problems)
        committed = os.path.join(REPO, "demo", "todo-app")
        if args.check:
            if not replay.dafny and not args.no_checker:
                problems.append("--check needs dafny on PATH (--no-checker checks only the hooks)")
            if os.path.isdir(committed):
                problems += replay.same_as(committed)
            if replay.dafny:
                problems += replay.same_session_as(os.path.join(REPO, "demo"))
        print("\n" + "=" * WIDTH)
        if problems:
            print("The replay did not go as scripted:")
            for p in problems:
                print("  - " + p)
            return 1 if args.check else 0
        print("The replay went as scripted: %d events%s." % (
            len(replay.events), "" if replay.dafny else ", with no checker to run"))
        return 0
    finally:
        replay.cleanup()


if __name__ == "__main__":
    sys.exit(main())
