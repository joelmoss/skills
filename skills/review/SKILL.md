---
name: review
description: Review a branch with Claude Code, Codex and Matt Pocock's standards and spec checks. Split larger diffs among additional reviewers by code area, then triage all findings together. Use before opening a PR, when the user asks for /review or a full review of a branch, or when a second round of PR-bot findings lands in code the earlier fixes didn't touch.
---

# Review

Keep all three reviews on the whole branch so they can catch bugs that span areas. The host adds parallel reviews of individual areas when the diff warrants it. Review only. Never fix or push.

It runs the same way in any agent. The agent running it does its own reviewer inline and calls the others' command-line tools, so no agent calls itself:

| Running in | Codex's review | Claude Code's `/code-review` | Standards and spec |
| --- | --- | --- | --- |
| Claude Code | `codex review`, by the script | inline: the built-in skill | inline |
| Codex | inline: you review the diff | `claude -p`, by the script | inline |
| OpenCode, or any other agent | `codex review`, by the script | `claude -p`, by the script | inline |

`scripts/cli-reviews.sh` (beside this file) starts the right command-line reviewers for where it runs and waits for them. It tells which agent it runs in from the environment (`CLAUDECODE` for Claude Code, `CODEX_THREAD_ID` or `CODEX_SANDBOX` for Codex); you know which agent you are, so when its guess would be wrong, set `REVIEW_HOST=claude`, `codex` or `other` on its command line.

Arguments, all optional, in any order: an effort level for `/code-review` (`low`, `medium`, `high`, `xhigh`; default `high`; `max` and `ultra` only when the user asks for them), and a **fixed point**, the base to review against (a branch, tag or SHA; default `origin/<default branch>`).

## 1. Pin the diff

- Run `git fetch origin` (`gh` and remote git calls may need the sandbox off).
- Resolve the **base** as `git merge-base <fixed point> HEAD`, so every reviewer reviews only this branch's commits.
- Record `git rev-parse HEAD` as `<head>` and capture `git log --oneline <base>..<head>`.
- Make a fresh output folder with `mktemp -d <scratchpad>/review-allXXXX`. From the repo root, run `python3 -I "<skill directory>/scripts/review-plan.py" <base> <head> > "<out>/plan.txt"` and read the plan. Stop and explain if a ref fails, the command fails or the diff is empty.

The plan uses OMP's sizing rules. It lists the full diff size, the number of groups and each eligible file with its line count. Exclusions apply only to the extra area reviews.

Above **2,000 changed lines or 50 files** in the full diff, warn the user now and at the top of the report. Give the size, explain that whole branch reviewers may sample the diff and suggest smaller PRs based on the commits and paths. Continue the review.

## 2. Start the command-line and area reviews

From the repository under review, run:

```zsh
<this skill's folder>/scripts/cli-reviews.sh <base SHA> <branch> <level> <out>
```

It needs the network and writes outside the repo, so run it with the command sandbox off. Give the reviewers no custom prompt: each reads the repo's `AGENTS.md` on its own, and an independent review must not be anchored on another's conclusions.

- **If your agent can run a command in the background and tell you when it ends** (Claude Code, OpenCode), run it that way and move on to step 3 straight away.
- **If it can't** (Codex), start it detached, `nohup <script> … > <out>/cli.log 2>&1 &`, and move on to step 3; step 5 waits for it.

It takes a few minutes on a small diff and can take 20 or more on a large one. It writes `<out>/host` (the agent it detected), and for each reviewer it ran `<out>/codex.md`, `<out>/claude.md` (with `claude.jsonl`, the full log) and an `.exit` file, then `<out>/done`.

### Area reviews

For one group, the whole branch reviews suffice. For two or more, start the following work alongside the CLI reviews, before reading any findings:

1. Assign every numbered file in the plan to exactly one of the requested groups. Keep related code and tests together, then balance changed lines across groups. Split a large module by feature if needed. Record each group's name and file numbers in `<out>/groups.txt`. Check that every number appears once and no group is empty.
2. Start one fresh, read-only reviewer per group in parallel. In OMP, use one `task` batch with `agent: "reviewer"` on each item. Use waves if the host limits concurrency. Without subagents, review the groups in order after step 3. Run the CLI script and Standards and Spec only once per branch.
3. Give each reviewer the repo root, both SHAs, its numbered paths (both sides of renames) and this brief:

   > Review every assigned change with `git --literal-pathspecs diff <base> <head> -- <assigned paths>`. Quote each path separately. Follow callers, dependencies and tests outside the group for context. Report only bugs introduced in assigned changes. Give the changed file and line, P0 to P3 priority, trigger and impact. Return the file numbers you reviewed, any you could not check and why, even if you found no bugs. Do not edit files or invoke another review.

Keep each result separate until step 5. If a host review runs inline, finish it before reading area findings.

## 3. Your own reviewer, inline

Do the review that belongs to the agent you are. In any other agent, skip this step because the script ran both.

- **In Claude Code:** invoke the built-in skill `code-review` with `<level> <branch>`. It may run as a background fork and report when it finishes; move on to step 4 and collect it in step 5. Save each finding (file, line, summary, failure scenario, severity) to `<out>/claude.md`.
- **In Codex:** review the diff yourself, as `codex review` would: `git diff <base> <head>`, read the code around each change, and report only bugs the change introduces, each with `file:line`, a priority (P0 to P3) and the scenario that triggers it. Do this before you read any other reviewer's output, so your review stays independent. Save it to `<out>/codex.md` under a `Full review comments:` line, as `codex review` lays out its own.

## 4. Standards and spec, inline

Follow Matt Pocock's code-review skill with the base SHA as its fixed point. It is `mattpocock-skills:code-review` in Claude Code; in any agent, its instructions are in `~/.agents/skills/code-review/SKILL.md`, so read that file and follow it. Where it asks for parallel sub-agents and your agent has none, run the two reviews one after the other. Save its `## Standards` and `## Spec` reports to `<out>/standards-spec.md`.

## 5. Collect the reviews

Wait for whatever is still running; never poll with repeated checks.

- The script, started in the background: end the turn and wait for its completion notification. Started detached: wait with one blocking command, `until [[ -f <out>/done ]]; do sleep 15; done`, with a timeout of an hour.
- Claude Code's inline `/code-review`, when it ran as a fork: end the turn and wait for its result.

For area reviews, match the returned file numbers against `<out>/groups.txt`. Reassign missing files once or review them yourself. Record any remaining gaps and failed groups separately from groups that found no bugs.

Then read the results:

- **Codex:** `<out>/codex.md` from the script is its whole working log (about 25k lines on a large diff) and prints the verdict twice. Read only the findings after the last `Full review comments:` line: `tail -n +$(( $(grep -n '^Full review comments:' <out>/codex.md | tail -1 | cut -d: -f1) - 2 )) <out>/codex.md`.
- **Claude Code:** `<out>/claude.md` from the script is the review's final answer. When it says "No result", the run failed: read the end of `claude.jsonl` for why.

A CLI reviewer failed if its `.exit` is missing or nonzero, or its output is missing. Record the error and triage the others without it. Exit 127 means the tool is not installed. Say so in the report.

## 6. Triage

Put every bug finding from Claude, Codex and the area reviewers in one list:

- **Merge duplicates.** Keep one finding per defect and credit every source. Count agreement between different models separately from repeated findings by the same model.
- **Answer the three questions** for every finding: what triggers it in ordinary use, how likely that is, and what it costs when it happens. In a repo whose `AGENTS.md` defines these questions (Workroom's "Reviews & Reported Bugs"), use its wording and its rules about likelihood and cost.
- **Read the code before deciding.** Confirm each trigger against the code, not the reviewer's summary.
- **Give each one a verdict:** *fix* (real, likely or costly enough), *decline* (with the three-question reason), or *ask* (business logic or UI/UX the user should decide).

Standards and Spec findings stay in their own section, unmerged and unranked against the bugs: they answer different questions.

Done when every finding from every reviewer has a verdict and a source.

## 7. Report

Give the user one report:

1. When step 1 found the diff too big to cover well, its warning and suggested split, first.
2. A one-line summary: findings per reviewer, and how many are fix, decline and ask. If area reviews ran, give groups completed versus planned, files checked versus assigned, exclusions and any gaps.
3. **Bugs:** a table of finding, sources (Claude, Codex, named areas), `file:line`, verdict, and a one-line reason. Say which agent ran the review and which reviewers ran inline.
4. **Standards and Spec:** Matt's two reports, lightly cleaned.
5. **Reviewed and skipped:** a block to paste into the PR body, with one line per declined finding giving its reason. Workroom's `AGENTS.md` tells its review bot to treat findings listed there as decided.

Stop there. Fix nothing unless the user asks.
