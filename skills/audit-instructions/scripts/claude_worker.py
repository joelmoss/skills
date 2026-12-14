"""Run one restricted Claude trial and audit its JSONL event stream."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


TOOLS = ("Read", "Glob", "Grep", "Write")
ROOT = Path.cwd().resolve()


def relative(value):
    if not isinstance(value, str) or not value or value.startswith("~"):
        raise ValueError("invalid file path")
    path = Path(value)
    if any(p.casefold() in ("..", ".git") for p in path.parts):
        raise ValueError("path traversal or git access")
    resolved = path.resolve().relative_to(ROOT)
    if any(p.casefold() == ".git" for p in resolved.parts):
        raise ValueError("link into git metadata")
    return resolved.as_posix()


def check_glob(pattern):
    # Grep's regex is data; only its glob filter is a filesystem pattern.
    # Check alternatives too, including negated filters.
    if not isinstance(pattern, str) or not pattern or "\\" in pattern:
        raise ValueError("invalid glob")
    if pattern in {"!.git", "!.git/**", "!**/.git/**"}:
        return
    if ".." in pattern or re.search(r"\.git(?:$|[/,}|)])", pattern, re.I):
        raise ValueError("unsafe glob")
    if re.search(r"(?:^|[,{|()])!*(?:/|~|[A-Za-z]:)", pattern):
        raise ValueError("absolute glob")
    prefix = re.split(r"[*?\[{},!()|]", pattern)[0]
    if prefix:
        relative(prefix)


def audit(raw, model, targets, timed_out):
    report = dict(model=model, session="", reads=[], searches=[], writes=[],
                  timed_out=timed_out, transcript=raw)
    pending = {}
    finished = False
    lines = raw.split("\n")
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if timed_out and index == len(lines) - 1:
                break  # killed mid-event; retain the fragment in transcript
            raise
        if finished:
            raise ValueError("events after result")
        if not report["session"]:
            if (event["type"] != "system" or event["subtype"] != "init"
                    or event["model"] != model or sorted(event["tools"]) != sorted(TOOLS)
                    or event["skills"] != [] or event["mcp_servers"] != []
                    or event["plugins"] != [] or event.get("slash_commands")
                    or event.get("additional_directories")
                    or event.get("permissionMode") != "dontAsk"
                    or Path(event["cwd"]).resolve() != ROOT):
                raise ValueError("unexpected Claude model, tools, context or permissions")
            report["session"] = event["session_id"]
            if not isinstance(report["session"], str) or not report["session"]:
                raise ValueError("missing session")
            continue
        if (event.get("session_id", report["session"]) != report["session"]
                or event.get("parent_tool_use_id") or event.get("subtype") == "init"):
            raise ValueError("unexpected Claude session")
        if event["type"] == "result":
            if (event["subtype"] != "success" or event["is_error"]
                    or set(event.get("modelUsage", {})) - {model}):
                raise ValueError("Claude failed or switched model")
            finished = True
        message = event.get("message", {})
        if message.get("model", model) != model:
            raise ValueError("assistant model mismatch")
        for block in message.get("content", []):
            if not isinstance(block, dict):
                continue
            kind = block["type"]
            if kind == "tool_use":
                name, args, key = block["name"], block["input"], block["id"]
                if name not in TOOLS or key in pending:
                    raise ValueError("unexpected tool call")
                if name in ("Read", "Write"):
                    path = relative(args["file_path"])
                    if name == "Write" and path not in targets:
                        raise ValueError("write outside targets")
                else:
                    path = relative(args.get("path", "."))
                    if name == "Glob":
                        check_glob(args["pattern"])
                    if "glob" in args:
                        check_glob(args["glob"])
                pending[key] = name, args, path
            elif kind == "tool_result":
                name, args, path = pending.pop(block["tool_use_id"])
                if block.get("is_error"):
                    continue
                meta = event.get("tool_use_result")
                meta = meta if isinstance(meta, dict) else {}
                if name in ("Read", "Write"):
                    actual = meta.get("filePath") or (meta.get("file") or {}).get("filePath")
                    if actual and relative(actual) != path:
                        raise ValueError("unexpected file result")
                    report["reads" if name == "Read" else "writes"].append(path)
                else:
                    filenames = meta.get("filenames", [])
                    content = block["content"]
                    if (not filenames and isinstance(content, str)
                            and (name == "Glob" or args.get("output_mode", "files_with_matches")
                                 == "files_with_matches")):
                        # Older streams may have only the model-visible file list.
                        filenames = [s for s in content.splitlines() if s and not s.startswith(
                            ("Found ", "No files found", "No matches found", "(Results truncated"))]
                    hits = [relative(f) for f in filenames]
                    report["searches"].append(dict(tool=name, args=args, hits=hits,
                                                   exposure=content))
            elif "tool" in kind:
                raise ValueError("unsupported tool event")
    if not timed_out and (not finished or pending):
        raise ValueError("incomplete Claude transcript")
    report["pending_writes"] = [path for name, _, path in pending.values() if name == "Write"]
    return report


def main():
    _, model = sys.argv
    req = json.load(sys.stdin)
    if (not model.strip() or type(req["timeout"]) is not int or req["timeout"] <= 0
            or not isinstance(req["targets"], list)
            or not all(isinstance(req[k], str) and req[k].strip() for k in ("system", "task"))):
        raise ValueError("invalid worker request")
    targets = set()
    for target in req["targets"]:
        path = relative(target)
        if (Path(target).is_absolute() or path != Path(target).as_posix() or path == "."
                or re.search(r"[\s,*?()\[\]{}!\\|]", path)):
            raise ValueError("target must be a literal relative permission path")
        targets.add(path)
    allowed = ["Read", "Glob", "Grep"] + [f"Write(/{t})" for t in sorted(targets)]
    # Safe mode can still register bundled plugins. Disable those explicitly
    # and reject any remaining plugins in the init event.
    bundled = ("agents-md", "telemetry", "privacy", "plugin-authoring", "verbs")
    settings = {"enabledPlugins": {f"cc-plugin-{p}@builtin": False for p in bundled}}
    cmd = ["claude", "-p", "--safe-mode", "--restricted", "--setting-sources", "",
           "--settings", json.dumps(settings), "--disable-slash-commands",
           "--no-session-persistence", "--strict-mcp-config", "--no-chrome",
           "--system-prompt", req["system"], "--tools", ",".join(TOOLS),
           "--allowedTools", *allowed, "--permission-mode", "dontAsk", "--model", model,
           "--output-format", "stream-json", "--verbose"]
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_FILE_MENTIONS="1",
               CLAUDE_CODE_NO_MODEL_FALLBACK="1", CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK="1")
    try:
        result = subprocess.run(cmd, input=req["task"].encode(), env=env,
                                stdout=subprocess.PIPE, timeout=req["timeout"])
    except subprocess.TimeoutExpired as exc:
        return audit((exc.stdout or b"").decode(errors="replace"), model, targets, True)
    if result.returncode:
        raise RuntimeError(f"Claude exited {result.returncode}")
    return audit(result.stdout.decode(), model, targets, False)


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except Exception as exc:
        sys.exit(f"claude_worker: {exc}")
