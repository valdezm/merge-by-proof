# Readback: binary search (Dafny)

spec-sha256: `af1a7d720680f21afb971242e2036bd4de1bc7f38769f51d0cec1b55700ae6a6`

What `Search.spec.dfy` says, in plain language. Every claim names what checks it.

## Requires

- If the key is in the array, the result is a position that holds it: searching `[1, 3, 5, 7]`
  for 5 returns 2. Checked by `Requires_FindsAKeyThatIsPresent`.
- If the key is not in the array, the result is negative.
  Checked by `Requires_ReportsAKeyThatIsAbsent`.
- An empty array contains nothing. Checked by `Requires_EmptyArrayHasNoKeys`.

## Forbids

- Returning a position that does not hold the key, or a position outside the array.
  Checked by `BinarySearch`, whose contract states it.

## Required of the caller

- The array is sorted. Checked by `Sorted`, the precondition. The verifier rejects a call on an
  array not known to be sorted.

## Permits

- When the key appears more than once, any position holding it may come back.
  Checked by `Permits_AnyMatchingIndexForDuplicates`.

## Open questions

- Nothing here says the search is fast. A linear scan satisfies this specification. If speed
  matters it needs its own requirement, and a different kind of argument.
- Callers that need the first or last occurrence need a stronger postcondition.
