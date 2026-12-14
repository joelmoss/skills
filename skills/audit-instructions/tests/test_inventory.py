import importlib.util
from pathlib import Path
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
