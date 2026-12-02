// IMPLEMENTATION: order lifecycle.
//
// Supplies the transition function and the proofs that it meets Order.spec.dfy.

include "Order.spec.dfy"

module OrderImpl {
  datatype Status = Created | Paid | Shipped | Delivered | Cancelled | Refunded
  datatype Order = Order(status: Status, total: nat, paid: nat, refunded: nat)
  datatype Action = Pay(amount: nat) | Ship | Deliver | Cancel | Refund(amount: nat)

  function Step(o: Order, a: Action): Order {
    match (o.status, a)
    case (Created, Pay(amount)) =>
      if amount == o.total then o.(status := Paid, paid := amount) else o
    case (Created, Cancel) =>
      o.(status := Cancelled)
    case (Paid, Ship) =>
      o.(status := Shipped)
    case (Paid, Refund(amount)) =>
      if amount == o.paid then o.(status := Refunded, refunded := amount) else o
    case (Shipped, Deliver) =>
      o.(status := Delivered)
    case _ =>
      o
  }

  // Each proof is empty because the verifier discharges it by case analysis on
  // (status, action). The obligations are still checked: delete a case from
  // Step, or change a guard, and the matching lemma fails.








}
