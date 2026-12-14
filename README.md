# skills

Personal agent skills for Claude Code and Codex, in the shared `SKILL.md` format.

## Install

```sh
npx skills add joelmoss/skills -g -a claude-code -a codex
```

To edit in place on this machine, install from the local checkout instead, so the
installed skills link back to this working copy:

```sh
npx skills add ~/dev/skills -g -a claude-code -a codex
```

## Layout

Each skill is a folder under `skills/` holding a `SKILL.md` with `name` and
`description` frontmatter.

## Testing audit-instructions

Run `python3 -B -m unittest discover -s skills/audit-instructions/tests -v`.
The suite uses temporary Git repositories and a local Docker daemon with `python:3.12-slim`
already installed (override with `REPLAY_TEST_IMAGE`). It needs no provider accounts or network.
