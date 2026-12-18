#!/bin/zsh
# Runs the command-line reviewers that belong to another agent, in parallel, and waits for them:
#   codex review                       -> <out>/codex.md
#   claude -p "/code-review <level> <base>..<head>" -> <out>/claude.md and claude.jsonl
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
# Run from the repository under review with a fresh output directory for each run.
set -u
if (( $# != 4 )); then
  print -u2 "usage: cli-reviews.sh <base-sha> <head-sha> <level> <out-dir>"
  exit 2
fi
base=$1 head=$2 level=$3 out=${4:A}
mkdir -p "$out" || exit 1
snapshot="$out/checkout"
repo=$PWD
cleanup() {
  if (( owns_snapshot )); then
    cd "$repo" && git worktree remove "$snapshot" ||
      print -u2 "Could not remove review checkout: $snapshot"
  fi
  touch "$out/done"
}
owns_snapshot=0
trap cleanup EXIT

# Refuse moving refs. A detached checkout also pins file reads outside the diff.
for sha in "$base" "$head"; do
  resolved=$(git rev-parse --verify --end-of-options "$sha^{commit}") || exit 2
  if [[ $resolved != "$sha" ]]; then
    print -u2 "Expected a full commit SHA: $sha"
    exit 2
  fi
done
rules=$(<"${0:A:h:h}/bug-review.md") || exit 1
brief="Review only the committed changes from $base to $head. Run git diff $base $head --.
Use this detached checkout for context. Read the old code with git show $base:<path>.

$rules"
git worktree add --quiet --detach "$snapshot" "$head" || exit 1
owns_snapshot=1
cd "$snapshot" || exit 1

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
  # A custom review prompt specifies both commits instead of a moving --base branch.
  codex review "$brief" > "$out/codex.md" 2>&1
  print $? > "$out/codex.exit"
}

run_claude() {
  if ! command -v claude >/dev/null; then
    print "claude is not installed" > "$out/claude.md"; print 127 > "$out/claude.exit"; return
  fi
  # Claude Code won't start inside another Claude Code session while CLAUDECODE is set; this
  # script only starts it from elsewhere, but unset it anyway. Read-only tools: the review never
  # edits. stream-json waits for every turn, including the subagents the review runs, and its
  # `result` event carries the final answer.
  env -u CLAUDECODE claude -p "/code-review $level $base..$head" \
    --append-system-prompt "$brief" \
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

if [[ $host != codex ]]; then run_codex & fi
if [[ $host != claude ]]; then run_claude & fi
wait
exit 0
