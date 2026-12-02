// EXERCISE 4: the invariant of a reducer.
//
// Run:   dafny verify ex4_counter_reducer.dfy
//
// No loop here. `Reduce` is a reducer: (state, action) -> state. `Run` feeds it
// a list of actions, which is what a store does. The claim at the bottom says
// the counter never leaves 0..10, however many actions arrive.
//
// The proof is by induction over the list of actions, and it is already
// written. What is missing is the invariant it carries from one step to the
// next: `Inv` is `true`, which says nothing. Replace it.
//
// This is the same job as a loop invariant. A loop runs a body many times; a
// store runs a reducer many times. Either way you need a statement that is
// true at the start and that one more step cannot break.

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
  true // TODO(you): replace `true` with the set of legal counter values.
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
