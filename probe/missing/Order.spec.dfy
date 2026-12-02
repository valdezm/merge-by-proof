// SPECIFICATION: order lifecycle.
//
// This file says what an order is allowed to do. It is the part a human reviews.
// It is protected: changing it changes what the implementation is required to do.
//
// The implementation lives in Order.impl.dfy and must refine this module. Dafny
// rejects a refinement that adds a precondition or drops a postcondition, so the
// implementation cannot quietly weaken anything written here.

abstract module OrderSpec {

  // ---------------------------------------------------------------- State

  datatype Status = Created | Paid | Shipped | Delivered | Cancelled | Refunded

  datatype Order = Order(status: Status, total: nat, paid: nat, refunded: nat)

  datatype Action =
    | Pay(amount: nat)
    | Ship
    | Deliver
    | Cancel
    | Refund(amount: nat)

  function New(total: nat): Order {
    Order(Created, total, 0, 0)
  }

  // ------------------------------------------------- The state machine (finite part)
  //
  // The only status changes that may ever happen. Anything not listed is forbidden.
  //
  //   Created --Pay-----> Paid --Ship--> Shipped --Deliver--> Delivered
  //      |                  |
  //      +--Cancel--> Cancelled
  //                         +--Refund--> Refunded

  ghost predicate Edge(from: Status, a: Action, to: Status) {
    || (from == Created && a.Pay? && to == Paid)
    || (from == Created && a == Cancel && to == Cancelled)
    || (from == Paid && a == Ship && to == Shipped)
    || (from == Paid && a.Refund? && to == Refunded)
    || (from == Shipped && a == Deliver && to == Delivered)
  }

  // ------------------------------------------------- The invariant (unbounded part)
  //
  // Amounts are arbitrary numbers, so no finite graph can list every state. The
  // invariant describes the set of legal states with a formula instead.

  ghost predicate Inv(o: Order) {
    // Money is never created: you cannot pay more than the price or refund more than was paid.
    && o.paid <= o.total
    && o.refunded <= o.paid
    // Nothing has been collected on an order that is new or was cancelled.
    && (o.status in {Created, Cancelled} ==> o.paid == 0)
    // Goods only move on an order that is paid in full and not refunded.
    && (o.status in {Paid, Shipped, Delivered} ==> o.paid == o.total && o.refunded == 0)
    // A refund returns everything that was paid.
    && (o.status == Refunded ==> o.paid == o.total && o.refunded == o.paid)
  }

  // ------------------------------------------------- The transition function
  //
  // Left without a body on purpose: this is what the implementation supplies.
  // It has the shape of a reducer: (state, action) -> state.

  function Step(o: Order, a: Action): Order

  // ------------------------------------------------- Obligations: safety

  // {Inv} Step(a) {Inv}: every action keeps the order legal.
  lemma StepPreservesInv(o: Order, a: Action)
    requires Inv(o)
    ensures Inv(Step(o, a))

  // The price is fixed when the order is created.
  lemma TotalNeverChanges(o: Order, a: Action)
    ensures Step(o, a).total == o.total

  // A step either does nothing or follows one edge of the state machine.
  lemma StepFollowsEdges(o: Order, a: Action)
    ensures Step(o, a) == o || Edge(o.status, a, Step(o, a).status)

  // ------------------------------------------------- Obligations: progress
  //
  // Without these, an implementation that ignores every action would satisfy
  // everything above. Each one says a valid request must be honoured.

  lemma PayInFullWorks(o: Order)
    requires o.status == Created
    ensures Step(o, Pay(o.total)).status == Paid

  lemma CancelWorks(o: Order)
    requires o.status == Created
    ensures Step(o, Cancel).status == Cancelled

  lemma ShipWorks(o: Order)
    requires o.status == Paid
    ensures Step(o, Ship).status == Shipped

  lemma RefundInFullWorks(o: Order)
    requires o.status == Paid
    ensures Step(o, Refund(o.paid)).status == Refunded

  lemma DeliverWorks(o: Order)
    requires o.status == Shipped
    ensures Step(o, Deliver).status == Delivered

  // ------------------------------------------------- Consequences
  //
  // These are proved here, once, from the obligations alone. Every implementation
  // that refines this module inherits them.

  lemma NewIsLegal(total: nat)
    ensures Inv(New(total))
  {
  }

  // Feed a whole sequence of actions through the machine.
  function Run(o: Order, actions: seq<Action>): Order
    decreases |actions|
  {
    if |actions| == 0 then o else Run(Step(o, actions[0]), actions[1..])
  }

  // Induction over the trace: if one step keeps the invariant, any number of steps do.
  lemma InvHoldsAlongAnyTrace(o: Order, actions: seq<Action>)
    requires Inv(o)
    ensures Inv(Run(o, actions))
    decreases |actions|
  {
    if |actions| > 0 {
      StepPreservesInv(o, actions[0]);
      InvHoldsAlongAnyTrace(Step(o, actions[0]), actions[1..]);
    }
  }
}
