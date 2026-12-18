---
name: review
description: Review a branch with Claude Code, Codex and Matt Pocock's standards and spec checks. Split larger diffs among additional reviewers by code area, then triage all findings together. Use before opening a PR, when the user asks for /review or a full review of a branch, or when a second round of PR-bot findings lands in code the earlier fixes didn't touch.
---

# Review

Review the whole branch for bugs, standards and spec compliance. Add area reviews for larger diffs. Check the evidence for each bug before deciding what to do. Review only. Never fix or push.

## Choose reviewers for this session

Choose by the host application, not the model answering you. Run the host's own review inline so it never calls itself:

| Running in | `REVIEW_HOST` | Codex's review | Claude Code's `/code-review` |
| --- | --- | --- | --- |
| Claude Code | `claude` | `codex review`, by the script | inline: the built-in skill |
| Codex | `codex` | inline: you review the diff | `claude -p`, by the script |
| OMP, OpenCode or another host | `other` | `codex review`, by the script | `claude -p`, by the script |

Pass `REVIEW_HOST` explicitly so a parent session's environment can't change the choice.

Use the agents, permissions and model controls the current session offers. Keep the review steps the same across hosts.

- For area reviews, choose a read-only code reviewer. For Standards, Spec and verification, choose fresh agents that can read the pinned code and return the requested report. A bug finder that only reports defects can't report a refutation.
- In OMP, dispatch `reviewer` for area reviews and `finding-verifier` for verification. Let OMP resolve their model roles (`@slow` and `@verifier`) and user overrides. Pass only the agent name, not a model. If the verifier is missing or can't start, use a fresh general `task` agent with the read-only brief in step 6. Use general agents for Standards and Spec.
- Prefer a capable verifier from a different model family when the host offers that choice. Compare actual models, not CLI or role names. If either model is unknown, use a fresh context and report the family comparison as unknown. Never infer that models match because you couldn't choose them. Reserve lightweight agents for mechanical work.
- Run independent jobs together within the host's limits. Use batches or waves where available. If delegation is unavailable or refused, do the remaining work inline and say which checks lacked independent verification. Never change host settings.

Arguments, all optional, in any order: an effort level for `/code-review` (`low`, `medium`, `high`, `xhigh`; default `high`; `max` and `ultra` only when the user asks for them), and a **fixed point**, the base to review against (a branch, tag or SHA; default `origin/<default branch>`).

## 1. Pin the diff

- Run `git fetch origin` (`gh` and remote git calls may need the sandbox off).
- Record the full SHA from `git rev-parse HEAD` as `<head>` once. Use `git merge-base <fixed point> <head>` for `<base>`. Capture `git log --oneline <base>..<head>`.
- Make a fresh output folder with `mktemp -d <scratchpad>/review-allXXXX`. From the repo root, run `python3 -I "<skill directory>/scripts/review-plan.py" <base> <head> > "<out>/plan.txt"` and read the plan. Stop and explain if a ref fails, the command fails or the diff is empty.

Use these two full SHAs through triage, even if the branch moves. Give every inline and delegated reviewer this scope, replacing the placeholders with the actual values:

> From `<repo root>`, review `git diff <base> <head> --`. Read context at `<head>` with `git show <head>:<path>`, `git grep <pattern> <head> --` and `git ls-tree -r --name-only <head>`. Use `<base>` for the old code. Ignore the live checkout, including staged, unstaged and untracked files.

Read [the bug review rules](bug-review.md). Include them in full for each area and inline bug reviewer. The script passes the same rules to both CLIs. Keep Standards and Spec separate from these bug checks.

The plan uses OMP's sizing rules. It lists the full diff size, the number of groups and each eligible file with its line count. Exclusions apply only to the extra area reviews.

Above **2,000 changed lines or 50 files** in the full diff, warn the user now and at the top of the report. Give the size, explain that whole branch reviewers may sample the diff and suggest smaller PRs based on the commits and paths. Continue the review.

## 2. Start the command-line and area reviews

If the host cannot run external commands or policy rules out the CLI reviews, record which reviews were unavailable and continue with the area reviews. Otherwise run this from the repository under review:

```zsh
REVIEW_HOST=<host> "<skill directory>/scripts/cli-reviews.sh" <base SHA> <head SHA> <level> "<out>"
```

The script needs network access and creates a detached Git worktree at `<out>/checkout` for the CLI reviewers. It removes that worktree when they finish. Keep reports outside the checkout. Give reviewers the same scope and rules, never another reviewer's findings.

Use the host's background command and completion notification if available. Otherwise use `REVIEW_HOST=<host> nohup <script> … > "<out>/cli.log" 2>&1 &` if you can wait for it in step 5. With foreground commands only, let the script finish and leave the reports unread until step 5.

It takes a few minutes on a small diff and can take 20 or more on a large one. It writes `<out>/host` (the agent it detected), and for each reviewer it ran `<out>/codex.md`, `<out>/claude.md` (with `claude.jsonl`, the full log) and an `.exit` file, then `<out>/done`.

### Area reviews

For one group, the whole branch reviews suffice. For two or more, start the following work alongside the CLI reviews, before reading any findings:

1. Assign every numbered file in the plan to exactly one of the requested groups. Keep related code and tests together, then balance changed lines across groups. Split a large module by feature if needed. Record each group's name and file numbers in `<out>/groups.txt`. Check that every number appears once and no group is empty.
2. Start one fresh, read-only reviewer per group. Without subagents, review the groups in order after step 3. Run the CLI script and Standards and Spec only once per branch.
3. Give each reviewer the scope and rules from step 1, its numbered paths (both sides of renames) and this brief:

   > Limit the diff to `git --literal-pathspecs diff <base> <head> -- <assigned paths>`. Quote each path separately. Follow callers, dependencies and tests outside the group for context. Report bugs only in assigned changes. Return the file numbers you reviewed, any you could not check and why, even if you found no bugs. Do not invoke another review.

Keep each result separate until step 5. If a host review runs inline, finish it before reading area findings.

## 3. Your own reviewer, inline

Do the review that belongs to the agent you are. In any other agent, skip this step because the script ran both.

- **In Claude Code:** invoke the built-in skill `code-review` with `<level> <base>..<head>` and the scope and rules from step 1. If it runs in the background, move on to step 4 and collect it in step 5. Save the findings to `<out>/claude.md`.
- **In Codex:** review the diff yourself using the scope and rules from step 1. Save the findings to `<out>/codex.md` under `Full review comments:` before reading any other reviewer's output.

## 4. Standards and spec

Read Matt Pocock's `~/.agents/skills/code-review/SKILL.md` (`mattpocock-skills:code-review` in Claude Code). Replace its fixed point, working tree diff and untracked file list with the scope and commit list from step 1. Pass that scope to both subagents. Find repository standards and specs at `<head>`. An issue or a spec supplied by the user is a requirements source, not part of the diff.

Follow the rest of the skill. Without subagents, run the two reviews in sequence. Save `## Standards` and `## Spec` to `<out>/standards-spec.md`.

## 5. Collect the reviews

Collect only jobs you started. Wait for whatever is still running.

- The script, started in the background: end the turn and wait for its completion notification. Started detached: wait with one blocking command, `until [[ -f <out>/done ]]; do sleep 15; done`, with a timeout of an hour.
- Claude Code's inline `/code-review`, when it ran as a fork: end the turn and wait for its result.

For area reviews, match the returned file numbers against `<out>/groups.txt`. Reassign missing files once or review them yourself. Record any remaining gaps and failed groups separately from groups that found no bugs.

Then read the results:

- **Codex:** `<out>/codex.md` from the script includes the working log. Read the final verdict and the findings after the last `Full review comments:` line. If that heading is absent, read the final response at the end of the log. A missing verdict counts as a failed review.
- **Claude Code:** `<out>/claude.md` from the script is the review's final answer. When it says "No result", the run failed: read the end of `claude.jsonl` for why.

A CLI reviewer failed if its `.exit` is missing or nonzero, or its output is missing. Record the error. Exit 127 means the tool is not installed. If neither whole-branch bug review succeeded, run one with a fresh code reviewer or do it inline. Use the scope and rules from step 1 and report the actual source.

## 6. Verify and triage bugs

Merge duplicate bugs and credit every source. Count agreement between known different models separately from repeated findings by the same model. Keep Standards and Spec out of this step. If there are no bug findings, go straight to the report.

Group claims that share a code path. Give one fresh verifier per group the pinned scope, bug review rules, relevant project requirements and each numbered claim's location and failure scenario. Withhold the source, votes, priority, confidence and suggested fix. Use this brief:

> Try to disprove each claim. Trace the trigger to the result in both commits. Check whether callers or safeguards prevent it. For each number, return **confirmed** (the change causes the failure), **refuted** (show what rules it out), or **unresolved** (name the missing evidence). Cite `file:line` and explain the decisive path. Read only. Don't suggest fixes or decide priority.

Check every number came back. Verify missing claims yourself. For unresolved claims, use another capable verifier only if it can check evidence the first one couldn't. Otherwise record the gap. Don't count missing evidence as a refutation.

The host makes the final decision. Read the cited code at the pinned commits. For every claim, explain what triggers it in ordinary use, how likely that is and what it costs. Where the repo defines these questions, use its wording and rules. Give each claim a source, a verification result and a decision:

- **Fix** a confirmed bug that's likely or costly enough.
- **Decline** a refuted claim or a confirmed bug that isn't worth fixing. Explain why.
- **Ask** when the user needs to decide product behaviour or can supply missing evidence. Otherwise flag unresolved claims as coverage gaps, not decisions to skip.

## 7. Report

Give the user one report:

1. When step 1 found the diff too big to cover well, its warning and suggested split, first.
2. Summarise findings per reviewer and counts for fix, decline, ask and unresolved gaps. If area reviews ran, give groups completed versus planned, files checked versus assigned, exclusions and any gaps.
3. **Bugs:** name the commit range, host and reviewers. Distinguish delegated work from checks you did yourself (inline). Give a table of finding, sources, `file:line`, priority, confidence, verification result, decision and a one-line reason. Keep confidence in the evidence separate from how often the bug occurs.
4. **Standards and Spec:** Matt's two reports, lightly cleaned.
5. **Reviewed and skipped:** a block to paste into the PR body, with one line per declined finding giving its reason. Workroom's `AGENTS.md` tells its review bot to treat findings listed there as decided.

Stop there. Fix nothing unless the user asks.
