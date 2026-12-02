"""Command line for merge-by-proof. Run `mbp --help`."""

import argparse
import json
import os
import shutil
import sys
from typing import List

from . import __version__, explain, hooks, ledger, screen, textscan, verify
from .config import CONFIG_NAME, ConfigError, find_root, load

STARTER = {
    "version": 1,
    "base_ref": "origin/main",
    "spec_edits": "ask",
    "eligible_tiers": ["proved"],
    "review_exempt": [],
    "learner_owned": [],
    "trusted": [],
    "modules": [],
}


def _print_results(cfg, results, as_json: bool, show_failures: bool) -> None:
    if as_json:
        print(json.dumps([r.as_dict() for r in results], indent=2))
        return
    for r in results:
        mark = {"passed": "ok  ", "failed": "FAIL", "unavailable": "skip"}[r.status]
        extra = " (cached)" if r.cached else ""
        print("%s  %-34s %-7s %s%s" % (mark, r.module, r.tier, r.summary, extra))
    if show_failures:
        for r in results:
            for f in r.failures:
                print("\n--- %s ---\n%s" % (r.module, explain.render_failure(f, cfg.root)))


def _exit_code(results) -> int:
    if any(r.status == "failed" for r in results):
        return 1
    if any(r.status == "unavailable" for r in results):
        return 3
    return 0


def cmd_verify(args) -> int:
    cfg = load()
    names = args.modules or None
    if args.dirty:
        state = verify.load_state(cfg)
        names = [m.name for m in cfg.modules if verify.is_dirty(cfg, m, state)]
        if not names:
            print("nothing to verify: every module is recorded as passing")
            return 0
    results = verify.verify_all(cfg, names, use_cache=not args.no_cache,
                                counterexamples=args.counterexamples)
    _print_results(cfg, results, args.json, show_failures=not args.quiet)
    return _exit_code(results)


def cmd_explain(args) -> int:
    cfg = load()
    results = verify.verify_all(cfg, args.modules or None, use_cache=False, counterexamples=True)
    failing = [r for r in results if r.failures]
    if args.json:
        print(json.dumps([r.as_dict() for r in failing], indent=2))
        return 1 if failing else _exit_code(results)
    if not failing:
        print("nothing to explain: no failures")
        return _exit_code(results)
    for r in failing:
        print("## %s: %s (%s)\n" % (r.module, r.summary, r.judge))
        for f in r.failures:
            print(explain.render_failure(f, cfg.root))
            print()
    return 1


def cmd_scan(args) -> int:
    cfg = load()
    findings = []
    for m in cfg.modules:
        findings.extend(verify.scan_module(cfg, m))
    if args.json:
        print(json.dumps([f.as_dict() for f in findings], indent=2))
    else:
        for f in findings:
            print("%-11s %s:%d  %s\n            %s" % (f.severity, f.path, f.line, f.text, f.why))
        if not findings:
            print("no escape hatches found")
    return 1 if any(f.severity != "note" for f in findings) else 0


def cmd_ledger(args) -> int:
    cfg = load()
    led = ledger.build(cfg, base=args.base, use_cache=args.cached)
    if args.screen and cfg.screener:
        try:
            items = screen.build_items(cfg, args.base)
            for flag in screen.flags(items, screen.run_screener(cfg, items)):
                led.reasons.append(flag["message"])
            if led.verdict == "eligible" and led.reasons:
                led.verdict = "review-required"
        except Exception as exc:   # screening is advisory; say so and carry on
            sys.stderr.write("mbp: screener skipped: %s\n" % exc)
    if args.json:
        print(json.dumps(led.as_dict(), indent=2))
    else:
        print(ledger.render(led, cfg))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for line in ledger.github_report(led, cfg):
            print(line)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(ledger.render(led, cfg))
    if led.verdict == "blocked":
        return 1
    if led.verdict == "unverified":
        return 3
    if args.require_eligible and led.verdict != "eligible":
        return 2
    return 0


def cmd_readback(args) -> int:
    cfg = load()
    bad = 0
    for m in cfg.modules:
        info = ledger.check_readback(cfg, m)
        if info["status"] == "none":
            continue
        print("%-10s %s" % (info["status"], m.name))
        if info["status"] != "fresh":
            bad += 1
            print("           expected `spec-sha256: %s` in %s" % (info.get("expected"), info.get("path")))
        for ref in info["dangling"]:
            bad += 1
            print("           cites `%s`, which does not exist" % ref)
    return 1 if bad else 0


def cmd_spec_hash(args) -> int:
    cfg = load()
    for name in args.modules:
        print(verify.spec_hash(cfg, cfg.module(name)))
    return 0


def cmd_classify(args) -> int:
    cfg = load()
    for path in args.paths:
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(cfg.root)).replace(os.sep, "/")
        cls, module = cfg.classify(rel)
        print("%-10s %-30s %s" % (cls, module.name if module else "-", rel))
    return 0


def cmd_screen(args) -> int:
    cfg = load()
    items = screen.build_items(cfg, args.base)
    if args.dry_run or not cfg.screener:
        print(json.dumps({"protocol": "mbp-screen/1", "items": items}, indent=2))
        if not cfg.screener:
            sys.stderr.write("mbp: no screener configured; printed the request it would receive\n")
        return 0
    found = screen.flags(items, screen.run_screener(cfg, items), args.threshold)
    if args.json:
        print(json.dumps(found, indent=2))
    else:
        for flag in found:
            print(flag["message"])
        if not found:
            print("screener raised nothing over %d item(s)" % len(items))
    return 0


def cmd_doctor(args) -> int:
    root = find_root()
    print("merge-by-proof %s" % __version__)
    print("project root   %s" % (root or "not found: no %s here or above" % CONFIG_NAME))
    problems = 0
    cfg = None
    if root:
        try:
            cfg = load(root)
            print("config         ok, %d module(s)" % len(cfg.modules))
        except ConfigError as exc:
            print("config         INVALID: %s" % exc)
            problems += 1
    needed = {m.verifier for m in cfg.modules} if cfg else {"dafny", "lean"}
    dafny = verify.find_tool("dafny")
    if dafny:
        ok, version = verify.tool_version(dafny, root or os.getcwd())
        print("dafny          %s (%s)" % (version if ok else "does not start: " + version, dafny))
        problems += 0 if ok or "dafny" not in needed else 1
    else:
        print("dafny          not found%s" % ("  <- needed by this project" if "dafny" in needed else ""))
        problems += 1 if "dafny" in needed else 0
    lake = verify.find_tool("lake")
    lean_roots = sorted({m.root for m in cfg.modules if m.verifier == "lean"}) if cfg else []
    if lake:
        for lean_root in lean_roots or [""]:
            where = os.path.join(root, lean_root) if root else os.getcwd()
            ok, version = verify.tool_version(lake, where)
            print("lake           %s (in %s)" % (version if ok else "does not start: " + version,
                                                 lean_root or "."))
            problems += 0 if ok or "lean" not in needed else 1
    else:
        print("lake           not found%s" % ("  <- needed by this project" if "lean" in needed else ""))
        problems += 1 if "lean" in needed else 0
    print("bwrap          %s" % (shutil.which("bwrap") or "not found (the Lean judge will run without a sandbox)"))
    if cfg:
        base = ledger.resolve_base(cfg)
        print("base branch    %s" % (base or "not found (the ledger will treat every file as new)"))
        for m in cfg.modules:
            files = cfg.files(m, "spec") + cfg.files(m, "impl")
            if not files:
                print("module %-22s matches no files" % m.name)
                problems += 1
    print("hooks          run `/hooks` inside Claude Code to confirm they are registered")
    return 1 if problems else 0


def cmd_init(args) -> int:
    path = os.path.join(os.getcwd(), CONFIG_NAME)
    if os.path.exists(path):
        print("%s already exists" % CONFIG_NAME)
        return 1
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(STARTER, fh, indent=2)
        fh.write("\n")
    print("wrote %s. Next: add a module (see docs/configuration.md), then run `mbp doctor`." % CONFIG_NAME)
    return 0


def cmd_hook(args) -> int:
    return hooks.main(args.event)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mbp", description="merge-by-proof: check code against its specification.")
    p.add_argument("--version", action="version", version="mbp " + __version__)
    sub = p.add_subparsers(dest="command")

    s = sub.add_parser("verify", help="run each module's checker")
    s.add_argument("modules", nargs="*")
    s.add_argument("--no-cache", action="store_true", help="re-check modules recorded as passing")
    s.add_argument("--dirty", action="store_true", help="only modules not recorded as passing")
    s.add_argument("--counterexamples", action="store_true", help="ask Dafny for counterexamples")
    s.add_argument("--json", action="store_true")
    s.add_argument("--quiet", action="store_true", help="one line per module, no failure detail")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("explain", help="re-check and explain every failure, with counterexamples")
    s.add_argument("modules", nargs="*")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_explain)

    s = sub.add_parser("scan", help="look for constructs that pass a check without proving anything")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("ledger", help="what is proved, what is not, and whether review is needed")
    s.add_argument("--base", help="branch or commit to compare with")
    s.add_argument("--cached", action="store_true", help="reuse recorded passes (never in CI)")
    s.add_argument("--json", action="store_true")
    s.add_argument("--output", help="also write the Markdown ledger to this file")
    s.add_argument("--screen", action="store_true", help="add the configured screener's flags")
    s.add_argument("--require-eligible", action="store_true",
                   help="exit 2 unless the change may merge without review")
    s.set_defaults(func=cmd_ledger)

    s = sub.add_parser("readback", help="check each readback still matches its specification")
    s.set_defaults(func=cmd_readback)

    s = sub.add_parser("spec-hash", help="print the hash a module's readback must carry")
    s.add_argument("modules", nargs="+")
    s.set_defaults(func=cmd_spec_hash)

    s = sub.add_parser("classify", help="show how paths are classified (spec, impl, protected...)")
    s.add_argument("paths", nargs="+")
    s.set_defaults(func=cmd_classify)

    s = sub.add_parser("screen", help="ask the configured decision model about the diff")
    s.add_argument("--base")
    s.add_argument("--threshold", type=float, default=0.7)
    s.add_argument("--dry-run", action="store_true", help="print the request without sending it")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_screen)

    s = sub.add_parser("doctor", help="check the setup")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("init", help="write a starter %s" % CONFIG_NAME)
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("hook", help="Claude Code hook entry point (reads the hook JSON on stdin)")
    s.add_argument("event", choices=sorted(hooks.HANDLERS))
    s.set_defaults(func=cmd_hook)
    return p


def main(argv: List[str] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except ConfigError as exc:
        sys.stderr.write("mbp: %s\n" % exc)
        return 2
    except RuntimeError as exc:
        sys.stderr.write("mbp: %s\n" % exc)
        return 2
