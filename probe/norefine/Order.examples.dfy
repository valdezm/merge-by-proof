// EXAMPLES: order lifecycle.
//
// The readback (READBACK.md) makes claims in plain English about what the
// specification requires, forbids and permits. Each claim names a lemma in this
// file, so the verifier checks the English.
//
// Protected, like the specification.

include "Order.impl.dfy"

// Claims that hold for EVERY implementation that meets the specification.
// `import M : OrderSpec` means "M is any module that refines OrderSpec", so the
// only facts available here are the ones the specification guarantees.
abstract module OrderRequires {
  import M : OrderSpec

  lemma Requires_HappyPath(total: nat)
    ensures var o1 := M.Step(M.New(total), M.Pay(total));
            var o2 := M.Step(o1, M.Ship);
            var o3 := M.Step(o2, M.Deliver);
            o1.status == M.Paid && o2.status == M.Shipped && o3.status == M.Delivered
  {
    var o0 := M.New(total);
    M.PayInFullWorks(o0);
    var o1 := M.Step(o0, M.Pay(total));
    M.ShipWorks(o1);
    var o2 := M.Step(o1, M.Ship);
    M.DeliverWorks(o2);
  }

  lemma Requires_PaidOrderCanBeRefunded(total: nat)
    ensures var o1 := M.Step(M.New(total), M.Pay(total));
            var o2 := M.Step(o1, M.Refund(o1.paid));
            o2.status == M.Refunded && o2.refunded == total
  {
    var o0 := M.New(total);
    M.NewIsLegal(total);
    M.PayInFullWorks(o0);
    var o1 := M.Step(o0, M.Pay(total));
    M.StepPreservesInv(o0, M.Pay(total));
    M.TotalNeverChanges(o0, M.Pay(total));
    M.RefundInFullWorks(o1);
    M.StepPreservesInv(o1, M.Refund(o1.paid));
    M.TotalNeverChanges(o1, M.Refund(o1.paid));
  }

  // Whatever actions arrive, in whatever order, an order that reaches Shipped or
  // Delivered has been paid in full and not refunded.
  lemma Forbids_ShippingUnpaid(total: nat, actions: seq<M.Action>)
    ensures var o := M.Run(M.New(total), actions);
            o.status in {M.Shipped, M.Delivered} ==> o.paid == total && o.refunded == 0
  {
    M.NewIsLegal(total);
    M.InvHoldsAlongAnyTrace(M.New(total), actions);
    PriceIsFixedAlongAnyTrace(M.New(total), actions);
  }

  lemma Forbids_RefundingMoreThanPaid(total: nat, actions: seq<M.Action>)
    ensures M.Run(M.New(total), actions).refunded <= M.Run(M.New(total), actions).paid <= total
  {
    M.NewIsLegal(total);
    M.InvHoldsAlongAnyTrace(M.New(total), actions);
    PriceIsFixedAlongAnyTrace(M.New(total), actions);
  }

  // No single action ships an order that was not already paid.
  lemma Forbids_SkippingPayment(o: M.Order, a: M.Action)
    requires o.status == M.Created
    ensures M.Step(o, a).status != M.Shipped && M.Step(o, a).status != M.Delivered
  {
    M.StepFollowsEdges(o, a);
  }

  // Delivered, Cancelled and Refunded are final.
  lemma Forbids_LeavingAFinalState(o: M.Order, a: M.Action)
    requires o.status in {M.Delivered, M.Cancelled, M.Refunded}
    ensures M.Step(o, a) == o
  {
    M.StepFollowsEdges(o, a);
  }

  lemma PriceIsFixedAlongAnyTrace(o: M.Order, actions: seq<M.Action>)
    ensures M.Run(o, actions).total == o.total
    decreases |actions|
  {
    if |actions| > 0 {
      M.TotalNeverChanges(o, actions[0]);
      PriceIsFixedAlongAnyTrace(M.Step(o, actions[0]), actions[1..]);
    }
  }
}

// Apply those claims to the real implementation. This line only resolves if
// OrderImpl refines OrderSpec, so the implementation cannot stop refining the
// specification without this protected file failing to verify.
module OrderRequiresHoldForImpl refines OrderRequires {
  import M = OrderImpl
}

// Claims about choices the specification leaves open. The implementation meets
// the specification and behaves this way, so the specification PERMITS it. If one
// of these surprises you, the specification is missing a rule.
module OrderPermits {
  import M = OrderImpl

  lemma Permits_PartialPaymentIsIgnored()
    ensures M.Step(M.New(100), M.Pay(40)) == M.New(100)
  {
  }

  lemma Permits_OverpaymentIsIgnored()
    ensures M.Step(M.New(100), M.Pay(150)) == M.New(100)
  {
  }

  lemma Permits_PartialRefundIsIgnored()
    ensures var paid := M.Step(M.New(100), M.Pay(100));
            M.Step(paid, M.Refund(30)) == paid
  {
  }

  lemma Permits_FreeOrderIsPaidByPayingZero()
    ensures M.Step(M.New(0), M.Pay(0)).status == M.Paid
  {
  }
}
