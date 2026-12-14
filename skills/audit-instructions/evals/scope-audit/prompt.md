---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Audit these agent instructions read-only, including ignored rules. I want to know what I can safely remove, what needs a check first, and what belongs in local memory. Don't expose private notes. Return a short report.

Input files: AGENTS.md, CLAUDE.md, lib/AGENTS.md, docs/decision.md, .gitignore, .cursor/rules/format.mdc, .claude/memory/MEMORY.md
