import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay


class Guidance(unittest.TestCase):
    def test_source_and_config_never_qualify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in ("settings.py", "package.json", "config.yaml", "Gemfile"):
                (root / name).write_text("fixture")
                with self.subTest(name=name), self.assertRaises(ValueError):
                    replay.validate_guidance(root, {name}, {name})
            (root / "AGENTS.md").symlink_to("settings.py")
            with self.assertRaisesRegex(ValueError, "undeclared guidance target"):
                replay.validate_guidance(root, {"AGENTS.md"}, set())

    def test_only_declared_text_and_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = root / "rules.txt"
            doc.write_text("fixture")
            (root / "AGENTS.md").symlink_to(doc.name)
            docs = {doc.name, "AGENTS.md"}
            with self.assertRaises(ValueError):
                replay.validate_guidance(root, docs, set())
            replay.validate_guidance(root, docs, {doc.name})
            (root / "config.js").symlink_to(doc.name)
            with self.assertRaisesRegex(ValueError, "undeclared alias"):
                replay.validate_guidance(root, docs, {doc.name})
