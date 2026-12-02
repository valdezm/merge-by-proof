// IMPLEMENTATION: order lifecycle reducer.
//
// (state, action) -> state. The same function as `Step` in the Dafny example and
// `step` in the Lean example.

import type { Action, Order } from "./spec.js";

export function step(o: Order, a: Action): Order {
  switch (o.status) {
    case "created":
      if (a.type === "pay" && a.amount === o.total) return { ...o, status: "paid", paid: a.amount };
      if (a.type === "cancel") return { ...o, status: "cancelled" };
      return o;
    case "paid":
      if (a.type === "ship") return { ...o, status: "shipped" };
      if (a.type === "refund" && a.amount === o.paid) return { ...o, status: "refunded", refunded: a.amount };
      return o;
    case "shipped":
      if (a.type === "deliver") return { ...o, status: "delivered" };
      return o;
    case "delivered":
    case "cancelled":
    case "refunded":
      return o;
    default: {
      // Exhaustiveness: adding a Status without handling it is a compile error.
      const unreachable: never = o.status;
      return unreachable;
    }
  }
}
