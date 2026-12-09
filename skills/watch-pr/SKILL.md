---
name: watch-pr
description: Watch the current PR's CI and reviews, address new feedback, and rebase-merge the PR once pr-ready reports READY. Use when the user asks to watch, babysit or land a PR.
---

# Watch PR

Watch the PR for any pending copilot or user reviews, and the CI (Github actions and checks) status. When CI is a complete success and all pending and requested reviews are complete with no comments, rebase and merge the PR. If and when any new reviews or comments arrive, address them: if a `resolve-reviews` skill is available, use it; otherwise read each review and comment, make the needed changes, push them, and reply to and resolve each thread. If CI or any checks fail, fix them.

A review bot may fail its check because of a finding, not the code's tests. Fix the finding and push, so the bot's next review can find it fixed. A finding in a review's own text (outside the diff) has no thread: answer it with a PR comment. Never post a command that accepts, dismisses or overrides a finding (e.g. `/<bot> accept`, `/<bot> false-positive`) without the user's say-so: it records a decision in their name.

## Status and merging

Judge every PR with `pr-ready` in this skill's directory, not a hand-written loop:

- `pr-ready <repo> <n> [--codex]` prints one status line with a verdict. READY means the head commit was pushed over a minute ago, checks are green (a review bot's queued or in-progress check counts as pending), Copilot has reviewed the head commit when the branch ruleset requires it, Codex has completed a review of the head with no unresolved findings when it's expected, and there's no open thread, new comment, pending request or unanswered review. A review is unanswered while it requests changes, or while its text isn't an all-clear (starting with ✅) and the PR author hasn't commented since; a later all-clear doesn't answer an earlier finding. BLOCKED lists what to address.
- Pass `--codex` only for a repo whose PRs Codex reviews (it is also expected once Codex comments on the PR), so READY waits for Codex's review of the exact head, never an older commit's. Leave it off where Codex reviews only on request: a review nobody asked for never comes, and the PR WAITs for nothing.
- A `note: skipped <check>: <description>` after the verdict is a check that passed as neutral or skipped. Read it before merging: if it says a review was delayed, failed or didn't run, wait for it or ask the user instead of merging.
- `pr-ready <repo> <n> --merge [--codex] [--accept-declined]` rebase-merges a READY PR, pinned to the head commit it checked, and prints `gh`'s output and a hint on failure.
- Exit 2 is WAITING, 0 READY or MERGED, 1 BLOCKED, 3 an error.

## Waiting

Wait on something that notifies you when it changes; a hook refuses sleep and polling loops in Bash and Monitor alike, backgrounded or not.

- **A workflow run** (CI on master, a Nightly, a dry run): `gh run watch <id> --exit-status --interval 60` as a background Bash command (its 3 s default spends the GitHub API limit; a hook refuses it). It has no time cap, where a Monitor expires after 30 minutes and a 90-minute Nightly needs re-arming three times.
- **A PR:** `npx agent-reviews --wait-checks --unanswered` as a background Bash command (it follows the head's checks, review bots included, and exits when they settle), then one `pr-ready`, adding `--codex` only for a repo whose PRs Codex reviews. Without the flag, Codex is still expected once it comments on the PR, so a review someone requests is not missed. If that says WAITING only on Codex, wait on the next review event with `gh event listen --resource <pr-url> --event com.github.pull_request.review.submitted.v1` in the background, then run `pr-ready` once more.
- **Codex's declined findings:** `codex:declined` means every Codex thread is answered and resolved, but Codex's state still flags the head, and only a review of a new head clears it. Waiting on Codex won't change that. Ask the user whether to merge over the declined findings or fix them. On a yes, run `pr-ready … --codex --merge --accept-declined`.
