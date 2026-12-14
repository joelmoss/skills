import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay
import claude_worker
from test_sandbox import local_plan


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


class Blinding(unittest.TestCase):
    def test_preserve_program_literals_and_flag_ambiguous_lines(self):
        code = '+if path.suffix == ".md":\n+    assert ADR == "/home/example"\n'
        diff, lines = replay.blind_diff(code + "+# /study/abc123/repo/file abc123\n",
                                        Path("/study/abc123/repo"), "abc123")
        self.assertEqual(diff, code + "+# [repo]/file [id]\n")
        self.assertEqual(lines, [1, 2])


class Timeout(unittest.TestCase):
    def test_only_pending_authorised_writes_survive_timeout(self):
        init = dict(type="system", subtype="init", model="fixture", tools=claude_worker.TOOLS,
                    skills=[], mcp_servers=[], plugins=[], permissionMode="dontAsk",
                    cwd=str(Path.cwd()), session_id="test")
        call = dict(type="tool_use", name="Write", input={"file_path": "answer.py"}, id="1")
        events = [init, dict(type="assistant", message=dict(content=[call]))]

        def audit():
            return claude_worker.audit("\n".join(map(json.dumps, events)), "fixture",
                                       {"answer.py"}, True)

        result = audit()
        self.assertEqual(result["writes"], [])
        self.assertEqual(replay.reported_writes(result, ["answer.py"]), {"answer.py"})
        with self.assertRaises(ValueError):
            replay.reported_writes(result, ["other.py"])
        with self.assertRaises(ValueError):
            replay.reported_writes(dict(result, timed_out=False), ["answer.py"])
        failed = dict(type="tool_result", tool_use_id="1", is_error=True)
        events.append(dict(type="user", message=dict(content=[failed])))
        self.assertEqual(replay.reported_writes(audit(), ["answer.py"]), set())


class Study(unittest.TestCase):
    def test_offline_study_and_receipts(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        repo = root / "project"
        repo.mkdir()
        study = root / "study"
        receipts = root / "receipts"

        def git(*args):
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=a@example.org",
                            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                            *args], cwd=repo, check=True)

        git("init", "-q")
        (repo / "AGENTS.md").write_text("old")
        (repo / "answer.py").write_text("value = 42\n")
        (repo / "hidden").touch()
        git("add", ".")
        git("commit", "-qm", "existing")
        (repo / "AGENTS.md").write_text("new")
        git("commit", "-qam", "proposed")
        plan = local_plan()
        plan.update(base="HEAD", conditions=dict(minimal=dict(text="brief"),
                    existing=dict(ref="HEAD~1"), proposed=dict(ref="HEAD")),
                    guidance=["AGENTS.md"], targets=["answer.py"], withhold=["hidden"],
                    checks=["answer"], rubric=["style"], task="implement answer",
                    worker_model="worker", judge_model="judge", inputs=[])
        for role in plan["sandbox"]:
            path = str(Path(__file__).with_name(role + "_fixture.py"))
            plan[role].append(path)
            plan["inputs"].append(path)
        source = root / "plan.json"
        source.write_text(json.dumps(plan))

        def phase(name, *args, error=None):
            result = subprocess.run([sys.executable, "-B", replay.__file__, name, study,
                                     "--receipts", receipts, *args],
                                    cwd=repo, text=True, capture_output=True)
            self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
            if error:
                self.assertIn(error, result.stderr)
            return result.stdout

        def tamper(name, next_phase):
            path = study / name
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            phase(next_phase, error="changed " + path.name)
            path.write_bytes(data)

        phase("prepare", "--plan", source)
        tamper("registration.json", "run")
        tamper("key.json", "run")
        self.assertFalse(list(study.glob("*/worker.json")))
        phase("run")
        tamper("registration.json", "grade")
        tag = replay.load(study / "key.json")[0][0]
        tamper(tag + "/submission.json", "grade")
        phase("grade")
        tamper("scores.json", "report")
        tamper("key.json", "report")
        self.assertEqual(phase("report").count("median 2 automated passes 3 / 3"), 3)
