# Readback: order lifecycle (Lean)

spec-sha256: `2d4160db0cbc24b2516040b0b4d73be0f1c4b3a4037a90ecc5fe7b63e63198bb`

What `Spec.lean` says, in plain language. The same specification as the Dafny example in
`examples/dafny/order_lifecycle`. Every claim names what checks it.

`lake comparator` checks that `Solution.lean` proves `step_meets_spec` exactly as stated in
`Challenge.lean`, using only the axioms listed in `comparator/orders.json`.

## Requires

- A new order paid in full, then shipped, then delivered, ends up delivered, for every
  implementation that meets the specification. Checked by `happy_path`.
- Each valid request is honoured: pay in full, cancel, ship, refund in full, deliver.
  Checked by `step_meets_spec`, whose statement is `Meets`.

## Forbids

- Reaching an illegal state through any sequence of actions. Checked by `legal_along_any_trace`.
- Shipping or delivering an order that is not paid in full. Checked by `shipped_implies_paid`.
- Any status change that is not an edge of the state machine. Checked by `step_meets_spec`
  through `Edge`.
- Shipping a new order: it stays new. Checked by `forbids_shipping_unpaid_example`.

## Permits

The specification leaves these open. This is what the current implementation does.

- A partial payment is ignored. Checked by `permits_partial_payment_ignored`.
- An overpayment is ignored. Checked by `permits_overpayment_ignored`.
- A partial refund is ignored. Checked by `permits_partial_refund_ignored`.
- An order with a price of zero is paid by paying zero.
  Checked by `permits_free_order_paid_with_zero`.

## Open questions

The same as the Dafny version: silent rejection of a wrong payment, no cancellation after
payment, no refund after shipping, and nothing about who may act.
