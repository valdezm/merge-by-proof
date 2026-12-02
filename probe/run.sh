#!/usr/bin/env bash
set -u
mkdir -p probe-out
n=0
run() {
  local name="$1"; shift
  n=$((n+1))
  local f; f=$(printf '%s/probe-out/%02d-%s.txt' "$ROOT" "$n" "$name")
  { echo "\$ $*"; "$@"; echo "[exit=$?]"; } >"$f" 2>&1
  echo "== $f"; tail -n 3 "$f"
}
ROOT=$(pwd)
D=examples/dafny
for m in order_lifecycle:Order account_ledger:Ledger binary_search:Search traffic_light:Traffic; do
  dir=${m%%:*}; base=${m##*:}
  run "verify-$dir" dafny verify --show-snippets:false "$D/$dir/$base.impl.dfy" "$D/$dir/$base.examples.dfy"
  run "audit-$dir" dafny audit "$D/$dir/$base.impl.dfy" "$D/$dir/$base.examples.dfy"
done
run "csv-order" dafny verify --show-snippets:false --log-format "csv;LogFileName=$ROOT/probe-out/order.csv" "$D/order_lifecycle/Order.impl.dfy" "$D/order_lifecycle/Order.examples.dfy"
for f in $D/exercises/solutions/*.dfy; do run "solution-$(basename "$f" .dfy)" dafny verify --show-snippets:false "$f"; done
for f in $D/exercises/ex*.dfy; do run "exercise-$(basename "$f" .dfy)" dafny verify --show-snippets:false --extract-counterexample "$f"; done
run "neg-norefine" dafny verify --show-snippets:false probe/norefine/Order.impl.dfy probe/norefine/Order.examples.dfy
run "neg-missing" dafny verify --show-snippets:false probe/missing/Order.impl.dfy probe/missing/Order.examples.dfy
run "neg-missing-audit" dafny audit probe/missing/Order.impl.dfy
run "neg-buggy" dafny verify --show-snippets:false --extract-counterexample probe/buggy/Order.impl.dfy
run "resolve-only" dafny resolve "$D/order_lifecycle/Order.impl.dfy"
cd examples/lean || exit 0
run "lake-build" lake build
cp lake-manifest.json "$ROOT/probe-out/lake-manifest.json" 2>/dev/null
run "bwrap-version" bwrap --version
run "cmp-orders" lake comparator --config comparator/orders.json
run "cmp-ledger" lake comparator --config comparator/ledger.json
run "cmp-orders-nosandbox" lake comparator --inadvisably-no-sandbox --config comparator/orders.json
run "cmp-ledger-nosandbox" lake comparator --inadvisably-no-sandbox --config comparator/ledger.json
for c in Weaker Axiom Sorry; do
  run "cmp-cheat-$c" lake comparator --config comparator/cheat_$c.json
  run "cmp-cheat-$c-nosandbox" lake comparator --inadvisably-no-sandbox --config comparator/cheat_$c.json
done
run "lake-check" lake check
run "lake-check-nosandbox" lake check --inadvisably-no-sandbox
run "lean-json-orders" lake env lean --json MergeByProof/Orders/Solution.lean
run "lean-json-ledger" lake env lean --json MergeByProof/Ledger/Solution.lean
run "lean-json-traffic" lake env lean --json MergeByProof/TrafficLight.lean
run "lean-json-model" lake env lean --json MergeByProof/Model.lean
run "lean-json-spec" lake env lean --json MergeByProof/Orders/Spec.lean
