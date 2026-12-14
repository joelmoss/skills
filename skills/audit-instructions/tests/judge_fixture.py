import json
from pathlib import Path
import sys

assert not list(Path.cwd().iterdir())
diffs = json.load(sys.stdin)["submissions"]
assert len(diffs) == 9 and all("+value = 42" in diff for diff in diffs.values())
print(json.dumps(dict(model="judge", transcript="fixture",
                      ratings={tag: dict(points=[1], why="fixture") for tag in diffs})))
