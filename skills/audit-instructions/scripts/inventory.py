#!/usr/bin/env python3
"""Inventory instructions. Only --save-baseline writes a snapshot."""

import argparse
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.parse import unquote


SKIP = set("""
.git .hg .svn .cache .venv venv __pycache__ node_modules bower_components
vendor third_party deps dependencies generated build dist target coverage
.next .nuxt .turbo .bundle .gradle .tox .yarn .pnpm-store .terraform
""".split())
PROVIDERS = set("""
.agents .agent .claude .codex .cursor .gemini .github .opencode .windsurf
.clinerules .roo .kilocode .continue .goose .amazonq .kiro .augment
.copilot .codeium .aider .zed .vscode .junie .trae .factory .qwen
""".split())
ENTRY = set("""
agents.md agents.override.md agent.md claude.md claude.local.md gemini.md
qwen.md copilot-instructions.md instructions.md conventions.md .cursorrules
.windsurfrules .clinerules .roorules .goosehints .aiderconventions.md
""".split())
CONFIG = set("""
.mcp.json .aider.conf.yml .aider.model.settings.yml opencode.json
opencode.jsonc .opencode.json .opencode.jsonc .cursorignore .claude.json
.geminiignore .codeiumignore .continuerules.json
""".split())
MARKDOWN = {".md", ".markdown", ".mdx", ".mdc"}


def classify(path):
    parts = path.as_posix().lower().split("/")
    name = parts[-1]
    dirs = parts[:-1]
    suffix = path.suffix.lower()
    provider = any(d in PROVIDERS for d in dirs)
    if name == "memory.md" or (provider and "memory" in dirs):
        return "memory"
    if name in CONFIG or (provider and (".github" not in dirs or
            name.startswith(("copilot", "settings", "mcp"))) and suffix in {
        ".json", ".jsonc", ".toml", ".yaml", ".yml", ".json5"
    }):
        return "settings"
    if (name == "skill.md" or name.endswith((".instructions.md", ".prompt.md", ".agent.md"))
            or suffix == ".mdc" or (provider and any(
                d in {"agents", "rules", "skills", "commands", "prompts", "instructions",
                      "steering", "modes", "workflows", ".clinerules"} for d in dirs
            ) and suffix in MARKDOWN | {".txt", ".rules"})):
        return "conditional"
    if name in ENTRY or (provider and name == "guidelines.md"):
        return "root" if not dirs or (len(dirs) == 1 and provider) else "scoped"
    if suffix in MARKDOWN and (not dirs or provider or any(
        d in {"doc", "docs", "specs", "architecture", "adr", "adrs", "decisions"} for d in dirs
    ) or path.stem.lower() in {"architecture", "design", "contributing", "workflow", "context",
                               "readme", "spec", "coding_standards"}):
        return "reference"
    return None


def candidates(root, memory=False, exclude=()):
    stack = [Path(".")]
    while stack:
        parent = stack.pop()
        with os.scandir(root / parent) as entries:
            for entry in entries:
                name = entry.name
                path = parent / name
                if (name in SKIP or path.as_posix() in {"tmp", "log", "public/assets"}
                        or (name == "worktrees" and parent.name in PROVIDERS)
                        or root / path in exclude):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(path)
                    continue
                kind = "memory" if memory else classify(path)
                if kind:
                    yield path, kind
                elif entry.is_symlink() and (name in PROVIDERS or name in {"skills", "rules", "docs"}
                                             or set(parent.parts) & PROVIDERS):
                    yield path, "conditional"


def git(root, *args, data=None):
    return subprocess.run(["git", "-C", str(root), *args], input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def git_index(root):
    """Find tracked project boundaries before scanning the working tree."""
    try:
        probe = git(root, "rev-parse", "--is-inside-work-tree")
    except FileNotFoundError:
        return None, set()
    if probe.stdout.strip() != b"true":
        return None, set()
    result = git(root, "ls-files", "-z", "--stage", "--", ".")
    if result.returncode:
        raise ValueError("cannot determine Git project boundaries")
    tracked, submodules = set(), set()
    for record in result.stdout.split(b"\0"):
        if record:
            header, name = record.split(b"\t", 1)
            path = Path(os.fsdecode(name))
            tracked.add(path)
            if header.startswith(b"160000 "):
                submodules.add(root / path)
    return tracked, submodules


def git_states(root, paths, tracked):
    """Classify only candidates, including files hidden by directory ignores."""
    if tracked is None:
        return {}
    ignored = git(root, "check-ignore", "-z", "--stdin",
                  data=b"".join(os.fsencode(p) + b"\0" for p in paths))
    if ignored.returncode not in (0, 1):
        raise ValueError("cannot determine Git tracking status")
    ignored_paths = {Path(os.fsdecode(p)) for p in ignored.stdout.split(b"\0") if p}
    return {p: "tracked" if p in tracked else "ignored" if p in ignored_paths else "untracked"
            for p in paths}


def local_target(root, path, submodules):
    """Expand one component at a time; reject an escape before inspecting its target."""
    pending = deque(path.parts)
    current = root
    hops = 0
    while pending:
        part = pending.popleft()
        if part == "..":
            if current == root:
                return None, "escaping"
            current = current.parent
            continue
        current /= part
        if current in submodules:
            return None, "submodule"
        try:
            mode = current.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            return None, "broken"
        if stat.S_ISLNK(mode):
            hops += 1
            if hops > 40:
                return None, "loop"
            target = Path(os.readlink(current))
            current = current.parent
            if target.is_absolute():
                if not target.is_relative_to(root):
                    return None, "escaping"
                target = target.relative_to(root)
                current = root
            pending.extendleft(reversed(target.parts))
        elif pending and not stat.S_ISDIR(mode):
            return None, "broken"
    return current, None


LINK = re.compile(r"""(?:\[[^\]\n]*\]\(\s*|^\s{0,3}\[[^\]]+\]:\s*)
                      (?:<([^>]+)>|((?:\\.|[^\s()\\]|\([^()]*\))+))""", re.X)


def inspect_text(root, path, text, issues, paragraphs, submodules):
    fence = None
    block = []

    def flush():
        normalized = " ".join(" ".join(block).split())
        block.clear()
        if len(normalized) >= 120 and len(normalized.split()) >= 16:
            digest = hashlib.sha256(normalized.encode()).hexdigest()
            paragraphs[digest].add(str(path))

    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if line.strip().rstrip(fence[0]) == "" and len(line.strip()) >= len(fence):
                fence = None
            continue
        if marker:
            flush()
            fence = marker[1]
            continue
        if not line.strip() or line.startswith(("#", "    ", "\t")):
            flush()
            continue
        block.append(line)
        for match in LINK.finditer(re.sub(r"(`+).*?\1", "", line)):
            href = match[1] or match[2]
            if re.match(r"^(?:[a-zA-Z][\w+.-]*:|//|~|\$|\{)", href):
                continue
            value = unquote(re.split(r"[?#]", href, 1)[0].replace("\\ ", " "))
            if not value or "\0" in value:
                continue
            dest = Path(value.lstrip("/")) if value.startswith("/") else path.parent / value
            _, error = local_target(root, dest, submodules)
            if error == "broken":
                issues.append({"type": "stale-link", "path": str(path), "line": number})
    flush()


def inventory(root, memories):
    files, issues, links = [], [], []
    paragraphs = defaultdict(set)
    hashes = defaultdict(list)
    totals = Counter()
    tracked, submodules = git_index(root)
    memories = [m for m in memories if not any(m.is_relative_to(s) for s in submodules)]
    exclude = submodules.union(memories)
    for base in [root, *memories]:
        external = base != root
        paths = dict(candidates(base, external, exclude))
        states = {} if external else git_states(base, paths, tracked)
        groups = defaultdict(list)
        for path, kind in sorted(paths.items()):
            state = states.get(path, "external" if external else "filesystem")
            if state == "ignored" and kind == "reference" and not set(path.parts) & PROVIDERS:
                continue
            name = str(base / path if external else path)
            target, error = local_target(base, path, submodules)
            if error == "submodule":
                continue
            if error:
                issues.append({"type": error + "-symlink", "path": name})
                continue
            canonical = str(target if external else target.relative_to(base))
            if target.is_dir():
                links.append({"path": name, "target": canonical})
                continue
            if not target.is_file():
                issues.append({"type": "not-regular", "path": name})
                continue
            # A symlink can reach a memory store omitted from the directory walk.
            if classify(target.relative_to(base)) == "memory" or any(
                    target.is_relative_to(m) for m in memories):
                kind = "memory"
            groups[target].append({"path": name, "kind": kind, "state": state})

        for target, entries in sorted(groups.items()):
            canonical = str(target if external else target.relative_to(base))
            priority = ("memory", "root", "scoped", "conditional", "settings", "reference")
            entries.sort(key=lambda e: (priority.index(e["kind"]), e["path"] != canonical))
            info = target.stat()
            item = {**entries[0], "bytes": info.st_size, "aliases": entries[1:]}
            if canonical != item["path"]:
                item["target"] = canonical
            files.append(item)
            totals[item["kind"]] += info.st_size
            kinds = {e["kind"] for e in entries}
            if "memory" in kinds:
                item["mtime_ns"] = info.st_mtime_ns
                continue
            data = target.read_bytes()
            item["sha256"] = hashlib.sha256(data).hexdigest()
            if "settings" in kinds or not data.strip():
                continue
            hashes[item["sha256"]].append(item["path"])
            if kinds & {"root", "scoped", "conditional"}:
                inspect_text(base, Path(item["path"]), data.decode("utf-8", "replace"),
                             issues, paragraphs, submodules)

    duplicates = [sorted(names) for names in hashes.values() if len(names) > 1]
    for names in sorted(duplicates):
        issues.append({"type": "exact-duplicate", "paths": names})
    digests = {f["path"]: f.get("sha256") for f in files}
    repeats = Counter(tuple(sorted(names)) for names in paragraphs.values()
                      if len({digests[n] for n in names}) > 1)
    return {
        "version": 1, "files": files, "directory_links": links,
        "memory_dirs": [str(m) for m in memories],
        "skipped_submodules": sorted(str(s.relative_to(root)) for s in submodules),
        "bytes": sum(totals.values()), "bytes_by_kind": dict(totals),
        "issues": issues, "paragraph_duplicates": [
            {"paths": list(names), "count": count} for names, count in sorted(repeats.items())
        ],
    }


def baseline_dir(root):
    """Linked worktrees share a Git common directory; independent clones do not."""
    identity = root
    try:
        result = git(root, "rev-parse", "--git-common-dir", "--show-prefix")
    except FileNotFoundError:
        result = None
    if result and result.returncode == 0:
        common, prefix = os.fsdecode(result.stdout).splitlines()
        if not prefix:
            identity = (root / common).resolve()
    name = identity.parent.name if identity.name == ".git" else identity.name
    slug = re.sub(r"[^a-zA-Z0-9_.-]+", "-", name).strip(".-")[:64] or "repo"
    key = hashlib.sha256(os.fsencode(identity)).hexdigest()[:12]
    state = Path(os.environ.get("XDG_STATE_HOME", ""))
    if not state.is_absolute():
        state = Path.home() / ".local" / "state"
    return state / "audit-instructions" / f"{slug}-{key}"


def save_baseline(directory, report):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    path = directory / f"inventory-{stamp}.json"
    # Publish only complete snapshots. An interrupted save must not hide the last good one.
    with tempfile.NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8") as tmp:
        json.dump(report, tmp, indent=2, sort_keys=True)
        tmp.write("\n")
        tmp.flush()
        os.link(tmp.name, path)
    return path


def latest_baseline(directory):
    if directory.exists():
        snapshots = (p for p in directory.iterdir()
                     if re.fullmatch(r"inventory-\d{8}T\d{6}\.\d{6}Z\.json", p.name)
                     and not p.is_symlink() and p.is_file())
        latest = max(snapshots, default=None)
        if latest:
            return latest
    raise ValueError(f"no baseline in {directory}; use --save-baseline to create one")


def drift(report, baseline):
    old = json.loads(baseline.read_bytes())
    if not isinstance(old, dict) or old.get("version") != report["version"]:
        raise ValueError("unsupported baseline")
    old.pop("drift", None)
    old.setdefault("skipped_submodules", [])
    if old.keys() != report.keys() or not isinstance(old["files"], list):
        raise ValueError("incomplete baseline")
    before, after = ({f["path"]: f for f in r["files"]} for r in (old, report))
    changes = []
    for name in sorted(before.keys() | after.keys()):
        if before.get(name) != after.get(name):
            action = "added" if name not in before else "removed" if name not in after else "changed"
            changes.append({"type": action, "path": name})
    if old != report and not changes:
        changes.append({"type": "inventory-changed"})
    return changes


def human(report):
    print(f'{len(report["files"])} files, {report["bytes"]} bytes (aliases counted once)')
    print("Extra memory: " + (", ".join(report["memory_dirs"]) or "not inspected"))
    for path in report["skipped_submodules"]:
        print(f"skipped submodule: {path}")
    for kind, size in sorted(report["bytes_by_kind"].items()):
        print(f"{kind} ({size} bytes)")
        for f in report["files"]:
            if f["kind"] != kind:
                continue
            names = ", ".join(f'{e["path"]} [{e["state"]}]' for e in [f, *f["aliases"]])
            print(f'  {f["bytes"]:>7}  {names}')
    for link in report["directory_links"]:
        print(f'directory alias: {link["path"]} -> {link["target"]}')
    for signal in report["paragraph_duplicates"]:
        print(f'shared paragraphs ({signal["count"]}): {", ".join(signal["paths"])}')
    for section in ("issues", "drift"):
        for issue in report.get(section, []):
            location = issue.get("path", ", ".join(issue.get("paths", [])))
            if "line" in issue:
                location += f':{issue["line"]}'
            print(f'{section}: {issue["type"]} {location}'.rstrip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=Path("."))
    parser.add_argument("--check", action="store_true", help="check against the latest snapshot or --baseline FILE")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--baseline", type=Path, help="compare with a specific prior inventory")
    mode.add_argument("--save-baseline", action="store_true", help="save a private dated snapshot for this repository")
    parser.add_argument("--json", action="store_true", help="emit deterministic JSON")
    parser.add_argument("--memory", type=Path, action="append", default=[],
                        help="extra memory directory (repeatable; metadata only)")
    args = parser.parse_args()
    if args.save_baseline and args.check:
        parser.error("--check is read-only; run --save-baseline separately")
    try:
        root = args.repo.resolve(strict=True)
        memories = sorted({m.resolve(strict=True) for m in args.memory})
        if not all(d.is_dir() for d in [root, *memories]):
            raise ValueError("repo and memory paths must be directories")
        if any(root.is_relative_to(m) for m in memories):
            raise ValueError("memory directory cannot contain the repository")
        report = inventory(root, memories)
        baseline = args.baseline
        if args.save_baseline or (args.check and not baseline):
            directory = baseline_dir(root)
            if directory.is_symlink() or any(directory.resolve().is_relative_to(d) for d in [root, *memories]):
                raise ValueError(f"baseline directory must be outside the repo and memory stores: {directory}")
            if args.save_baseline:
                print(f"Saved baseline: {save_baseline(directory, report)}", file=sys.stderr)
            else:
                baseline = latest_baseline(directory)
        if baseline:
            print(f"Comparing with: {baseline}", file=sys.stderr)
            report["drift"] = drift(report, baseline)
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            human(report)
        return int(args.check and bool(report["issues"] or report.get("drift")))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f"inventory: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
