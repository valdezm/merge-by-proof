// SPECIFICATION: order lifecycle, as executable predicates.
//
// The same specification as examples/dafny/order_lifecycle/Order.spec.dfy and
// examples/lean/MergeByProof/Orders/Spec.lean. There a checker proves the
// reducer satisfies it for every input. Here property tests try a few hundred
// random inputs. That finds most bugs quickly and proves nothing: see README.md.
//
// Protected, like the other specifications.

export type Status = "created" | "paid" | "shipped" | "delivered" | "cancelled" | "refunded";

export interface Order {
  readonly status: Status;
  readonly total: number;
  readonly paid: number;
  readonly refunded: number;
}

export type Action =
  | { readonly type: "pay"; readonly amount: number }
  | { readonly type: "ship" }
  | { readonly type: "deliver" }
  | { readonly type: "cancel" }
  | { readonly type: "refund"; readonly amount: number };

export type Reducer = (order: Order, action: Action) => Order;

export const STATUSES: readonly Status[] = [
  "created", "paid", "shipped", "delivered", "cancelled", "refunded",
];

export function newOrder(total: number): Order {
  return { status: "created", total, paid: 0, refunded: 0 };
}

// The edges of the state machine. Any status change not listed here is forbidden.
//
//   created --pay-----> paid --ship--> shipped --deliver--> delivered
//      |                  |
//      +--cancel--> cancelled
//                         +--refund--> refunded
export function edge(from: Status, action: Action, to: Status): boolean {
  return (
    (from === "created" && action.type === "pay" && to === "paid") ||
    (from === "created" && action.type === "cancel" && to === "cancelled") ||
    (from === "paid" && action.type === "ship" && to === "shipped") ||
    (from === "paid" && action.type === "refund" && to === "refunded") ||
    (from === "shipped" && action.type === "deliver" && to === "delivered")
  );
}

// The legal states.
export function inv(o: Order): boolean {
  const isCount = (n: number) => Number.isInteger(n) && n >= 0;
  if (!isCount(o.total) || !isCount(o.paid) || !isCount(o.refunded)) return false;
  // Money is never created.
  if (o.paid > o.total || o.refunded > o.paid) return false;
  // Nothing has been collected on a new or cancelled order.
  if ((o.status === "created" || o.status === "cancelled") && o.paid !== 0) return false;
  // Goods only move on an order that is paid in full and not refunded.
  if (
    (o.status === "paid" || o.status === "shipped" || o.status === "delivered") &&
    !(o.paid === o.total && o.refunded === 0)
  ) return false;
  // A refund returns everything that was paid.
  if (o.status === "refunded" && !(o.paid === o.total && o.refunded === o.paid)) return false;
  return true;
}

export function sameOrder(a: Order, b: Order): boolean {
  return a.status === b.status && a.total === b.total && a.paid === b.paid && a.refunded === b.refunded;
}

export function run(step: Reducer, order: Order, actions: readonly Action[]): Order {
  return actions.reduce(step, order);
}
