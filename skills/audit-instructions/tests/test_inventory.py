import importlib.util
import os
from pathlib import Path
import subprocess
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
