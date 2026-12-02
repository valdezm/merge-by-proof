import MergeByProof.Orders.Solution

/-!
# Examples: order lifecycle

Concrete cases the readback cites. Each is checked by evaluating the implementation, so these
are facts about what this implementation does. Where the specification does not force the
outcome, the example shows what the specification PERMITS.

Protected, like the specification.
-/

namespace MergeByProof.Orders.Examples

/-- A partial payment is ignored. The specification only says what a full payment must do. -/
theorem permits_partial_payment_ignored :
    step (Order.new 100) (.pay 40) = Order.new 100 := by decide

/-- So is an overpayment. -/
theorem permits_overpayment_ignored :
    step (Order.new 100) (.pay 150) = Order.new 100 := by decide

/-- A partial refund is ignored. -/
theorem permits_partial_refund_ignored :
    step (step (Order.new 100) (.pay 100)) (.refund 30) = step (Order.new 100) (.pay 100) := by
  decide

/-- An order with a price of zero is paid by paying zero. -/
theorem permits_free_order_paid_with_zero :
    (step (Order.new 0) (.pay 0)).status = .paid := by decide

/-- Shipping a new order does nothing. Forced by the specification (`follows_edges`). -/
theorem forbids_shipping_unpaid_example :
    step (Order.new 100) .ship = Order.new 100 := by decide

end MergeByProof.Orders.Examples
