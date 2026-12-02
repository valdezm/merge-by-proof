# Readback: todo list

spec-sha256: `{{SPEC_HASH}}`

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
- A todo with an empty title, after any sequence of actions. Checked by `Forbids_EmptyTitles`.
- Changing any todo other than the one named when toggling or removing.
  Checked by `Forbids_TouchingOtherTodos`.
- Doing anything in response to an id that is not in the list.
  Checked by `UnknownIdChangesNothing`.
- An empty title creating a todo. Checked by `EmptyTitleIsRejected`.

## Permits

The specification leaves these open. This is what the current implementation does.

- **A title made only of spaces is accepted** and becomes a todo that looks empty.
  Checked by `Permits_ATitleOfOnlySpaces`.
- Two todos may have the same title. Checked by `Permits_TwoTodosWithTheSameTitle`.

## Open questions

- Is a title of only spaces really wanted? "No empty titles" probably meant "no blank titles".
- There is no limit on the length of a title or the number of todos.
- Todos have no order other than their ids, which follow creation order.
