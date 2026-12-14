# Apply locally

1. Follow [the audit](audit.md). Record the base SHA, existing changes, before counts and
   project checks. Use a clean local topic branch or an isolated worktree. Preserve unrelated
   edits. Ask about ambiguous policy before changing it.
2. Replace repeatable rules where the project already checks behaviour. Demonstrate the violation
   and a valid case, implement the narrow check, then verify the relevant suite and CI wiring.
   Keep the uncovered part of a rule. Commit each logical fix separately, enforcement before pruning.
3. Consolidate one source per scope. Prefer a short `AGENTS.md` when clients support it. Use
   relative symlinks only where supported, otherwise a native import or small pointer. Preserve
   meaningful nested overrides, skill triggers and provider-specific settings. Verify actual
   targets and links after editing. Keep domain terms, tradeoffs, setup exceptions, human docs
   and backlog history available. Remove stale references and update consumers.
4. For memory, propose a per-note destination and rollback path. Only with explicit permission
   for the named project store, make a private dated archive outside the repo, verify file
   hashes and record how to restore it. Migrate approved shared facts without private details.
   Only disable automatic memory when specifically authorised, via a supported project-local
   setting. Verify effective scope. Leave originals intact unless explicitly asked to move them.
   Global instructions and shared stores require a separate request.
5. Run the repo's normal checks with default settings and `git diff --check` against the base.
   Review the complete diff. Rerun inventory and compare with the before counts. Inspect any
   remaining drift, including legitimate exceptions. For failures, report the exact blocker.

Return before/after by scope, checks replacing prose, retained judgment, memory status, commits,
verification and unresolved risks. Distinguish measured results from hypotheses. Run experiments
only when requested. Do not automatically delete docs based on a losing experiment.
