"""Configuration: what is specification, what is implementation, and how each module is checked.

The whole tool turns on one question about a file path: who is allowed to change it?

  spec       states what must hold. The engineer owns it. An agent edit needs approval.
  impl       code and proofs. The agent owns it. The verifier judges it.
  protected  decides what gets checked (this config, hooks, CI, toolchain pins).
  learner    an exercise file. The engineer writes it; the agent may only hint.
  exempt     reviewed some other way (for example docs), never blocks eligibility.
  uncovered  anything else. No proof says anything about it, so it needs a human.
"""

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

CONFIG_NAME = "mbp.json"
STATE_DIR = ".mbp"

VERIFIERS = ("dafny", "lean", "command")

# Always protected, whatever the config says.
DEFAULT_PROTECTED = [
    CONFIG_NAME,
    STATE_DIR + "/**",
    ".claude/**",
    ".github/workflows/**",
    ".github/CODEOWNERS",
    "CODEOWNERS",
]

# Files beside a Lean module that decide what is built and with which compiler.
LEAN_BUILD_FILES = ["lean-toolchain", "lakefile.toml", "lakefile.lean", "lake-manifest.json"]


class ConfigError(Exception):
    pass


def glob_to_regex(pattern: str) -> "re.Pattern":
    """Translate a path glob to a regex. `**` crosses directories, `*` and `?` do not."""
    i, out = 0, []
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if pattern[i:i + 3] == "**/":
                out.append("(?:.*/)?")
                i += 3
                continue
            if pattern[i:i + 2] == "**":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def norm(path: str) -> str:
    """Repo-relative POSIX path with no leading ./ and no trailing slash."""
    path = path.replace("\\", "/")
    path = os.path.normpath(path).replace("\\", "/")
    return "" if path == "." else path


@dataclass
class Module:
    name: str
    verifier: str
    root: str = ""
    spec: List[str] = field(default_factory=list)
    impl: List[str] = field(default_factory=list)
    readback: Optional[str] = None
    entry: List[str] = field(default_factory=list)
    comparator: Optional[str] = None
    targets: List[str] = field(default_factory=list)
    theorems: List[str] = field(default_factory=list)
    command: List[str] = field(default_factory=list)
    tier: str = ""
    timeout: int = 600
    fast: bool = True
    args: List[str] = field(default_factory=list)
    separate: bool = False
    setup: List[str] = field(default_factory=list)
    setup_marker: Optional[str] = None

    def under_root(self, rel: str) -> str:
        return norm(os.path.join(self.root, rel)) if self.root else norm(rel)

    def spec_patterns(self) -> List[str]:
        pats = [self.under_root(g) for g in self.spec]
        if self.readback:
            pats.append(self.under_root(self.readback))
        if self.comparator:
            pats.append(self.under_root(self.comparator))
        return pats

    def impl_patterns(self) -> List[str]:
        return [self.under_root(g) for g in self.impl]

    def build_patterns(self) -> List[str]:
        if self.verifier != "lean":
            return []
        return [self.under_root(f) for f in LEAN_BUILD_FILES]


@dataclass
class Config:
    root: str
    modules: List[Module]
    base_ref: Optional[str] = None
    spec_edits: str = "ask"
    eligible_tiers: List[str] = field(default_factory=lambda: ["proved"])
    review_exempt: List[str] = field(default_factory=list)
    protected: List[str] = field(default_factory=list)
    learner_owned: List[str] = field(default_factory=list)
    trusted: List[Dict[str, str]] = field(default_factory=list)
    lean_sandbox: str = "auto"
    fast_timeout: int = 120
    screener: Optional[List[str]] = None
    raw: Dict = field(default_factory=dict)

    # ------------------------------------------------------------ lookup

    def module(self, name: str) -> Module:
        for m in self.modules:
            if m.name == name:
                return m
        raise ConfigError("no module named %r in %s" % (name, CONFIG_NAME))

    def protected_patterns(self) -> List[str]:
        pats = list(DEFAULT_PROTECTED) + [norm(p) for p in self.protected]
        for m in self.modules:
            pats.extend(m.build_patterns())
        return pats

    def classify(self, rel: str) -> Tuple[str, Optional[Module]]:
        """Return (class, module) for a repo-relative path. See the module docstring."""
        rel = norm(rel)
        if _matches(rel, self.learner_owned):
            return "learner", None
        for m in self.modules:
            if _matches(rel, m.spec_patterns()):
                return "spec", m
        for m in self.modules:
            if _matches(rel, m.impl_patterns()):
                return "impl", m
        if _matches(rel, self.protected_patterns()):
            return "protected", None
        if _matches(rel, self.review_exempt):
            return "exempt", None
        return "uncovered", None

    def files(self, module: Module, which: str = "all") -> List[str]:
        """Existing files of a module, repo-relative and sorted. `which`: spec | impl | all."""
        pats: List[str] = []
        if which in ("spec", "all"):
            pats += module.spec_patterns()
        if which in ("impl", "all"):
            pats += module.impl_patterns()
        if which == "all":
            pats += module.build_patterns()
        return self.expand(pats)

    def expand(self, patterns: List[str]) -> List[str]:
        """Existing files matching any of the repo-relative glob patterns."""
        regexes = [glob_to_regex(norm(p)) for p in patterns]
        if not regexes:
            return []
        found = set()
        # Walk only the directories the patterns can reach.
        starts = set()
        for p in patterns:
            head = norm(p).split("*")[0].split("?")[0]
            starts.add(os.path.dirname(head) if not head.endswith("/") else head.rstrip("/"))
        for start in starts:
            top = os.path.join(self.root, start) if start else self.root
            if os.path.isfile(top):
                continue
            for dirpath, dirnames, filenames in os.walk(top):
                dirnames[:] = [d for d in dirnames if d not in (".git", ".lake", "node_modules", STATE_DIR)]
                for fn in filenames:
                    rel = norm(os.path.relpath(os.path.join(dirpath, fn), self.root))
                    if any(r.match(rel) for r in regexes):
                        found.add(rel)
        # A pattern may also name one file exactly.
        for p in patterns:
            if os.path.isfile(os.path.join(self.root, norm(p))):
                found.add(norm(p))
        return sorted(found)

    def abspath(self, rel: str) -> str:
        return os.path.join(self.root, rel)


def _matches(rel: str, patterns: List[str]) -> bool:
    return any(glob_to_regex(norm(p)).match(rel) for p in patterns)


def _str_list(obj, key: str, where: str) -> List[str]:
    value = obj.get(key, [])
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ConfigError("%s: %r must be a list of strings" % (where, key))
    return value


def find_root(start: Optional[str] = None) -> Optional[str]:
    """Directory holding mbp.json: $CLAUDE_PROJECT_DIR, else the nearest ancestor of `start`."""
    env = os.environ.get("MBP_ROOT") or os.environ.get("CLAUDE_PROJECT_DIR")
    if env and os.path.isfile(os.path.join(env, CONFIG_NAME)):
        return os.path.abspath(env)
    cur = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(cur, CONFIG_NAME)):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


def load(root: Optional[str] = None) -> Config:
    root = root or find_root()
    if not root:
        raise ConfigError("no %s found here or in any parent directory" % CONFIG_NAME)
    path = os.path.join(root, CONFIG_NAME)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ConfigError("cannot read %s: %s" % (path, exc))
    if not isinstance(raw, dict):
        raise ConfigError("%s must contain a JSON object" % CONFIG_NAME)

    modules: List[Module] = []
    seen = set()
    for i, m in enumerate(raw.get("modules", [])):
        where = "modules[%d]" % i
        if not isinstance(m, dict) or "name" not in m:
            raise ConfigError("%s: each module needs a name" % where)
        name = m["name"]
        where = "module %r" % name
        if name in seen:
            raise ConfigError("%s: duplicate module name" % where)
        seen.add(name)
        verifier = m.get("verifier")
        if verifier not in VERIFIERS:
            raise ConfigError("%s: verifier must be one of %s" % (where, ", ".join(VERIFIERS)))
        mod = Module(
            name=name,
            verifier=verifier,
            root=norm(m.get("root", "")),
            spec=_str_list(m, "spec", where),
            impl=_str_list(m, "impl", where),
            readback=m.get("readback"),
            entry=_str_list(m, "entry", where),
            comparator=m.get("comparator"),
            targets=_str_list(m, "targets", where),
            theorems=_str_list(m, "theorems", where),
            command=_str_list(m, "command", where),
            tier=m.get("tier") or ("tested" if verifier == "command" else "proved"),
            timeout=int(m.get("timeout", 600)),
            fast=bool(m.get("fast", True)),
            args=_str_list(m, "args", where),
            separate=bool(m.get("separate", False)),
            setup=_str_list(m, "setup", where),
            setup_marker=m.get("setup_marker"),
        )
        if not mod.spec and not mod.impl:
            raise ConfigError("%s: list at least one spec or impl file" % where)
        if verifier == "command" and not mod.command:
            raise ConfigError("%s: a command module needs a command" % where)
        if mod.tier not in ("proved", "tested"):
            raise ConfigError("%s: tier must be proved or tested" % where)
        if verifier == "command" and mod.tier == "proved":
            raise ConfigError("%s: a test command cannot claim the proved tier" % where)
        modules.append(mod)

    spec_edits = raw.get("spec_edits", "ask")
    if spec_edits not in ("ask", "deny"):
        raise ConfigError("spec_edits must be ask or deny")
    lean = raw.get("lean", {}) or {}
    sandbox = lean.get("sandbox", "auto")
    if sandbox not in ("auto", "require", "off"):
        raise ConfigError("lean.sandbox must be auto, require or off")
    screener = raw.get("screener")
    if screener is not None:
        screener = _str_list({"screener": screener.get("command") if isinstance(screener, dict) else screener},
                             "screener", "screener")

    return Config(
        root=os.path.abspath(root),
        modules=modules,
        base_ref=raw.get("base_ref"),
        spec_edits=spec_edits,
        eligible_tiers=_str_list(raw, "eligible_tiers", "config") or ["proved"],
        review_exempt=_str_list(raw, "review_exempt", "config"),
        protected=_str_list(raw, "protected", "config"),
        learner_owned=_str_list(raw, "learner_owned", "config"),
        trusted=[t for t in raw.get("trusted", []) if isinstance(t, dict)],
        lean_sandbox=sandbox,
        fast_timeout=int(raw.get("fast_timeout", 120)),
        screener=screener or None,
        raw=raw,
    )
