// PROPERTIES: order lifecycle. Each test is one obligation from the specification,
// checked on random inputs. Protected, like the specification.

import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";

import { step } from "../src/reducer.js";
import {
  STATUSES, edge, inv, newOrder, run, sameOrder,
  type Action, type Order, type Status,
} from "../src/spec.js";

// ---------------------------------------------------------------- generators

const amount = fc.nat({ max: 1000 });

// A legal order. Given the status and the price, the invariant fixes the rest.
const legalOrder: fc.Arbitrary<Order> = fc
  .record({ status: fc.constantFrom<Status>(...STATUSES), total: amount })
  .map(({ status, total }): Order => {
    if (status === "created" || status === "cancelled") return { status, total, paid: 0, refunded: 0 };
    if (status === "refunded") return { status, total, paid: total, refunded: total };
    return { status, total, paid: total, refunded: 0 };
  });

// An action. Amounts are biased towards `hint` so that pay-in-full and
// refund-in-full actually happen; uniformly random amounts almost never match.
function action(hint: number): fc.Arbitrary<Action> {
  const near = fc.oneof(fc.constant(hint), amount);
  return fc.oneof(
    near.map((n): Action => ({ type: "pay", amount: n })),
    fc.constant<Action>({ type: "ship" }),
    fc.constant<Action>({ type: "deliver" }),
    fc.constant<Action>({ type: "cancel" }),
    near.map((n): Action => ({ type: "refund", amount: n })),
  );
}

const orderAndAction = legalOrder.chain((o) => fc.tuple(fc.constant(o), action(o.total)));
const totalAndTrace = amount.chain((total) =>
  fc.tuple(fc.constant(total), fc.array(action(total), { maxLength: 30 })),
);

// ---------------------------------------------------------------- safety

test("generator only produces legal orders", () => {
  fc.assert(fc.property(legalOrder, (o) => inv(o)));
});

test("every action keeps the order legal", () => {
  fc.assert(fc.property(orderAndAction, ([o, a]) => inv(step(o, a))));
});

test("the price never changes", () => {
  fc.assert(fc.property(orderAndAction, ([o, a]) => step(o, a).total === o.total));
});

test("a step does nothing or follows one edge of the state machine", () => {
  fc.assert(
    fc.property(orderAndAction, ([o, a]) => {
      const next = step(o, a);
      return sameOrder(next, o) || edge(o.status, a, next.status);
    }),
  );
});

test("the order stays legal along any sequence of actions", () => {
  fc.assert(fc.property(totalAndTrace, ([total, actions]) => inv(run(step, newOrder(total), actions))));
});

test("an order is never shipped without being paid in full", () => {
  fc.assert(
    fc.property(totalAndTrace, ([total, actions]) => {
      const o = run(step, newOrder(total), actions);
      return !(o.status === "shipped" || o.status === "delivered") || (o.paid === total && o.refunded === 0);
    }),
  );
});

// ---------------------------------------------------------------- progress

test("paying the full price marks a new order paid", () => {
  fc.assert(fc.property(amount, (total) => step(newOrder(total), { type: "pay", amount: total }).status === "paid"));
});

test("a new order can be cancelled", () => {
  fc.assert(fc.property(amount, (total) => step(newOrder(total), { type: "cancel" }).status === "cancelled"));
});

test("a paid order can be shipped, then delivered", () => {
  fc.assert(
    fc.property(amount, (total) => {
      const o = run(step, newOrder(total), [{ type: "pay", amount: total }, { type: "ship" }, { type: "deliver" }]);
      return o.status === "delivered";
    }),
  );
});

test("a paid order can be refunded in full", () => {
  fc.assert(
    fc.property(amount, (total) => {
      const o = run(step, newOrder(total), [{ type: "pay", amount: total }, { type: "refund", amount: total }]);
      return o.status === "refunded" && o.refunded === total;
    }),
  );
});

// ---------------------------------------------------------------- examples

test("a partial payment is ignored", () => {
  assert.deepEqual(step(newOrder(100), { type: "pay", amount: 40 }), newOrder(100));
});

test("shipping an unpaid order is ignored", () => {
  assert.deepEqual(step(newOrder(100), { type: "ship" }), newOrder(100));
});
