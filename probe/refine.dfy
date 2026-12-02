// Probe 1: spec as an abstract module, implementation as a refinement.
abstract module OrderSpec {
  datatype Status = Created | Paid | Shipped
  datatype Order = Order(status: Status, total: nat, paid: nat)
  datatype Action = Pay(amount: nat) | Ship

  ghost predicate Inv(o: Order) { o.status == Shipped ==> o.paid == o.total }

  function Step(o: Order, a: Action): Order

  lemma StepPreservesInv(o: Order, a: Action)
    requires Inv(o)
    ensures Inv(Step(o, a))

  lemma PayWorks(o: Order)
    requires o.status == Created
    ensures Step(o, Pay(o.total)).status == Paid
}

module OrderImpl refines OrderSpec {
  function Step(o: Order, a: Action): Order {
    match a
    case Pay(amount) =>
      if o.status == Created && amount == o.total then o.(status := Paid, paid := amount) else o
    case Ship =>
      if o.status == Paid && o.paid == o.total then o.(status := Shipped) else o
  }
  lemma StepPreservesInv(o: Order, a: Action) { }
  lemma PayWorks(o: Order) { }
}

// Probe 1b: abstract method contract refined by an imperative body.
abstract module MaxSpec {
  method Max(a: array<int>) returns (m: int)
    requires a.Length > 0
    ensures forall i :: 0 <= i < a.Length ==> a[i] <= m
    ensures exists i :: 0 <= i < a.Length && a[i] == m
}

module MaxImpl refines MaxSpec {
  method Max(a: array<int>) returns (m: int)
  {
    m := a[0];
    var i := 1;
    while i < a.Length
      invariant 1 <= i <= a.Length
      invariant forall k :: 0 <= k < i ==> a[k] <= m
      invariant exists k :: 0 <= k < i && a[k] == m
    {
      if a[i] > m { m := a[i]; }
      i := i + 1;
    }
  }
}
