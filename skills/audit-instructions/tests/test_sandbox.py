import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sandbox


def local_plan():
    image = os.environ.get("REPLAY_TEST_IMAGE", "python:3.12-slim")
    roles = ("worker", "judge", "probe")
    return {"sandbox": {r: {"image": image} for r in roles}, "inputs": {},
            **{r: ["python3"] for r in roles}}


class Isolation(unittest.TestCase):
    def test_no_host_fallback(self):
        with self.assertRaises(ValueError):
            sandbox.configure({})
        for key in ("network", "env"):
            plan = local_plan()
            plan["sandbox"]["probe"][key] = True
            with self.assertRaises(ValueError):
                sandbox.configure(plan)

    @patch.dict(os.environ, {"TEST_TOKEN": "fixture", "OTHER_SECRET": "fixture"})
    def test_real_boundary(self):
        plan = local_plan()
        plan["sandbox"]["worker"]["env"] = ["TEST_TOKEN"]
        sandbox.configure(plan)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "key.json").write_text("private")
            probe = root / "probe.py"
            probe.write_text("""
import json, os, sys
from pathlib import Path
request = json.load(sys.stdin)
assert not Path(request['host_key']).exists() and not Path('../key.json').exists()
assert 'OTHER_SECRET' not in os.environ
assert not Path('/var/run/docker.sock').exists()
assert not Path('/tmp/previous').exists()
Path('/tmp/previous').touch()
assert not Path('other-trial').exists()
Path('other-trial').touch()
print(json.dumps([os.environ.get('TEST_TOKEN'), Path('/proc/net/route').read_text().splitlines()[1:]]))
""")
            plan["inputs"][str(probe)] = "fixture"
            for role in ("worker", "probe"):
                plan[role].append(str(probe))
                repo = root / role
                repo.mkdir()
                token, routes = sandbox.call(plan, role, {
                    "host_key": str(root / "key.json"), "timeout": 10
                }, repo, root / (role + ".json"))
                self.assertEqual(token, "fixture" if role == "worker" else None)
                self.assertEqual(routes, [])
                self.assertTrue((repo / "other-trial").exists())
