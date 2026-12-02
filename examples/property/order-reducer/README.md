# Order reducer: the tested rung

The order lifecycle as a TypeScript reducer, with its specification written as executable
predicates and checked by property tests ([fast-check](https://fast-check.dev)).

```
npm ci
npm test
```

## What this rung gives you, and what it does not

| | Property tests (here) | Proof (Dafny, Lean) |
|---|---|---|
| Inputs covered | a few hundred random ones per run | all of them |
| A failure is | a real input, shrunk to the smallest that fails | a solver's model, which you should replay |
| Cost to adopt | an afternoon | learning a verifier |
| A pass means | "we did not find a bug" | "there is no bug of this kind" |

The specification is the same in all three places. Compare `src/spec.ts` with
`examples/dafny/order_lifecycle/Order.spec.dfy` and
`examples/lean/MergeByProof/Orders/Spec.lean`: the invariant, the edge relation and the
progress obligations line up one for one. That is the point of the ladder. You write the
specification once in your head, start with tests, and move a module up to a proof when it
matters enough.

`mbp ledger` reports this module as **tested**. A change to `src/reducer.ts` therefore still
asks for a human review: tests are evidence, not a guarantee.

## See a counterexample

Break the reducer on purpose. In `src/reducer.ts`, let a new order ship:

```ts
case "created":
  if (a.type === "ship") return { ...o, status: "shipped" };
```

`npm test` now fails, and for each broken property prints the smallest input it could find:

```
Property failed after 1 tests
{ seed: 1881514112, path: "0", endOnFailure: true }
Counterexample: [[{"status":"created","total":1,"paid":0,"refunded":0},{"type":"ship"}]]
```

Make the same change to `Step` in the Dafny implementation and the verifier rejects it
without running anything, naming the clause of the invariant that breaks.

## Why the generators matter

`legalOrder` builds orders that satisfy the invariant, and `action` biases amounts towards the
order's price. Without that bias a random payment almost never equals the price, the `paid`
state is almost never reached, and every property passes while testing nothing interesting.
A proof has no such blind spot. A test suite always does, and the first test in the file exists
to check the generator itself.
