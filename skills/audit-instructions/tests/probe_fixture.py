import json
from pathlib import Path

assert Path("hidden").exists()
print(json.dumps({"points": [int(Path("answer.py").read_text() == "value = 42\n")]}))
