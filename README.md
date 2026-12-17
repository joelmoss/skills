# skills

Personal agent skills for Claude Code and Codex, in the shared `SKILL.md` format.

## Install

```sh
npx skills add joelmoss/skills -g -a claude-code -a codex
```

## Edit skills in place on macOS

Use this instead of `npx skills add` if you want edits in the checkout to take
effect immediately. Clone the repo at `~/dev/skills`, then run:

```sh
cd ~/dev/skills
label=com.joelmoss.link-personal-skills
plist="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$HOME/.local/bin" "$HOME/Library/LaunchAgents"
install -m 755 macos/link-personal-skills "$HOME/.local/bin/"
sed "s|@HOME@|$HOME|g" "macos/$label.plist.in" > "$plist"
launchctl bootstrap "gui/$(id -u)" "$plist"
```

The LaunchAgent runs at login, when the `skills/` directory changes and once
a minute to catch `SKILL.md` files added after their folders. It links each
skill into `~/.agents/skills/` and links `~/.claude/skills/` entries through
that shared directory. It never replaces existing files or conflicting links.
Run `~/.local/bin/link-personal-skills` manually to see any conflicts.

To update the automation, run `launchctl bootout "gui/$(id -u)/com.joelmoss.link-personal-skills"`
before repeating the installation. Changes to skills need no reinstall.

## Layout

Each skill is a folder under `skills/` holding a `SKILL.md` with `name` and
`description` frontmatter.

## Testing audit-instructions

Run `python3 -B -m unittest discover -s skills/audit-instructions/tests -v`.
The suite uses temporary Git repositories and a local Docker daemon with `python:3.12-slim`
already installed (override with `REPLAY_TEST_IMAGE`). It needs no provider accounts or network.
