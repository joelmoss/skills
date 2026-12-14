import json
from pathlib import Path
import secrets
import sys

request = json.load(sys.stdin)
assert not any(Path(name).exists() for name in ["hidden", "answer.py", ".git"])
assert request["system"].endswith(Path("AGENTS.md").read_text())
Path("answer.py").write_text("value = 42\n")
print(json.dumps(dict(session=secrets.token_hex(), model="worker", transcript="fixture",
                      reads=["AGENTS.md"], searches=[], writes=[],
                      pending_writes=["answer.py"], timed_out=True)))
