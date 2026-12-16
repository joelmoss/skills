import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


script = Path(__file__).resolve().parents[1] / "scripts" / "inventory.py"
spec = importlib.util.spec_from_file_location("inventory", script)
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class InventoryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def write(self, name, text="private"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_memory_formats_and_aliases_never_opened(self):
        names = ["settings.json", "config.jsonc", "notes.json5", "config.toml",
                 "note.yaml", "note.yml", ".mcp.json", "AGENTS.md"]
        for name in names:
            self.write(".claude/memory/" + name)
        (self.root / "AGENTS.md").symlink_to(".claude/memory/settings.json")
        # Only the alias is discovered: the walk prunes generated directories.
        hidden = self.write("generated/.codex/memory/note.yaml")
        (self.root / "opencode.json").symlink_to(hidden)
        with patch.object(Path, "open", side_effect=AssertionError("opened memory")):
            report = inventory.inventory(self.root, [])
        self.assertEqual(len(report["files"]), len(names) + 1)
        for item in report["files"]:
            self.assertEqual(item["kind"], "memory")
            self.assertIn("mtime_ns", item)
            self.assertNotIn("sha256", item)

    def test_regular_settings_still_hashed(self):
        self.write(".claude/settings.json", "{}")
        item, = inventory.inventory(self.root, [])["files"]
        self.assertEqual(item["kind"], "settings")
        self.assertIn("sha256", item)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True)

    def run_inventory(self, *args, status=0, root=None):
        env = dict(os.environ, XDG_STATE_HOME=str(self.state))
        result = subprocess.run([sys.executable, script, root or self.repo, "--json", *args],
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        return result

    def test_baselines_are_private_dated_and_selected_by_name(self):
        self.state = self.root / "state"
        self.repo = self.write("repo/AGENTS.md", "first").parent
        memory = self.root / "memory"
        memory.mkdir()
        args = ["--memory", memory]
        self.assertIn("no baseline", self.run_inventory("--check", status=2).stderr)
        self.run_inventory("--check", "--save-baseline", status=2)
        self.assertFalse(self.state.exists())

        self.run_inventory("--save-baseline", *args)
        first, = self.state.glob("audit-instructions/repo-*/inventory-*.json")
        self.assertEqual(first.stat().st_mode & 0o777, 0o600)
        self.assertEqual(first.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(json.loads(first.read_bytes())["memory_dirs"], [str(memory)])
        self.run_inventory("--check", status=1)  # Omitting even an empty store changes scope.
        self.write("repo/AGENTS.md", "second")
        self.run_inventory("--check", *args, status=1)
        self.run_inventory("--save-baseline", *args)
        latest, = set(first.parent.iterdir()) - {first}
        os.utime(first, (2000000000, 2000000000))
        (first.parent / "unrelated.json").write_text("not an inventory")
        checked = self.run_inventory("--check", *args)
        self.assertIn(str(latest), checked.stderr)
        self.assertEqual(json.loads(checked.stdout)["drift"], [])
        self.run_inventory("--check", "--baseline", first, *args, status=1)

    def test_linked_worktree_shares_history_but_same_named_repo_does_not(self):
        self.repo = self.root / "project"
        self.repo.mkdir()
        self.git("init", "-q", "project")
        self.git("-C", "project", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                 "commit", "-q", "--allow-empty", "-m", "base")
        self.git("-C", "project", "worktree", "add", "-q", "--detach", "../linked")
        self.state = self.root / "state"
        self.run_inventory("--save-baseline")
        self.run_inventory("--check", root=self.root / "linked")
        self.git("init", "-q", "other/project")
        self.assertIn("no baseline", self.run_inventory(
            "--check", root=self.root / "other/project", status=2).stderr)

    def test_snapshots_stay_outside_repo_and_memory(self):
        self.repo = self.root / "repo"
        self.repo.mkdir()
        memory = self.root / "memory"
        memory.mkdir()
        for parent in (self.repo, memory):
            self.state = parent / "state"
            self.run_inventory("--save-baseline", "--memory", memory, status=2)
            self.assertFalse(self.state.exists())

    def test_gitlinks_pruned_before_walk_and_link_resolution(self):
        self.git("init", "-q")
        module = "packages/other project"
        for name in (module, "absent"):
            self.git("update-index", "--add", "--cacheinfo", "160000", "1" * 40, name)
        self.write(module + "/AGENTS.md")
        memory = self.write(module + "/memory/private.json").parent
        self.write("AGENTS.md", "[other](packages/other%20project/missing.md)")
        self.git("add", "AGENTS.md")
        self.write(".gitignore", ".claude/\n")
        self.write(".claude/settings.json", "{}")
        (self.root / "CLAUDE.md").symlink_to(module + "/AGENTS.md")

        def guard(operation):
            def checked(path, *args, **kwargs):
                self.assertFalse(Path(path).is_relative_to(self.root / module), path)
                return operation(path, *args, **kwargs)
            return checked

        with patch.object(os, "scandir", guard(os.scandir)), \
                patch.object(Path, "lstat", guard(Path.lstat)), \
                patch.object(Path, "open", guard(Path.open)):
            report = inventory.inventory(self.root, [memory])
        self.assertEqual(report["skipped_submodules"], ["absent", module])
        self.assertEqual(report["memory_dirs"], [])
        self.assertEqual(report["issues"], [])
        self.assertEqual({f["path"]: f["state"] for f in report["files"]},
                         {"AGENTS.md": "tracked", ".claude/settings.json": "ignored"})
        with patch("builtins.print") as output:
            inventory.human(report)
        output.assert_any_call("skipped submodule: " + module)

    def test_empty_gitlink_directory_is_still_reported(self):
        self.git("init", "-q")
        self.git("update-index", "--add", "--cacheinfo", "160000", "2" * 40, "lib")
        (self.root / "lib").mkdir()
        report = inventory.inventory(self.root, [])
        self.assertEqual(report["skipped_submodules"], ["lib"])
        self.assertEqual(report["files"], [])
