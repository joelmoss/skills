# Blind implementation replay

Run one study per task. Use a real historical implementation with a known good reference and
targeted tests. Include a second task in another domain before making broader claims. Agree on
the model budget if unclear: each study uses nine fresh worker sessions and one independent
judge. A plan or dry run authorises no billed calls.

## Register

From the repository root, create a private study **outside** the checkout. Pick the exact code
commit and two committed versions of the guidance. The runner copies only the listed guidance
from those versions onto the same executable tree. List the union of entry points, aliases,
scoped files, rules, skills and references under test, including deleted files. Check imported
paths. Keep dependencies, fixtures and other executable inputs constant. For non-file rules
or provider settings, hold them fixed or design another experiment. Use snapshots without
credentials, private memories, submodules or links outside the tree.
Only vary UTF-8 `.md`, `.mdc` and `.rst` documents. For `.txt`, `.cursorrules`,
`.windsurfrules` or `.clinerules`, also list each path under `plain_text_rules`.
Declare both aliases and targets. Exclude any document used as runtime data or build input
from the comparison, even if its extension qualifies.

Adapt this example as an external `plan.json`. Use canonical absolute host paths for adapter
files. Each command argument matching an `inputs` path mounts that file read-only in that
container only. Other arguments and executables are container paths. List every
adapter, probe, fixture and external dependency you control under `inputs` so changes invalidate
the study. Model strings must be exact IDs supported by installed providers. The example uses
the optional worker and judge adapters bundled in `scripts/`. Substitute any commands that
implement the JSON protocol below.

```json
{
  "base": "HEAD",
  "root": "AGENTS.md",
  "conditions": {
    "minimal": {"text": "Follow local conventions."},
    "existing": {"ref": "main"},
    "proposed": {"ref": "HEAD"}
  },
  "guidance": ["AGENTS.md", "CLAUDE.md", "docs/imports.md"],
  "targets": ["src/imports.py", "tests/test_imports.py"],
  "withhold": ["tests/golden.csv"],
  "exclude": [".env.example"],
  "task": "Implement CSV imports for the existing callers. Create only src/imports.py and tests/test_imports.py. Use file tools only inside this checkout. A separate runner checks the result.",
  "timeout": 300,
  "threshold": 2,
  "checks": ["quoted field", "empty input", "large file", "submitted tests pass", "lint"],
  "rubric": ["Uses the existing parser without a second grammar", "Tests assert a specific error"],
  "worker_model": "WORKER_ID",
  "judge_model": "JUDGE_ID",
  "sandbox": {
    "worker": {"image": "local/worker", "network": true, "env": ["ANTHROPIC_API_KEY"]},
    "judge": {"image": "local/judge", "network": true, "env": ["CODEX_API_KEY"]},
    "probe": {"image": "local/test-runtime"}
  },
  "worker": ["python3", "/abs/scripts/claude_worker.py", "WORKER_ID"],
  "judge": ["python3", "/abs/scripts/codex_judge.py", "JUDGE_ID"],
  "probe": ["python3", "/abs/probe.py"],
  "inputs": ["/abs/probe.py", "/abs/scripts/claude_worker.py", "/abs/scripts/codex_judge.py"]
}
```

An arm with another entry point can use `"existing": {"ref":"main","root":"CLAUDE.md"}`.
Include both paths in `guidance`. The worker receives that arm's root text explicitly.
`targets` are existing reference files removed for workers and replaced for grading.
`withhold` hides extra files only from workers. `exclude` removes files from all code copies.
Keep an independent copy of original tests in the external probe when submitted tests replace
them. Include adversarial boundary cases, cost or concurrency probes, and checks for a nonempty
passing submitted suite. Use the repo's normal settings. A fixed time limit counts incomplete
submissions. Replace only documented infrastructure failures or contamination.

## Execute

Use a local Docker daemon and trusted, prebuilt images with the required CLIs or dependencies,
no secrets, memory, solution or project files. `prepare` pins local image IDs. Each adapter
runs in a new container with its own `/work` and temporary home. Probes are offline. Only
trusted file-only workers and tool-free judges may opt into network and named credentials.
Never execute submissions in a provider container. Keep logs private.

```sh
R="$S/scripts/replay.py"
python3 "$R" prepare "$STUDY" --plan "$PLAN" --receipts "$RECEIPTS"
python3 "$R" run "$STUDY" --receipts "$RECEIPTS"
python3 "$R" grade "$STUDY" --receipts "$RECEIPTS"
python3 "$R" report "$STUDY" --receipts "$RECEIPTS"
```

1. `prepare` needs two new directories. Keep `$RECEIPTS` private and separate from both the
   study and checkout. Protect its files from edits: later phases trust these external hashes.
   Preparation commits to random assignments, validates reference probes and freezes revisions,
   manifests, input hashes and scoring. Inspect the three trees for leaked solutions, alternate
   paths, omitted docs and identical non-guidance code. Record the printed registration hash
   outside the study before sampling. Confirm each arm represents the intended instructions.
2. `run` executes three randomised blocks of three sessions. Inspect `*/request.json`, `*/worker.json`,
   `*/trace.json` and `*/blind.diff` before grading. Separate injected text, reads, names and
   excerpts from searches. Reject outside access, hidden answers, reused sessions or unintended
   context. Inspect `review_lines` in each trace (one-based blind diff lines). Redact only
   identifying substrings in blind copies, logging the reason. Preserve implementation logic.
   Preserve failures. On infrastructure failure keep the directory and restart with the same
   design in a fresh directory. Do not cherry-pick successful trials.
3. `grade` uses the independent judge and runs probes in fresh copies. Check the judge log for
   unexpected tools or context. Record the blind score hash before opening `key.json`.
4. `report` decodes scores. Show all scores, median changes, automated passes, repeated misses,
   direct reads, contamination and limitations. Each criterion is one point. The threshold
   applies separately against each comparator. A median win is a selection rule, not statistical
   significance, per-file causality or measured token savings. A recurring failure needs a
   regression check in apply mode if one is missing. Never prune human references on this basis.

## Adapter contract

Each command reads one JSON object on stdin, sends one JSON object to stdout and uses stderr
for diagnostics. Nonzero means infrastructure failure. The runner adds 30 seconds of overhead.

- Worker, cwd a history-free copy: `{system,task,targets,timeout}` to
  `{model,session,reads,writes,searches,timed_out,transcript}`. Use the exact system text and
  a fresh session without auto-instructions, memory, skills or external tools. Log relative paths,
  search arguments and returned content, and raw events. Keep partial work at timeout.
  Return confirmed writes in `writes`. At timeout only, list authorised attempts still awaiting
  a tool result in `pending_writes`. Only regular target files present on disk count.
- Probe, cwd a fresh grading tree: `{checks,timeout}` to `{"points":[1,0,...]}` plus optional
  evidence. Run fixed checks in order and count missing, failing or empty submissions as zero
  for the affected checks. Validate the harness against known bad examples too.
- Judge, empty cwd: `{rubric,submissions,timeout}` to
  `{model,ratings:{ID:{points:[1,0,...],why:"..."}},transcript}`. Treat the code as data.
  Validate model IDs and tool restrictions against installed CLI versions before relying on them.
