# Read-only audit

1. Inventory the actual checkout, including untracked instructions, ignored rules, local settings,
   nested overrides, skills, aliases and references. Use `--json` for the full manifest. Cross-check
   the provider paths below and repository-specific config, imports, hooks, generated rules and
   non-Markdown specs. Pass `--memory DIR` for each project memory store you verify (see Provider
   discovery). Report omissions. Do not execute discovered scripts or install dependencies.
2. Map effective context per client and working directory. Trace imports and precedence. Distinguish
   observed injection, likely defaults, conditional rules, skill descriptions, full skill bodies,
   requested reads and search excerpts. Count aliases once for storage, report possible repeated
   loads separately. Show raw bytes, not inferred tokens. Never sum mutually exclusive clients.
3. Read candidate guidance. Split compound instructions into claims. Group equivalent claims across
   files and flag conflicts with file:line evidence. Check the actual command, code path, CI scope
   and tests. A configured lint that CI skips is partial coverage. Flag uncertain claims for review.
   Read every note in an inventoried memory store in full, not only its index: a note can hold
   rules its index line leaves out, and the two can disagree.
4. Report a compact inventory by scope with bytes and aliases, then a ledger:
   `source:line | claim | evidence | disposition | owner or proposed check`.
   Account for every source, including those with no actionable guidance. Each memory note is its
   own source with its own row, and so is the index. A note's disposition names one destination: a
   shared instruction file (which one), a private or global file, keep in memory, or delete (cite
   the file that already says it, or the code that makes it stale). Summarise a note's claim; never
   quote secrets or personal details from it. For a large repo keep
   the full ledger in the response or an explicitly requested external report. State coverage limits.

| Claim | Disposition |
| --- | --- |
| Duplicate, stale or contradicted | Name the authority or ask who decides. |
| Already enforced or cheap to discover | Cite the check or lookup. Remove only redundant agent prose. |
| Enforceable | Specify a failing example, valid counterexample and native test, type, lint or constraint. |
| Domain judgment or hard-to-find workaround | Keep the shortest useful rule in its narrowest scope. State when it applies. |
| Architecture, product rationale or human reference | Keep on demand. Point to it from relevant tasks. |
| Personal or private | Recommend a private destination. Never copy into shared files by default. |

## Provider discovery

Check only installed or requested clients. Paths below are leads, not guarantees. Respect configured
homes. Compare global instructions already in context without editing them. Inspect settings for
instruction paths and memory switches only. Do not print secrets or dump histories.

- Claude Code: `CLAUDE.md`, `CLAUDE.local.md`, `.claude/{CLAUDE.md,rules,skills,settings*.json}`.
  Verify the project slug and worktree mapping before inspecting `~/.claude/projects/<slug>/memory`.
  `MEMORY.md` and notes it links can have different load behaviour.
- Codex and compatible clients: `AGENTS.md`, `AGENTS.override.md`, `.agents/skills`,
  `.codex/config.toml` and configured fallback names. Treat shared memory stores as global.
- Gemini CLI and OpenCode: check `GEMINI.md`, `.gemini/settings.json`, `opencode.json[c]`,
  `.opencode/` and configured context paths. For other clients follow their local manifest.
- Cursor, Copilot and editors: check `.cursorrules`, `.cursor/rules`, `.github/copilot-instructions.md`,
  `.github/instructions`, scoped prompts, agent profiles and workspace settings.

For each memory directory you verify belongs to this project only, pass `--memory DIR` (repeatable)
and read every note in it. The inventory records metadata only, so reading the notes is your job.
If access or ownership is unclear, read nothing there and report “not inspected”, not “none”.
Never scan unrelated project stores; a shared or global store needs a separate request. Report
memory status separately: each store, its note count, and how many notes you read.

## Drift

Run `python3 "$S/scripts/inventory.py" .` with the same verified `--memory DIR` inputs each time.
Use `--save-baseline` only when asked to save or refresh. It preserves older snapshots. Verify
with a separate `--check` and confirm the selected path matches the one just saved.

The helper stores private UTC snapshots under
`${XDG_STATE_HOME:-$HOME/.local/state}/audit-instructions/<repo>-<short-id>/`. Linked Git
worktrees share a history. Independent clones and non-Git roots have separate histories.
Moving a repository can change its ID. Use the helper instead of redirecting `--json`.

`--check` selects the latest dated snapshot. Exit 1 means issues or drift; exit 2 means the
comparison could not run. If there is no baseline, report the expected directory and offer to
save one. Never create one during a check. Use `--baseline FILE` for an explicitly requested
older or legacy inventory. Verify memory ownership independently of paths recorded in a snapshot.

Review changed guidance on its merits. For a clean result state what was tested. A mechanical
check cannot detect every contradiction, stale fact or change in provider loading behaviour.
