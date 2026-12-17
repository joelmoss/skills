#!/bin/zsh
# Runs the command-line reviewers that belong to another agent, in parallel, and waits for them:
#   codex review                       -> <out>/codex.md
#   claude -p "/code-review <level> …" -> <out>/claude.md (its final answer), claude.jsonl (its log)
#
# The agent running this script does its own review inline instead of calling itself, so the
# reviewers started depend on where it runs (written to <out>/host):
#   Claude Code (CLAUDECODE set)               -> codex only
#   Codex (CODEX_THREAD_ID or CODEX_SANDBOX)   -> claude only
#   anything else (OpenCode, a terminal, …)    -> both
# REVIEW_HOST=claude|codex|other overrides the detection.
#
# Each reviewer's exit code goes to <out>/<name>.exit. Exits 0 once every one started has finished,
# whatever they returned, and writes <out>/done: read the .exit files and the outputs.
#
# Usage: cli-reviews.sh <base-sha> <branch> <level> <out-dir>, run from the repository under review.
set -u
if (( $# != 4 )); then
  print -u2 "usage: cli-reviews.sh <base-sha> <branch> <level> <out-dir>"
  exit 2
fi
base=$1 branch=$2 level=$3 out=$4
mkdir -p "$out"

host=${REVIEW_HOST:-}
if [[ -z $host ]]; then
  if [[ -n ${CLAUDECODE:-} ]]; then host=claude
  elif [[ -n ${CODEX_THREAD_ID:-}${CODEX_SANDBOX:-} ]]; then host=codex
  else host=other
  fi
fi
print $host > "$out/host"

run_codex() {
  if ! command -v codex >/dev/null; then
    print "codex is not installed" > "$out/codex.md"; print 127 > "$out/codex.exit"; return
  fi
  # `codex review --base` takes a branch name: a throwaway branch points at the base.
  git branch -f review-all-base "$base" >/dev/null
  codex review --base review-all-base > "$out/codex.md" 2>&1
  print $? > "$out/codex.exit"
  git branch -D review-all-base >/dev/null 2>&1
}

run_claude() {
  if ! command -v claude >/dev/null; then
    print "claude is not installed" > "$out/claude.md"; print 127 > "$out/claude.exit"; return
  fi
  # Claude Code won't start inside another Claude Code session while CLAUDECODE is set; this
  # script only starts it from elsewhere, but unset it anyway. Read-only tools: the review never
  # edits. stream-json waits for every turn, including the subagents the review runs, and its
  # `result` event carries the final answer.
  env -u CLAUDECODE claude -p "/code-review $level $branch" \
    --allowedTools Skill Read Grep Glob Agent "Bash(git:*)" \
    --output-format stream-json --verbose > "$out/claude.jsonl" 2>&1
  local code=$?
  python3 -I - "$out/claude.jsonl" > "$out/claude.md" <<'EOF'
import json, sys
result = None
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if event.get("type") == "result":
        result = event.get("result") or event.get("error") or json.dumps(event)
print(result if result is not None else "No result: see claude.jsonl")
EOF
  print $code > "$out/claude.exit"
}

rm -f "$out/done"
[[ $host != codex ]] && run_codex &
[[ $host != claude ]] && run_claude &
wait
# For an agent that started this detached and can't be told when it ends: one blocking
# `until [[ -f <out>/done ]]; do sleep 15; done` waits for it.
touch "$out/done"
exit 0
