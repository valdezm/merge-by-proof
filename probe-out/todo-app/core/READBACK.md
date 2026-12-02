# Readback: todo list

spec-sha256: `e3127f08076b672537181b0ffa0b8d20cf489bfd31b267dba8ce09d9b6eb7d14`

What `Todo.spec.dfy` says, in plain language. Every claim names the lemma that checks it.

## Requires

- Adding a todo gives it the next id, not done, with the title as typed, and changes nothing
  else. Checked by `AddWorks`.
- Toggling flips one todo between done and not done. Checked by `ToggleFlipsExactlyOne`.
- Removing deletes one todo. Checked by `RemoveDeletesExactlyOne`.
- Clearing completed keeps exactly the todos that are not done.
  Checked by `ClearCompletedKeepsExactlyTheOpenOnes`.
- A day of use: add "buy milk", add "call mum", tick the first, clear completed. What is left
  is "call mum", not done, with id 1. Checked by `Requires_ADayOfTodos`.

## Forbids

- Giving a new todo an id that was ever used before, even after the old todo was removed, and
  whatever happens in between. Checked by `Forbids_ReusingAnId`, which rests on
  `IdsAreNeverReused`.
- A todo with a blank title, after any sequence of actions. Blank means empty or nothing but
  spaces. Checked by `Forbids_BlankTitles`.
- Typing only spaces creating a todo. Checked by `Forbids_ATitleOfOnlySpaces` and
  `BlankTitleIsRejected`.
- Changing any todo other than the one named when toggling or removing.
  Checked by `Forbids_TouchingOtherTodos`.
- Doing anything in response to an id that is not in the list.
  Checked by `UnknownIdChangesNothing`.

## Permits

The specification leaves these open. This is what the current implementation does.

- Two todos may have the same title. Checked by `Permits_TwoTodosWithTheSameTitle`.
- Spaces around a title are kept as typed: nothing is trimmed.
  Checked by `Permits_SpacesAroundATitleAreKept`.

## Open questions

- Should spaces around a title be trimmed before it is stored?
- There is no limit on the length of a title or the number of todos.
- Todos have no order other than their ids, which follow creation order.
