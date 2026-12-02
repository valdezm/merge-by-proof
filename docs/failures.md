# What a failure looks like

Real failures, each produced by breaking an example on purpose. The reports are what
`mbp explain` printed in CI, trimmed and wrapped to fit the page. The same reports reach the
agent through the `PostToolUse` hook.

## 1. The code is wrong (Dafny)

The change: let a new order ship without payment.

```dafny
case (Created, Ship) => o.(status := Shipped)
```

The report:

````
**postcondition** at `examples/dafny/order_lifecycle/Order.impl.dfy:31`

> a postcondition could not be proved on this return path

31 |   lemma StepPreservesInv(o: Order, a: Action) { }

Specification clause, `examples/dafny/order_lifecycle/Order.spec.dfy:75`
(this is the postcondition that could not be proved):
75 |     ensures Inv(Step(o, a))

Specification clause, `examples/dafny/order_lifecycle/Order.spec.dfy:58`
(this proposition could not be proved):
58 |     && (o.status in {Paid, Shipped, Delivered} ==> o.paid == o.total && o.refunded == 0)

Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
1. line 31 initial state: o = OrderImpl.Order.Order(0, 0, OrderImpl.Status.Created, 1),
   a = OrderImpl.Action.Ship
````

Dafny names the obligation, and inside it the one clause of the invariant that broke: goods
only move on an order that is paid in full. Read as a story:

> Take a new order with a price of 1 and nothing paid. Send `Ship`. The order becomes shipped
> with nothing paid, which the specification forbids.

Dafny prints the fields of a datatype value in alphabetical order (`paid`, `refunded`,
`status`, `total`), not in the order they were declared. This is one reason to replay a
counterexample before repeating it.

The starting state is reachable: every new order looks like that. So the code is wrong.

## 2. The proof is missing something (Dafny)

The change: delete the loop invariant from `Total`. The body is untouched and still correct.

````
**postcondition** at `examples/dafny/account_ledger/Ledger.impl.dfy:49`

Specification clause, `examples/dafny/account_ledger/Ledger.spec.dfy:54`
(this is the postcondition that could not be proved):
54 |     ensures t == Sum(balances[..])

Counterexample (reported by the solver and NOT yet confirmed: replay it before relying on it):
1. line 49 initial state: balances.Length = 284, balances[283] = 5853, balances[282] = 1142
2. line 50: balances.Length = 284, balances[283] = 5853, balances[282] = 1142, t = 0
3. line 51: balances.Length = 284, balances[283] = 5853, balances[282] = 1142, t = 0, i = 0
4. line 52 after some loop iterations: balances.Length = 284, balances[283] = 5853,
   balances[282] = 1142, t = 5854, i = 284
````

State 4 is the one to look at. After the loop the checker has `i = 284` and `t = 5854`, a total
that matches nothing. No execution reaches that state. The checker allows it because, with the
invariant gone, nothing written down says what `t` is after the loop.

That is how to tell this case from the first: the counterexample's state exists only in the
checker's imagination. The code is right and the proof needs the invariant back:

```dafny
invariant t == Sum(balances[..i])
```

## 3. A test found it (property test)

The same bug as the first, in the TypeScript reducer.

````
**test**

> property failed: every action keeps the order legal

Counterexample (found by running the code):
[[{"status":"created","total":1,"paid":0,"refunded":0},{"type":"ship"}]]
Replay with seed 1372877091, path "31:1:0:0:0:0:0:0".
````

The same story with the same smallest order. Two differences from the first case. This
counterexample is real, because the test ran the code on it. And a pass would have meant less:
the test tries a few hundred inputs, and the proof covers all of them.

## A Lean proof that stops early

For completeness, the same bug in the Lean solution. The proof script runs out with a goal
still open, and the goal is the report:

````
**unsolved-goals** at `examples/lean/MergeByProof/Orders/Solution.lean:32`

case h_3
o : Order
heq✝ : o.status = Status.created
⊢ { status := Status.shipped, total := o.total, paid := o.paid, refunded := o.refunded } = o
````

Lean is asking for a proof that an order whose status was just set to shipped is unchanged,
given that its status was created. That is false, so no proof exists. The statement being false
is the finding.

## Deciding what to do

| The counterexample's starting state is | Then | Do |
|---|---|---|
| reachable by real execution | the code is wrong | fix the implementation |
| only possible because the checker forgot something | the proof is incomplete | add the invariant or lemma |
| reachable, and the behaviour is what the engineer wants | the specification is wrong | stop, and ask the engineer |

The agent may do the first two. The third is the engineer's call.
