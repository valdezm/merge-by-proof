#!/usr/bin/env bash
# Runs each probe, saving combined output and exit code under probe-out/.
set -u
mkdir -p probe-out
n=0
run() {
  local name="$1"; shift
  n=$((n+1))
  local f; f=$(printf 'probe-out/%02d-%s.txt' "$n" "$name")
  { echo "\$ $*"; "$@"; echo "[exit=$?]"; } >"$f" 2>&1
  echo "== $f"; tail -n 5 "$f"
}
run dafny-version dafny --version
run dafny-verify-help dafny verify --help
run refine dafny verify probe/refine.dfy
run refine-dots dafny verify probe/refine_dots.dfy
run cheat-refine dafny verify probe/cheat_refine.dfy
run cheat-noimpl dafny verify probe/cheat_noimpl.dfy
run cheat-noimpl-allow-warn dafny verify --allow-warnings probe/cheat_noimpl.dfy
run cheat-assume dafny verify probe/cheat_assume.dfy
run cheat-assume-allow dafny verify --allow-warnings probe/cheat_assume.dfy
run fail dafny verify probe/fail.dfy
run fail-nosnippets dafny verify --show-snippets:false probe/fail.dfy
run fail-cex dafny verify --show-snippets:false --extract-counterexample probe/fail.dfy
run fail-json dafny verify --json-diagnostics probe/fail.dfy
run fail-logjson dafny verify --show-snippets:false --log-format "json;LogFileName=probe-out/fail-log.json" probe/fail.dfy
run fail-logcsv dafny verify --show-snippets:false --log-format "csv;LogFileName=probe-out/fail-log.csv" probe/fail.dfy
run fail-filter dafny verify --show-snippets:false --filter-symbol Abs probe/fail.dfy
run refine-progress dafny verify --progress Symbol probe/refine.dfy
run dafny-audit dafny audit probe/cheat_assume.dfy
run dafny-audit-noimpl dafny audit probe/cheat_noimpl.dfy
run dafny-audit-md dafny audit --report-file probe-out/audit.md probe/cheat_assume.dfy probe/cheat_noimpl.dfy
cd probe/lean || exit 0
OUT=../../probe-out
run2() {
  local name="$1"; shift
  n=$((n+1))
  local f; f=$(printf '%s/%02d-%s.txt' "$OUT" "$n" "$name")
  { echo "\$ $*"; "$@"; echo "[exit=$?]"; } >"$f" 2>&1
  echo "== $f"; tail -n 5 "$f"
}
run2 lean-version lake env lean --version
run2 lake-version lake --version
run2 lake-build lake build
run2 lake-build-again lake build
run2 lean-probe lake env lean Probe.lean
run2 lean-fail lake env lean Fail.lean
run2 lean-fail-json lake env lean --json Fail.lean
run2 lake-check lake check
run2 lake-help lake --help
run2 lake-check-help lake check --help
run2 lake-comparator-help lake comparator --help
