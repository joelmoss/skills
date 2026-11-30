---
name: review
description: Review a branch with three reviewers at once, then triage every finding in one pass. Claude Code's built-in /code-review hunts bugs, `codex review` gives an adversarial second model, and mattpocock-skills:code-review checks standards and spec. Use before opening a PR, when the user asks for /review or a full review of a branch, or when a second round of PR-bot findings lands in code the earlier fixes didn't touch.
---

# Review

Runs three independent reviews of one diff and merges them into a single triaged report. It never fixes or pushes anything: fixing is a separate step, so it is safe to run at any time.

Arguments, all optional, in any order: an effort level for `/code-review` (`low`, `medium`, `high`, `xhigh`; default `high`; `max` and `ultra` only when the user asks for them), and a **fixed point**, the base to review against (a branch, tag or SHA; default `origin/<default branch>`).

## 1. Pin the diff

- Run `git fetch origin` (`gh` and remote git calls may need the sandbox off).
- Resolve the **base** as `git merge-base <fixed point> HEAD`, so every reviewer reviews only this branch's commits.
- Confirm `git diff <base>...HEAD` is non-empty, and capture `git log --oneline <base>..HEAD`.
- Make a fresh output folder in the session scratchpad with `mktemp -d <scratchpad>/review-allXXXX`. Every reviewer writes there, each to its own file.

Size the diff with `git diff --shortstat <base>...HEAD`. Over **2,000 changed lines or 50 files**, the diff is **too big to cover well**. Each reviewer then reads only a part of it, and different runs read different parts: on #843 (270 files, about 33k lines), two independent reviewers' bug findings barely overlapped with the PR bot's nine. When the diff is that big, tell the user straight away:
- its size against the limit;
- that the reviews will sample it, not cover it, so a PR bot will still find its own share;
- a suggested split into PRs that each fit the limit, drawn from the commit list and the changed paths: for example design docs, daemon or backend, app, and user docs, each one reviewable and mergeable alone.

Then go on with the review: the warning informs, it doesn't stop the run. Repeat it at the top of the step 7 report.

Done when the base SHA, the commit list, the size and the output folder are known. An empty diff or an unresolvable fixed point stops the skill here, with a message saying which.

## 2. Start Codex in the background

`codex review` takes a branch name for `--base`, so point a throwaway branch at the base first:

```zsh
git branch -f review-all-base <base SHA>
codex review --base review-all-base > <out>/codex.md 2>&1
```

Run the `codex review` line as a background Bash command, with the sandbox off (Codex needs the network). Give it no custom prompt: it reads the repo's `AGENTS.md` on its own, and an independent review must not be anchored on Claude's conclusions. Move on to step 3 straight away.

## 3. Claude Code's /code-review: bugs

Invoke the built-in skill `code-review` with `<level> <branch>`, naming the branch under review. It runs as a background fork and reports when it finishes, so move on to step 4 straight away. When its result arrives, save each finding (file, line, summary, failure scenario, severity) to `<out>/claude.md`.

## 4. mattpocock-skills:code-review: standards and spec

Invoke `mattpocock-skills:code-review` with the base SHA as its fixed point, and save its `## Standards` and `## Spec` reports to `<out>/standards-spec.md`.

## 5. Collect the background reviews

Codex (step 2) and `/code-review` (step 3) both finish with a completion notification. While either is still running, end the turn and wait for it; never poll. Once Codex is done, read only its verdict: `<out>/codex.md` is its whole working log (about 25k lines on a large diff) and prints the verdict twice. Its findings follow the last `Full review comments:` line, so read from a few lines before it to the end of the file, for example `tail -n +$(( $(grep -n '^Full review comments:' <out>/codex.md | tail -1 | cut -d: -f1) - 2 )) <out>/codex.md`. If a reviewer failed, record the error and triage the others without it. Afterwards, delete the `review-all-base` branch.

## 6. Triage

Put every bug finding from Claude and Codex in one list:

- **Merge duplicates.** When both reviewers name the same defect, keep one finding credited to both: agreement between two models is a strong signal.
- **Answer the three questions** for every finding: what triggers it in ordinary use, how likely that is, and what it costs when it happens. In a repo whose `AGENTS.md` defines these questions (Workroom's "Reviews & Reported Bugs"), use its wording and its rules about likelihood and cost.
- **Read the code before deciding.** Confirm each trigger against the code, not the reviewer's summary.
- **Give each one a verdict:** *fix* (real, likely or costly enough), *decline* (with the three-question reason), or *ask* (business logic or UI/UX the user should decide).

Standards and Spec findings stay in their own section, unmerged and unranked against the bugs: they answer different questions.

Done when every finding from every reviewer has a verdict and a source.

## 7. Report

Give the user one report:

1. When step 1 found the diff too big to cover well, its warning and suggested split, first.
2. A one-line summary: findings per reviewer, and how many are fix, decline and ask.
3. **Bugs:** a table of finding, source (Claude, Codex or both), `file:line`, verdict, and a one-line reason.
4. **Standards and Spec:** Matt's two reports, lightly cleaned.
5. **Reviewed and skipped:** a block to paste into the PR body, with one line per declined finding giving its reason. Workroom's `AGENTS.md` tells its review bot to treat findings listed there as decided.

Stop there. Fix nothing unless the user asks.
