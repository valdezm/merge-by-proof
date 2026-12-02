// SOLUTION to ../ex4_counter_reducer.dfy. Try the exercise before reading this.

datatype Action = Increment | Decrement | Reset

function Reduce(count: int, a: Action): int {
  match a
  case Increment => if count < 10 then count + 1 else count
  case Decrement => if count > 0 then count - 1 else count
  case Reset => 0
}

function Run(count: int, actions: seq<Action>): int
  decreases |actions|
{
  if |actions| == 0 then count else Run(Reduce(count, actions[0]), actions[1..])
}

ghost predicate Inv(count: int) {
  0 <= count <= 10
}

lemma ReducePreservesInv(count: int, a: Action)
  requires Inv(count)
  ensures Inv(Reduce(count, a))
{
}

lemma InvAlongAnyTrace(count: int, actions: seq<Action>)
  requires Inv(count)
  ensures Inv(Run(count, actions))
  decreases |actions|
{
  if |actions| > 0 {
    ReducePreservesInv(count, actions[0]);
    InvAlongAnyTrace(Reduce(count, actions[0]), actions[1..]);
  }
}

lemma CounterStaysInRange(actions: seq<Action>)
  ensures 0 <= Run(0, actions) <= 10
{
  InvAlongAnyTrace(0, actions);
}
