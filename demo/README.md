# Demo: building a todo app

[![Watch the demo: an engineer and an agent build a todo app. 4 minutes 39 seconds, no sound.](video/poster.png)](video/merge-by-proof-todo-demo.mp4)

An engineer and an agent build a small todo app with merge-by-proof, from the first question
to a program that runs. Four changes are merged. A person reviews three of them, and none of
those reviews is of the reducer.

- **Watch it.** [video/merge-by-proof-todo-demo.mp4](video/merge-by-proof-todo-demo.mp4):
  4 minutes 39 seconds, 1080p, no sound. Click the picture above.
- **Read it.** [TRANSCRIPT.md](TRANSCRIPT.md) is the whole session.
- **Replay it.** `python3 demo/replay.py` plays it again on your machine.

## What is real

| | |
|---|---|
| Scripted | what the engineer and the agent say, and the files the agent writes (they are in [stages/](stages)) |
| Real | every hook decision, checker result, ledger and line of program output |

`replay.py` makes a new git repository in a temporary directory and plays the session into it.
For each tool call it runs the plugin's hook handlers the way Claude Code runs a command hook:
the documented JSON on standard input, the answer read from standard output. The checker is
Dafny itself. Nothing a hook or the checker says is typed into the script.

No language model takes part. The demo shows what the hooks, the checker and the ledger do
when an agent behaves as scripted, including when it tries three shortcuts. It does not show
how a model behaves, and it has not been run inside a live Claude Code session.

## The session

| Part | What happens | What stops it or settles it |
|---|---|---|
| 1 | The agent interviews the engineer and writes the specification | `PreToolUse` asks the engineer before a specification file is written |
| 2 | The first reducer is wrong: it reuses an id after a delete | `PostToolUse` returns the failure and the clause it breaks. An `{:axiom}` is refused, a weaker specification is declined, and `Stop` does not let the turn end |
| 3 | The readback says what the specification requires, forbids and permits | The engineer finds a surprise under *permits*. The ledger says review required: the specification is new |
| 4 | The engineer changes the specification: no blank titles | The old reducer stops verifying, the readback goes stale, and the ledger sends the specification diff to a person |
| 5 | The agent tidies the reducer | The ledger says eligible. Nobody reads the diff |
| 6 | The agent adds a command line and runs it | No proof covers `app/Main.dfy`, so the ledger sends that one file to a person |

## The video

[video/merge-by-proof-todo-demo.mp4](video/merge-by-proof-todo-demo.mp4) is the session in
`session.json`, drawn by `video/make_video.py`. It runs 4 minutes 39 seconds at 1920 by 1080,
has no sound, and is about 9 MB.

What is on screen:

- **Left, the session.** What the engineer and the agent say, each tool call, and what the
  hooks, the checker and the ledger answer. The dialogue is whole sentences from the session.
  The output is the real text, cut down to fit: a row of dots marks each cut. The code is
  lines from the files in `stages/`.
- **Right, the state of the project.** Which files exist and who owns them (a lock means the
  engineer approves every change), what the checker last said, the ledger's verdict, and what
  has been merged so far.
- **Bottom, a caption.** One line, written for the video, saying what to notice.

Three frames from it:

| | |
|---|---|
| ![The hook asks the engineer before the specification is written](video/stills/asks-the-engineer.png) | **Part 1.** Writing the specification stops at a hook. The engineer approves, and the checker runs. |
| ![The check fails and the report names the clause the code breaks](video/stills/check-failed.png) | **Part 2.** The first reducer fails. The report names the clause of the specification it breaks and gives the solver's counterexample, marked as unconfirmed. |
| ![The ledger says eligible](video/stills/eligible.png) | **Part 5.** An implementation-only change. The ledger says eligible, and the engineer merges without reading the diff. |

To make it again:

    python3 demo/video/make_video.py --publish

That needs Pillow and ffmpeg, and the Inter and JetBrains Mono fonts for the same look. It
writes the video, `poster.png`, the frames under `stills/`, and `rendered.json`, which records
the hashes of the session and of the script the video was drawn from. `tests/test_demo.py`
compares that record with the files, so a video left over from an older session or an older
script fails the tests. Rendering it twice on one machine gave the same file, byte for byte.

A README on GitHub does not play a video file that lives in the repository, so the pages
here show a picture that links to it. Dragging the file into the README editor on github.com
makes GitHub keep a copy of its own outside the repository, and that copy does play in place.

## Files

- `replay.py` plays the session. `--check` fails unless every step goes as its script expects.
  `--no-checker` hides Dafny. `--export`, `--events` and `--markdown` write the finished
  project, the session as JSON, and the transcript.
- `stages/` holds what the agent writes at each step, the wrong first attempt included.
- `todo-app/` is the project as it stands at the end: its own `mbp.json`, the proved core in
  `core/`, the command line in `app/`.
- `TRANSCRIPT.md` and `session.json` are one run of the replay with Dafny 4.11.0, captured on
  a GitHub Actions runner on 2 December 2026.
- `video/` holds the video, its poster, three frames, the script that draws them and
  `rendered.json`, the record of what they were drawn from.

## Run the finished app

With Dafny 4.11 installed:

    cd demo/todo-app
    dafny run --build build/todo app/Main.dfy -- add "buy milk" add "call mum" remove 0 add "   " add "water plants" toggle 1

printed this in the captured run:

    Dafny program verifier finished with 3 verified, 0 errors
    [x] 1  call mum
    [ ] 2  water plants

The new todo gets id 2. Id 0 is retired for good, which is what the specification was written
to guarantee, and the title of three spaces is refused. The first line is Dafny checking
`app/Main.dfy` for things like an index out of range. It has no specification to hold it to.

From a plain shell inside `demo/todo-app`, `mbp verify` and `mbp readback` use that project's
own `mbp.json`. `mbp ledger` compares against a base branch, so it needs the project to be a
repository of its own: copy the directory out and run `git init` there, or run the replay,
which does exactly that.

## How it is checked

- **With Dafny.** `python3 demo/replay.py --check` passed on a GitHub Actions runner with the
  pinned Dafny, 4.11.0, on 2 December 2026: 122 events, each as the script expects, and the
  project it built is byte for byte the one in `todo-app/`. The same check requires
  `session.json` and `TRANSCRIPT.md` to be exactly what the run produced. Two runs with the
  same Dafny give the same session, the solver's counterexamples included, so the transcript
  can be checked instead of trusted.
- **Without a checker.** `tests/test_demo.py` runs `replay.py --check --no-checker` on every
  push. That covers the hook decisions that do not need Dafny, the files the replay writes,
  that the transcript here is a run of this script, and that the video was drawn from this
  session by this script. It does not cover a single proof.

Two gaps, both deliberate:

- The repository's own `mbp.json` does not list `todo/core`, so `plugin/bin/mbp verify` at
  the top level does not check it.
- CI does not yet run the replay with Dafny. Doing so means editing `.github/workflows/`,
  which this repository treats as specification, so it is the owner's change to make. The
  step goes after the `merge-by-proof` step of the `verify` job, where Dafny is installed:

  ```yaml
        - name: The todo demo replays as scripted
          run: python3 demo/replay.py --check
  ```
