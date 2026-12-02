# Readback: order lifecycle (Dafny)

spec-sha256: `882383fea742c0262bdac243204bdc9287b2996af06b6454875233c38c3d2e62`

What `Order.spec.dfy` says, in plain language. Every claim names the lemma that checks it.
If a sentence here is not what you want, the specification is wrong, whatever the proofs say.

## Requires

Every correct implementation must do these.

- A new order paid in full, then shipped, then delivered, ends up delivered.
  Checked by `Requires_HappyPath`.
- Paying exactly the price on a new order marks it paid. Checked by `PayInFullWorks`.
- A new order can be cancelled. Checked by `CancelWorks`.
- A paid order can be shipped. Checked by `ShipWorks`.
- A shipped order can be delivered. Checked by `DeliverWorks`.
- A paid order can be refunded in full, and the refund equals the price.
  Checked by `RefundInFullWorks` and `Requires_PaidOrderCanBeRefunded`.

## Forbids

No correct implementation can ever do these, whatever actions arrive and in whatever order.

- Ship or deliver an order that has not been paid in full. Checked by `Forbids_ShippingUnpaid`.
- Refund more than was paid, or collect more than the price.
  Checked by `Forbids_RefundingMoreThanPaid`.
- Take a new order straight to shipped or delivered in one step.
  Checked by `Forbids_SkippingPayment`.
- Change an order that is delivered, cancelled or refunded.
  Checked by `Forbids_LeavingAFinalState`.
- Change the price after the order is created. Checked by `TotalNeverChanges`.
- Change status along any edge not drawn in the diagram. Checked by `StepFollowsEdges`.
- Leave the legal states at all. Checked by `StepPreservesInv` and `InvHoldsAlongAnyTrace`.

## Permits

The specification leaves these open. This is what the current implementation does.

- A partial payment is ignored: paying 40 on a 100 order changes nothing.
  Checked by `Permits_PartialPaymentIsIgnored`.
- An overpayment is ignored the same way. Checked by `Permits_OverpaymentIsIgnored`.
- A partial refund is ignored. Checked by `Permits_PartialRefundIsIgnored`.
- An order with a price of zero is paid by paying zero.
  Checked by `Permits_FreeOrderIsPaidByPayingZero`.

## Open questions

- Ignoring a wrong payment silently is permitted. Should it be an error the caller can see?
  The specification has no notion of rejection.
- There is no way to cancel a paid order except by refunding it, and no refund after shipping.
  Intended, or missing edges?
- Nothing says who may perform an action. Authorisation is outside this specification.
