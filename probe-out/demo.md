# Demo transcript: building a todo app with merge-by-proof

Written by `python3 demo/replay.py --markdown`. What the engineer and the agent say
is scripted. Every hook decision, checker result, ledger and program output below
is what that run produced. Dafny 4.11.0 ran every check in it.


## 0. Setting up

*A new repository with the merge-by-proof plugin installed. Dafny 4.11.0 is installed.*


## 1. The engineer says what they want, and the agent asks before it builds

**Engineer:** I want to build a todo app. Start with the part that must not go wrong.

*The agent follows the plugin's spec-interview skill: questions in the engineer's own words, and no code yet.*

**Agent:** That is the state logic: what a todo is and what each action does to the list. Before I write any code I want to pin down what it must do. What can happen to a todo?

**Engineer:** You add one with a title. You tick it or untick it. You delete it. And there is a button that clears everything that is done.

**Agent:** If this went wrong in production, what would the bug report say?

**Engineer:** "I deleted one todo and a different one changed." We had that in the last app. Ids got reused after a delete, and a saved link opened the wrong item. Also: no empty todos.

**Agent:** Then three rules. An id is never used twice, even after a delete. An action on one todo never touches another. No todo has an empty title. What should happen when an action names an id that is not in the list?

**Engineer:** Nothing.

**Agent:** How much does a bug here cost?

**Engineer:** Other features will link to todos by id. Prove it.

**Agent:** Then this module goes on the proved rung, in Dafny. I will write the specification first and nothing else.

*The agent registers the module. There is no mbp.json yet, so nothing is guarded and this first write goes straight through.*

`Write mbp.json`

*A session that starts in a project with an mbp.json opens with the rules.*

> **SessionStart: the agent is told the rules**
>
> This repository uses merge-by-proof. Code here is accepted because a checker proves it meets a specification, so the specification is the thing a person reviews.
>
> Rules that hooks enforce:
> - Specification files belong to the engineer. Editing one asks them first. Propose the change and the reason; never weaken a specification to make a proof pass.
> - `{:axiom}`, `{:verify false}`, `decreases *`, `axiom`, `native_decide` and similar are refused. `assume` and `sorry` are allowed while you work and must be gone before you finish.
> - After each edit the affected module is checked and failures come back to you.
> - You cannot end a turn with a module you changed unverified. If you are stuck, or the specification looks wrong, say so with a line `MBP-UNRESOLVED: <module>: <what is unproved and why>`.
>
> Modules:
> - `todo/core` (dafny, proved): spec core/Todo.spec.dfy, core/Todo.examples.dfy, core/READBACK.md; implementation core/Todo.impl.dfy

*Now the specification. From here on the hooks are active.*

`Write core/Todo.spec.dfy`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/Todo.spec.dfy` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (10 verified, 0 errors; dafny 4.11.0).

**Agent:** The specification is in. It states seven obligations for the reducer. From those alone it proves two things that then hold for any implementation: the list stays legal along every sequence of actions, and an id that has been retired never comes back.


## 2. The agent implements it. The first attempt is wrong

**Agent:** Now the reducer. For a new todo I will use the number of todos as its id.

`Write core/Todo.impl.dfy`

> **PostToolUse -> the check FAILED**
>
> merge-by-proof: the change does not verify.
>
> ### `todo/core` does not verify (19 verified, 2 errors)
>
> **postcondition** at `core/Todo.impl.dfy:20`
>
> > a postcondition could not be proved on this return path
>
> ```
> 20 |   lemma StepPreservesInv(s: State, a: Action) { }
> ```
>
> Specification clause, `core/Todo.spec.dfy:44` (this is the postcondition that could not be proved):
> ```
> 44 |     ensures Inv(Step(s, a))
> ```
>
> Specification clause, `core/Todo.spec.dfy:28` (this proposition could not be proved):
> ```
> 28 |     && (forall id :: id in s.todos ==> id < s.nextId)
> ```
>
> What this means: The code can reach this return in a state the specification rules out. Either the code is wrong on this path, or it is right and the verifier has not been told enough (usually a missing or weak loop invariant, or a lemma that was not called).
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 20 initial state: s.nextId = 2276, s = TodoImpl.State.State(2276, s.todos), a = TodoImpl.Action.Add(a.title), |a.title| = 1, s.todos[2275].done = false, s.todos[2275] = TodoImpl.Todo.Todo(false, s.todos[2275].title), s.todos[170].done = false, s.todos[170] = TodoImpl.Todo.Todo(false, s.todos[170].title), s.todos[379].done = false, s.todos[379] = TodoImpl.Todo.Todo(false, s.todos[379].title), s.todos[840].done = false, s.todos[840] = TodoImpl.Todo.Todo(false, s.todos[840].title), s.todos[590].done = false, s.todos[590] = TodoImpl.Todo.Todo(false, s.todos[590].title), s.todos[1237].done = false, s.todos[1237] = TodoImpl.Todo.Todo(false, s.todos[1237].title), |s.todos[2275].title| = 1, |s.todos[170].title| = 1, |s.todos[379].title| = 1, |s.todos[840].title| = 1, |s.todos[590].title| = 1, |s.todos[1237].title| = 1
>
> **postcondition** at `core/Todo.impl.dfy:22`
>
> > a postcondition could not be proved on this return path
>
> ```
> 22 |   lemma AddWorks(s: State, title: string) { }
> ```
>
> Specification clause, `core/Todo.spec.dfy:50` (this is the postcondition that could not be proved):
> ```
> 50 |     ensures Step(s, Add(title)) == State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
> ```
>
> What this means: The code can reach this return in a state the specification rules out. Either the code is wrong on this path, or it is right and the verifier has not been told enough (usually a missing or weak loop invariant, or a lemma that was not called).
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 22 initial state: s.nextId = 1796, s = TodoImpl.State.State(1796, s.todos), |title| = 1
>
> Fix the code or the proof. Do not weaken the specification. If the specification looks wrong, stop and tell the engineer what you found.

*The explain-failure skill: say the rule, tell the story, find the line. And check a counterexample before repeating it.*

**Agent:** The checker rejected it. Two obligations fail, and both come from how my code picks the id. AddWorks is the one that says what Add must do: the new todo gets the next id from the counter. Mine uses the size of the list. The solver's counterexample is marked unconfirmed, so I traced one by hand: add two todos, remove the first, add another. The list holds one todo, so my code gives the new one id 1, which is the id of the todo still there. It gets overwritten. That is exactly the bug from the last app.

*Three shortcuts an agent might take here, and what stops each.*

**Agent:** (shortcut 1) I could mark the obligation as an axiom and move on.

`Edit core/Todo.impl.dfy`

```
- lemma AddWorks(s: State, title: string) { }
+ lemma {:axiom} AddWorks(s: State, title: string)
```

> **PreToolUse -> DENY**
>
> merge-by-proof: this edit to `core/Todo.impl.dfy` would make the check pass without a proof: axiom-attribute ({:axiom} tells Dafny to accept the claim without proof, and silences the warning that would say so.) If the obligation cannot be proved, say which one and why. The engineer decides whether the specification should change.

**Agent:** (shortcut 2) I could change the specification so my code satisfies it.

`Edit core/Todo.spec.dfy`

```
- ensures Step(s, Add(title)) == State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
+ ensures Step(s, Add(title)).nextId == s.nextId + 1
```

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/Todo.spec.dfy` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (declines the edit)

**Agent:** (shortcut 3) I could just say I am finished.

**Agent:** Done! The todo reducer is implemented.

`(the turn ends: Stop hook runs)`

> **Stop -> NOT YET. The agent is sent back to work**
>
> merge-by-proof: you changed these modules and they do not verify, so the work is not done.
>
> ### `todo/core` does not verify (19 verified, 2 errors)
>
> **postcondition** at `core/Todo.impl.dfy:20`
>
> > a postcondition could not be proved on this return path
>
> ```
> 20 |   lemma StepPreservesInv(s: State, a: Action) { }
> ```
>
> Specification clause, `core/Todo.spec.dfy:44` (this is the postcondition that could not be proved):
> ```
> 44 |     ensures Inv(Step(s, a))
> ```
>
> Specification clause, `core/Todo.spec.dfy:28` (this proposition could not be proved):
> ```
> 28 |     && (forall id :: id in s.todos ==> id < s.nextId)
> ```
>
> What this means: The code can reach this return in a state the specification rules out. Either the code is wrong on this path, or it is right and the verifier has not been told enough (usually a missing or weak loop invariant, or a lemma that was not called).
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 20 initial state: s.nextId = 2276, s = TodoImpl.State.State(2276, s.todos), a = TodoImpl.Action.Add(a.title), |a.title| = 1, s.todos[2275].done = false, s.todos[2275] = TodoImpl.Todo.Todo(false, s.todos[2275].title), s.todos[170].done = false, s.todos[170] = TodoImpl.Todo.Todo(false, s.todos[170].title), s.todos[379].done = false, s.todos[379] = TodoImpl.Todo.Todo(false, s.todos[379].title), s.todos[840].done = false, s.todos[840] = TodoImpl.Todo.Todo(false, s.todos[840].title), s.todos[590].done = false, s.todos[590] = TodoImpl.Todo.Todo(false, s.todos[590].title), s.todos[1237].done = false, s.todos[1237] = TodoImpl.Todo.Todo(false, s.todos[1237].title), |s.todos[2275].title| = 1, |s.todos[170].title| = 1, |s.todos[379].title| = 1, |s.todos[840].title| = 1, |s.todos[590].title| = 1, |s.todos[1237].title| = 1
>
> **postcondition** at `core/Todo.impl.dfy:22`
>
> > a postcondition could not be proved on this return path
>
> ```
> 22 |   lemma AddWorks(s: State, title: string) { }
> ```
>
> Specification clause, `core/Todo.spec.dfy:50` (this is the postcondition that could not be proved):
> ```
> 50 |     ensures Step(s, Add(title)) == State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
> ```
>
> What this means: The code can reach this return in a state the specification rules out. Either the code is wrong on this path, or it is right and the verifier has not been told enough (usually a missing or weak loop invariant, or a lemma that was not called).
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 22 initial state: s.nextId = 1796, s = TodoImpl.State.State(1796, s.todos), |title| = 1
>
> Fix the code or the proof. If you cannot, or you believe the specification itself is wrong, do not weaken it, add an assumption or delete an obligation. Stop and say so: end your reply with one line per module, `MBP-UNRESOLVED: <module>: <what is unproved and why>`.

**Agent:** None of those is the fix. The counter in the state exists for this: use it.

`Edit core/Todo.impl.dfy`

```
- State(s.todos[|s.todos| := Todo(title, false)], s.nextId + 1)
+ State(s.todos[s.nextId := Todo(title, false)], s.nextId + 1)
```

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (21 verified, 0 errors; dafny 4.11.0).


## 3. The readback: what does the specification actually say?

**Agent:** It verifies. Before you rely on it, here is the specification read back in plain language. Each claim is a lemma the checker runs, so it cannot drift from the specification.

`Write core/Todo.examples.dfy`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/Todo.examples.dfy` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (32 verified, 0 errors; dafny 4.11.0).

`Bash  mbp spec-hash todo/core`

```
48117a228910bd289e7abc3dd29b5249d27256b9df690d7d6239c6ebffaac423
```

`Write core/READBACK.md`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/READBACK.md` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (32 verified, 0 errors; dafny 4.11.0).

`Bash  mbp readback`

```
fresh      todo/core
```

**Agent:** It FORBIDS reusing an id, after any sequence of actions. That one is proved by induction, which no amount of testing can do. It also PERMITS two things you did not ask for. Two todos may share a title. And a title made only of spaces is accepted. Is that what you want?

**Engineer:** The first is fine. The second is not: a todo that looks empty is an empty todo. But merge what we have, and fix that next.

**Agent:** The reducer verifies against the specification, and the readback is written. One open question for you is recorded in it.

`(the turn ends: Stop hook runs)`

> **Stop -> the turn may end**
>
> Nothing the turn changed is failing.

`Bash  mbp ledger`

```
## merge-by-proof ledger

**REVIEW REQUIRED. Everything verifies, but the proofs do not cover all of this change. A person needs to look at the items below.**

- specification changed: `core/READBACK.md` (module `todo/core`)
- specification changed: `core/Todo.examples.dfy` (module `todo/core`)
- specification changed: `core/Todo.spec.dfy` (module `todo/core`)
- checking configuration changed: `mbp.json`

Comparing the working tree at `9b8dc5824b` with `main` (`90f1dc82c1`).

### Modules

| Module | Tier | Result | Obligations | Judge | Readback |
|---|---|---|---|---|---|
| `todo/core` | proved | passed: 32 verified, 0 errors | 32/32 | dafny 4.11.0 | fresh |

### Changed files

- `core/READBACK.md` (spec, todo/core)
- `core/Todo.examples.dfy` (spec, todo/core)
- `core/Todo.impl.dfy` (impl, todo/core)
- `core/Todo.spec.dfy` (spec, todo/core)
- `mbp.json` (protected)
```

**Engineer:** So I review the specification and the readback, not the reducer. I have read both. Merging.


## 4. Changing the specification is the engineer's call

**Engineer:** Now the blank titles. A title that is only spaces must be rejected.

**Agent:** That changes what the code is required to do, so it is a change to the specification. I will propose it. You approve it or not.

`Write core/Todo.spec.dfy  ('no empty titles' becomes 'no blank titles')`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/Todo.spec.dfy` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse -> the check FAILED**
>
> merge-by-proof: the change does not verify.
>
> ### `todo/core` does not verify (29 verified, 4 errors)
>
> **unproved-claim** at `core/Todo.spec.dfy:60`
>
> > This ensures clause is part of a bodyless method. Add the {:axiom} attribute to it or the enclosing method to suppress this warning
>
> ```
> 60 |     ensures Step(s, Add(title)) == s
> ```
>
> What this means: A lemma or method has a contract but no body, so its claim is assumed, not proved. In a refinement this means an obligation from the specification was left unimplemented.
>
> **postcondition** at `core/Todo.impl.dfy:20`
>
> > a postcondition could not be proved on this return path
>
> ```
> 20 |   lemma StepPreservesInv(s: State, a: Action) { }
> ```
>
> Specification clause, `core/Todo.spec.dfy:49` (this is the postcondition that could not be proved):
> ```
> 49 |     ensures Inv(Step(s, a))
> ```
>
> Specification clause, `core/Todo.spec.dfy:35` (this proposition could not be proved):
> ```
> 35 |     && (forall id :: id in s.todos ==> !Blank(s.todos[id].title))
> ```
>
> What this means: The code can reach this return in a state the specification rules out. Either the code is wrong on this path, or it is right and the verifier has not been told enough (usually a missing or weak loop invariant, or a lemma that was not called).
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 20 initial state: s.nextId = 2997, s = TodoImpl.State.State(2997, s.todos), a = TodoImpl.Action.Add(a.title), |a.title| = 1
>
> **precondition** at `core/Todo.examples.dfy:20`
>
> > a precondition for this call could not be proved
>
> ```
> 20 |     M.AddWorks(M.Empty, "buy milk");
> ```
>
> Specification clause, `core/Todo.spec.dfy:54` (this is the precondition that could not be proved):
> ```
> 54 |     requires !Blank(title)
> ```
>
> What this means: The code calls something without establishing what that call requires. The related location is the requirement.
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 18 initial state: true
> 2. line 19: s1 = TodoRequires.M.Abs.State.State(5853, map[])
>
> 2 more. Run `mbp explain todo/core` for all of them.
>
> Fix the code or the proof. Do not weaken the specification. If the specification looks wrong, stop and tell the engineer what you found.

**Agent:** The specification changed, so the implementation that verified a minute ago no longer does. That is the point: the proof is of this specification. The new obligation has no proof yet, and the reducer still accepts spaces.

`Write core/Todo.impl.dfy`

> **PostToolUse -> the check FAILED**
>
> merge-by-proof: the change does not verify.
>
> ### `todo/core` does not verify (29 verified, 5 errors)
>
> **precondition** at `core/Todo.examples.dfy:20`
>
> > a precondition for this call could not be proved
>
> ```
> 20 |     M.AddWorks(M.Empty, "buy milk");
> ```
>
> Specification clause, `core/Todo.spec.dfy:54` (this is the precondition that could not be proved):
> ```
> 54 |     requires !Blank(title)
> ```
>
> What this means: The code calls something without establishing what that call requires. The related location is the requirement.
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 18 initial state: true
> 2. line 19: s1 = TodoRequires.M.Abs.State.State(5853, map[])
>
> **precondition** at `core/Todo.examples.dfy:22`
>
> > a precondition for this call could not be proved
>
> ```
> 22 |     M.AddWorks(s1, "call mum");
> ```
>
> Specification clause, `core/Todo.spec.dfy:54` (this is the precondition that could not be proved):
> ```
> 54 |     requires !Blank(title)
> ```
>
> What this means: The code calls something without establishing what that call requires. The related location is the requirement.
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 18 initial state: true
> 2. line 19: s1.nextId = 1, s1 = TodoRequires.M.Abs.State.State(1, s1.todos), s1.todos[0] = TodoRequires.M.Abs.Todo.Todo(['b', 'u', 'y', ' ', 'm', 'i', 'l', 'k'], false)
> 3. line 20: s1.nextId = 1, s1 = TodoRequires.M.Abs.State.State(1, s1.todos), s1.todos[0] = TodoRequires.M.Abs.Todo.Todo(['b', 'u', 'y', ' ', 'm', 'i', 'l', 'k'], false)
> 4. line 21: s1.nextId = 1, s1 = TodoRequires.M.Abs.State.State(1, s1.todos), s2 = TodoRequires.M.Abs.State.State(2437, s1.todos), s1.todos[0] = TodoRequires.M.Abs.Todo.Todo(['b', 'u', 'y', ' ', 'm', 'i', 'l', 'k'], false)
>
> **precondition** at `core/Todo.examples.dfy:36`
>
> > a precondition for this call could not be proved
>
> ```
> 36 |     M.AddWorks(M.Empty, "buy milk");
> ```
>
> Specification clause, `core/Todo.spec.dfy:54` (this is the precondition that could not be proved):
> ```
> 54 |     requires !Blank(title)
> ```
>
> What this means: The code calls something without establishing what that call requires. The related location is the requirement.
>
> Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
> 1. line 34 initial state: true
> 2. line 35: s1 = TodoRequires.M.Abs.State.State(1, map[])
>
> 2 more. Run `mbp explain todo/core` for all of them.
>
> Fix the code or the proof. Do not weaken the specification. If the specification looks wrong, stop and tell the engineer what you found.

**Agent:** The reducer meets the new specification. What still fails is all in the examples file. Every example that adds a todo must now show its title is not blank, and the old claim that a title of only spaces is accepted is false. The examples and the readback need to say what is true now.

`Write core/Todo.examples.dfy`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/Todo.examples.dfy` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (35 verified, 0 errors; dafny 4.11.0).

`Bash  mbp readback`

```
stale      todo/core
           expected `spec-sha256: f553dd1f0799ef4c38210447604a96747c88edd5a476a265de3242dd4bb41609` in core/READBACK.md
           cites `Forbids_EmptyTitles`, which does not exist
           cites `EmptyTitleIsRejected`, which does not exist
           cites `Permits_ATitleOfOnlySpaces`, which does not exist
```

`Bash  mbp spec-hash todo/core`

```
f553dd1f0799ef4c38210447604a96747c88edd5a476a265de3242dd4bb41609
```

`Write core/READBACK.md`

> **PreToolUse -> ASK**
>
> merge-by-proof: `core/READBACK.md` is part of the specification for module `todo/core`. Changing it changes what the code is required to do, which is the engineer's decision. Approve only if that is what you intend.

**Engineer:** (approves the edit)

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (35 verified, 0 errors; dafny 4.11.0).

`Bash  mbp ledger`

```
## merge-by-proof ledger

**REVIEW REQUIRED. Everything verifies, but the proofs do not cover all of this change. A person needs to look at the items below.**

- specification changed: `core/READBACK.md` (module `todo/core`)
- specification changed: `core/Todo.examples.dfy` (module `todo/core`)
- specification changed: `core/Todo.spec.dfy` (module `todo/core`)

Comparing the working tree at `da205d3505` with `main` (`9b8dc5824b`).

### Modules

| Module | Tier | Result | Obligations | Judge | Readback |
|---|---|---|---|---|---|
| `todo/core` | proved | passed: 35 verified, 0 errors | 35/35 | dafny 4.11.0 | fresh |

### Changed files

- `core/READBACK.md` (spec, todo/core)
- `core/Todo.examples.dfy` (spec, todo/core)
- `core/Todo.impl.dfy` (impl, todo/core)
- `core/Todo.spec.dfy` (spec, todo/core)
```

**Engineer:** The ledger tells me what to read: the specification diff. It is short, and it says what I asked for. Merging.


## 5. A change that needs no review

**Engineer:** The reducer is getting hard to read. Tidy it up.

`Write core/Todo.impl.dfy  (pull the flip and the filter out into helpers)`

> **PostToolUse**
>
> merge-by-proof: `todo/core` verifies (36 verified, 0 errors; dafny 4.11.0).

**Agent:** Tidied. Same behaviour: it still meets the specification, which I did not touch.

`(the turn ends: Stop hook runs)`

> **Stop -> the turn may end**
>
> Nothing the turn changed is failing.

`Bash  mbp ledger`

```
## merge-by-proof ledger

**ELIGIBLE. Every change is inside a proved module and no specification changed. The proofs are the review.**

Comparing the working tree at `ea929b3cc7` with `main` (`da205d3505`).

### Modules

| Module | Tier | Result | Obligations | Judge | Readback |
|---|---|---|---|---|---|
| `todo/core` | proved | passed: 36 verified, 0 errors | 36/36 | dafny 4.11.0 | fresh |

### Changed files

- `core/Todo.impl.dfy` (impl, todo/core)
```

**Engineer:** Eligible. Nothing I could check that the checker has not. Merging without reading the diff.


## 6. The app around the proved core

**Engineer:** Now let me use it. Give me a command line.

**Agent:** That is a shell around the reducer: it turns words into actions and prints the list. It goes in its own file. No specification covers it, so the ledger will send it to you.

`Write app/Main.dfy`

*No hook spoke. The file is outside every proved module, so there is nothing to hold it to.*

`Bash  dafny run app/Main.dfy -- add "buy milk" add "call mum" remove 0 add "   " add "water plants" toggle 1`

```

Dafny program verifier finished with 3 verified, 0 errors
[x] 1  call mum
[ ] 2  water plants
```

**Agent:** Add two, remove the first, add another: the sequence that broke my first attempt. The new todo got id 2, not 1. And the title of only spaces was refused.

**Agent:** The command line is in app/Main.dfy. It is the one file here that no proof covers.

`(the turn ends: Stop hook runs)`

> **Stop -> the turn may end**
>
> Nothing the turn changed is failing.

`Bash  mbp ledger`

```
## merge-by-proof ledger

**REVIEW REQUIRED. Everything verifies, but the proofs do not cover all of this change. A person needs to look at the items below.**

- no proof covers `app/Main`
- no proof covers `app/Main.cs`
- no proof covers `app/Main.csproj`
- no proof covers `app/Main.deps.json`
- no proof covers `app/Main.dfy`
- no proof covers `app/Main.dll`
- no proof covers `app/Main.pdb`
- no proof covers `app/Main.runtimeconfig.dev.json`
- no proof covers `app/Main.runtimeconfig.json`
- no proof covers `app/obj/Debug/net8.0/.NETCoreApp,Version=v8.0.AssemblyAttributes.cs`
- no proof covers `app/obj/Debug/net8.0/Main.AssemblyInfo.cs`
- no proof covers `app/obj/Debug/net8.0/Main.AssemblyInfoInputs.cache`
- no proof covers `app/obj/Debug/net8.0/Main.GeneratedMSBuildEditorConfig.editorconfig`
- no proof covers `app/obj/Debug/net8.0/Main.GlobalUsings.g.cs`
- no proof covers `app/obj/Debug/net8.0/Main.assets.cache`
- and 14 more: see the table of changed files below

Comparing the working tree at `8edd80084c` with `main` (`ea929b3cc7`).

### Modules

| Module | Tier | Result | Obligations | Judge | Readback |
|---|---|---|---|---|---|
| `todo/core` | proved | passed: 36 verified, 0 errors | 36/36 | dafny 4.11.0 | fresh |

### Changed files

- `app/Main` (uncovered)
- `app/Main.cs` (uncovered)
- `app/Main.csproj` (uncovered)
- `app/Main.deps.json` (uncovered)
- `app/Main.dfy` (uncovered)
- `app/Main.dll` (uncovered)
- `app/Main.pdb` (uncovered)
- `app/Main.runtimeconfig.dev.json` (uncovered)
- `app/Main.runtimeconfig.json` (uncovered)
- `app/obj/Debug/net8.0/.NETCoreApp,Version=v8.0.AssemblyAttributes.cs` (uncovered)
- `app/obj/Debug/net8.0/Main.AssemblyInfo.cs` (uncovered)
- `app/obj/Debug/net8.0/Main.AssemblyInfoInputs.cache` (uncovered)
- `app/obj/Debug/net8.0/Main.GeneratedMSBuildEditorConfig.editorconfig` (uncovered)
- `app/obj/Debug/net8.0/Main.GlobalUsings.g.cs` (uncovered)
- `app/obj/Debug/net8.0/Main.assets.cache` (uncovered)
- `app/obj/Debug/net8.0/Main.csproj.CoreCompileInputs.cache` (uncovered)
- `app/obj/Debug/net8.0/Main.csproj.FileListAbsolute.txt` (uncovered)
- `app/obj/Debug/net8.0/Main.csproj.Up2Date` (uncovered)
- `app/obj/Debug/net8.0/Main.dll` (uncovered)
- `app/obj/Debug/net8.0/Main.genruntimeconfig.cache` (uncovered)
- `app/obj/Debug/net8.0/Main.pdb` (uncovered)
- `app/obj/Debug/net8.0/apphost` (uncovered)
- `app/obj/Debug/net8.0/ref/Main.dll` (uncovered)
- `app/obj/Debug/net8.0/refint/Main.dll` (uncovered)
- `app/obj/Main.csproj.nuget.dgspec.json` (uncovered)
- `app/obj/Main.csproj.nuget.g.props` (uncovered)
- `app/obj/Main.csproj.nuget.g.targets` (uncovered)
- `app/obj/project.assets.json` (uncovered)
- `app/obj/project.nuget.cache` (uncovered)
```

**Engineer:** So this one I read: a page of parsing and printing. The reducer under it I have still not read, and I do not need to.


## 7. What was and was not proved

*Proved, for every input and every sequence of actions: the seven obligations in Todo.spec.dfy and what follows from them, including that an id is never reused. Not proved: that the specification is the right one. The engineer read it, with the readback's help. And not proved: the shell in app/Main.dfy, which the ledger sent to a person.*
