"""One task per study. Adapted from the Codaset paired replay and blind grader."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import statistics
import subprocess
import tarfile
import tempfile

import sandbox


def require(ok, message):
    if not ok:
        raise ValueError(message)


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True, indent=2, allow_nan=False)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def files(root):
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.is_dir():
            yield p.relative_to(root).as_posix(), p


def manifest(root):
    result = {}
    for name, p in files(root):
        if p.is_symlink():
            p.resolve().relative_to(root)
            result[name] = ["link", os.readlink(p)]
        else:
            require(p.is_file(), f"unexpected file {name}")
            result[name] = [p.stat().st_mode & 0o111, sha(p.read_bytes())]
    return result


def git(*args):
    return subprocess.check_output(["git", *args]).decode().strip()


def revision(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")


def safe(name):
    p = Path(name)
    require(p.parts and not p.is_absolute() and p.as_posix() == name
            and not {"..", ".git"}.intersection(p.parts), f"unsafe path: {name}")
    return p


def entry(plan, label):
    return safe(plan["conditions"][label].get("root", plan["root"]))


def export(ref, root):
    # No working-tree changes, ignored credentials, remotes or Git history.
    root.mkdir()
    with tempfile.TemporaryFile() as f:
        subprocess.run(["git", "archive", ref], stdout=f, check=True)
        f.seek(0)
        with tarfile.open(fileobj=f) as archive:
            for item in archive:
                p = root / safe(item.name)
                p.parent.resolve().relative_to(root)
                if item.isdir():
                    p.mkdir(exist_ok=True)
                elif item.issym():
                    require(not Path(item.linkname).is_absolute(), item.name)
                    p.symlink_to(item.linkname)
                else:
                    require(item.isfile(), item.name)
                    with p.open("xb") as dest:
                        shutil.copyfileobj(archive.extractfile(item), dest)
                    p.chmod(0o755 if item.mode & 0o111 else 0o644)
    manifest(root)


def binary(points, count):
    require(isinstance(points, list) and len(points) == count and
            all(type(x) is int and x in (0, 1) for x in points), "invalid scores")
    return points


def probe(d, plan, tag, submission=None):
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        repo = Path(tmp) / "repo"
        shutil.copytree(d / "reference", repo, symlinks=True)
        if submission:
            for name in plan["targets"]:
                (repo / name).unlink()
                if (submission / name).is_file():
                    shutil.copy(submission / name, repo / name)
        request = {"checks": plan["checks"], "timeout": plan["timeout"]}
        result = sandbox.call(plan, "probe", request, repo, d / f"{tag}.probe.json")
        return binary(result["points"], len(plan["checks"]))


def validate_guidance(tree, docs, plain):
    for name in docs:
        path = safe(name)
        allowed = path.suffix.lower() in {".md", ".mdc", ".rst"} or (
            name in plain and (path.suffix.lower() == ".txt" or
                               path.name in {".cursorrules", ".windsurfrules", ".clinerules"}))
        require(allowed, f"unsupported guidance: {name}")
        p = tree / path
        require(p.parent.resolve() == p.parent, f"linked parent: {name}")
        if p.is_symlink():
            target = p.resolve(strict=True).relative_to(tree).as_posix()
            require(target in docs, f"undeclared guidance target: {target}")
        if p.exists():
            require(p.is_file() and not p.stat().st_mode & 0o111 and
                    "\x00" not in p.read_text(encoding="utf-8"), f"expected text: {name}")
    for name, p in files(tree):
        if name not in docs and p.is_symlink():
            require(p.resolve().relative_to(tree).as_posix() not in docs,
                    f"undeclared alias of guidance: {name}")


def seal(path, receipt):
    digest = sha(path.read_bytes())
    save(receipt, digest)
    print(path.name, "SHA256:", digest)


def verified(path, digest):
    data = path.read_bytes()
    require(sha(data) == digest, f"changed {path.name}")
    return json.loads(data)


def prepare(d, source, receipts):
    root = Path(git("rev-parse", "--show-toplevel")).resolve()
    require(root == Path.cwd(), "run prepare from the repository root")
    require(not d.is_relative_to(root), "study must be outside the repository")
    plan = load(source)
    plan["base"] = revision(plan["base"])
    plan.setdefault("timeout", 300)
    plan.setdefault("threshold", 2)
    plan.setdefault("root", "AGENTS.md")
    plan.setdefault("withhold", [])
    plan.setdefault("exclude", [])
    require(plan["checks"] and plan["rubric"] and plan["targets"] and plan["task"].strip(),
            "supply task, targets, checks and rubric")
    require(plan["threshold"] > 0 and plan["timeout"] > 0, "use positive limits")
    require(set(plan["conditions"]) == {"minimal", "existing", "proposed"},
            "expected minimal, existing and proposed")
    require(plan["conditions"]["minimal"].keys() == {"text"}, "minimal needs text only")
    for key in ("existing", "proposed"):
        c = plan["conditions"][key]
        c["ref"] = revision(c["ref"])
    for cmd in ("worker", "judge", "probe"):
        require(isinstance(plan[cmd], list) and plan[cmd], f"missing argv: {cmd}")
    sandbox.configure(plan)
    plan["inputs"] = {str(Path(p).resolve()): sha(Path(p).read_bytes())
                      for p in plan.get("inputs", []) + [__file__, sandbox.__file__]}
    d.mkdir(mode=0o700, parents=True)
    reference = d / "reference"
    export(plan["base"], reference)
    for name in plan["exclude"]:
        (reference / safe(name)).unlink()
    hidden = set(plan["targets"] + plan["withhold"])
    docs = set(plan["guidance"])
    require(all(str(entry(plan, k)) in docs for k in plan["conditions"]) and not docs & hidden,
            "invalid guidance/target overlap")
    require(not set(plan["exclude"]) & docs, "excluded files cannot be guidance")
    for name in hidden:
        p = reference / safe(name)
        require(p.is_file() and p.resolve() == p, f"missing or linked target: {name}")
    plain = set(plan.get("plain_text_rules", []))
    require(plain <= docs, "plain_text_rules must be listed in guidance")
    validate_guidance(reference, docs, plain)
    seen = set()
    for label, c in plan["conditions"].items():
        tree = d / label
        shutil.copytree(reference, tree, symlinks=True)
        for name in hidden | docs:
            require((tree / name).parent.resolve() == (tree / name).parent,
                    f"linked parent: {name}")
            (tree / name).unlink(missing_ok=True)
        if label == "minimal":
            root_file = tree / entry(plan, label)
            root_file.parent.mkdir(exist_ok=True, parents=True)
            root_file.write_text(c["text"], encoding="utf-8")
        else:
            with tempfile.TemporaryDirectory(dir=d) as tmp:
                src = Path(tmp) / "docs"
                export(c["ref"], src)
                validate_guidance(src, docs, plain)
                for name in docs:
                    p = src / name
                    if not p.exists() and not p.is_symlink():
                        continue
                    target = tree / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(p, target, follow_symlinks=False)
                    seen.add(name)
        validate_guidance(tree, docs, plain)
        (tree / entry(plan, label)).read_text(encoding="utf-8")
    require(not (docs - seen), f"unmatched guidance: {docs - seen}")
    hashes = {label: manifest(d / label) for label in [*plan["conditions"], "reference"]}
    code = [{k: v for k, v in hashes[label].items() if k not in docs}
            for label in plan["conditions"]]
    require(code[0] == code[1] == code[2], "non-guidance trees differ")
    require(all(probe(d, plan, "reference")), "reference failed: inspect probes")
    rng = secrets.SystemRandom()
    order = [label for _ in range(3) for label in rng.sample(sorted(plan["conditions"]), 3)]
    key = {secrets.token_hex(8): label for label in order}
    save(d / "key.json", list(key.items()))
    save(d / "registration.json", {"plan": plan, "trees": hashes,
                                   "key": sha((d / "key.json").read_bytes())})
    seal(d / "registration.json", receipts / "registration.sha256")


def reported_writes(result, targets):
    pending = set(result.get("pending_writes", []))
    require(not pending or result["timed_out"] is True, "pending write without timeout")
    reported = set(result["writes"]) | pending
    require(reported <= set(targets), "unexpected write")
    return reported


def blind_diff(diff, repo, tag):
    # Only these identifiers are known to belong to this trial. Other matches
    # may be program literals, so give the reviewer line numbers instead.
    text = diff.replace(str(repo), "[repo]").replace(tag, "[id]")
    possible = re.compile(r"\.mdc?\b|/Users/|/private/|/home/|\bADR\b", re.I)
    review = [n for n, line in enumerate(text.splitlines(), 1) if possible.search(line)]
    return text, review


def run(d, plan, trees, key, receipts):
    sessions = set()
    for tag, label in key.items():
        out = d / tag
        out.mkdir()
        repo = out / "repo"
        shutil.copytree(d / label, repo, symlinks=True)
        system = "Repository instructions:\n" + (repo / entry(plan, label)).read_text()
        request = dict(system=system, task=plan["task"], targets=plan["targets"],
                       timeout=plan["timeout"])
        save(out / "request.json", request)
        result = sandbox.call(plan, "worker", request, repo, out / "worker.json")
        require(result["session"] and result["session"] not in sessions, "reused session")
        sessions.add(result["session"])
        require(result["model"] == plan["worker_model"] and result["transcript"],
                "wrong model or missing trace")
        for path in result["reads"] + result["writes"]:
            (repo / safe(path)).resolve().relative_to(repo)
        reported = reported_writes(result, plan["targets"])
        current = manifest(repo)
        save(out / "submission.json", current)
        patch = []
        for name in plan["targets"]:
            if name not in current:
                continue
            require(name in reported and current.pop(name)[0] != "link",
                    f"unreported or linked submission: {name}")
            text = (repo / name).read_text()
            patch.extend(difflib.unified_diff([], text.splitlines(True), "/dev/null", name))
        require(current == trees[label], "unexpected tree change")
        trace = {k: result[k] for k in ("session", "reads", "writes", "searches", "timed_out")}
        trace["pending_writes"] = result.get("pending_writes", [])
        diff, trace["review_lines"] = blind_diff("".join(patch), repo, tag)
        save(out / "trace.json", trace)
        (out / "blind.diff").write_text(diff)
    save(receipts / "submissions.json", {
        tag: sha((d / tag / "submission.json").read_bytes()) for tag in key})
    print("Inspect traces and blind.diff files for leaks before grade.")


def grade(d, plan, key, receipts):
    submissions = load(receipts / "submissions.json")
    require(len(key) == 9 and key.keys() == submissions.keys(), "incomplete study")
    runs = [d / tag for tag in sorted(key)]
    for p in runs:
        expected = verified(p / "submission.json", submissions[p.name])
        require(manifest(p / "repo") == expected, "changed submission")
        require((p / "blind.diff").resolve() == p / "blind.diff", "linked diff")
    request = dict(submissions={p.name: (p / "blind.diff").read_text() for p in runs},
                   rubric=plan["rubric"], timeout=plan["timeout"])
    save(d / "judge-input.json", request)
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        response = sandbox.call(plan, "judge", request, tmp, d / "judge.json")
    ratings = response["ratings"]
    require(response["model"] == plan["judge_model"] and response["transcript"]
            and ratings.keys() == request["submissions"].keys(), "invalid judgment")
    scores = {}
    for p in runs:
        rating = ratings[p.name]
        points = binary(rating["points"], len(plan["rubric"]))
        require(rating["why"].strip(), "missing reason")
        auto = probe(d, plan, p.name, p / "repo")
        scores[p.name] = dict(total=sum(points + auto), auto=auto, judge=points)
    save(d / "scores.json", scores)
    seal(d / "scores.json", receipts / "scores.sha256")


def report(plan, scores, key):
    require(len(key) == len(scores) == 9 and {k for k, _ in key} == set(scores), "bad key")
    medians = {}
    for label in ("minimal", "existing", "proposed"):
        group = [scores[k] for k, v in key if v == label]
        require(len(group) == 3, "unbalanced study")
        totals = [s["total"] for s in group]
        medians[label] = statistics.median(totals)
        print(label, totals, "median", medians[label], "automated passes",
              sum(sum(s["auto"]) for s in group), "/", 3 * len(plan["checks"]))
        for name, results in zip(plan["checks"], zip(*(s["auto"] for s in group))):
            if sum(results) <= 1:
                print("  recurring miss:", name)
    for other in ("minimal", "existing"):
        delta = medians["proposed"] - medians[other]
        verdict = "inconclusive" if abs(delta) < plan["threshold"] else (
            "win" if delta > 0 else "loss")
        print("proposed vs", other, delta, verdict)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "run", "grade", "report"))
    parser.add_argument("study", type=Path)
    parser.add_argument("--plan", type=Path, help="required for prepare only")
    parser.add_argument("--receipts", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    d = args.study.resolve()
    receipts = args.receipts.resolve()
    try:
        require(not receipts.is_relative_to(d) and not d.is_relative_to(receipts),
                "use a separate receipts directory")
        if args.phase == "prepare":
            require(args.plan, "supply --plan FILE")
            require(not receipts.is_relative_to(Path.cwd()), "keep receipts outside the repo")
            receipts.mkdir(mode=0o700, parents=True)
            prepare(d, args.plan, receipts)
        else:
            registration = verified(d / "registration.json", load(receipts / "registration.sha256"))
            plan, trees = registration["plan"], registration["trees"]
            if args.phase == "report":
                scores = verified(d / "scores.json", load(receipts / "scores.sha256"))
            key = verified(d / "key.json", registration["key"])
            if args.phase != "report":
                for p, digest in plan["inputs"].items():
                    require(sha(Path(p).read_bytes()) == digest, f"changed input: {p}")
                for label, tree in trees.items():
                    require(manifest(d / label) == tree, f"changed tree: {label}")
            if args.phase == "run":
                run(d, plan, trees, dict(key), receipts)
            elif args.phase == "grade":
                grade(d, plan, dict(key), receipts)
            else:
                report(plan, scores, key)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        parser.error(str(error))
