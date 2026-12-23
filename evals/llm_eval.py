"""Rules, a real local model, and both together, on the tuned and the held-out transcripts."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from run_evals import HELD_OUT, HERE, run  # noqa: E402

from class_scribe.extract import extract  # noqa: E402
from class_scribe.llm import extract as by_model  # noqa: E402
from class_scribe.llm import merge  # noqa: E402

model = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:7b"
finders = {
    "rules": extract,
    "model": lambda lines, day: by_model(lines, day, model)[0],
    "both": lambda lines, day: merge(extract(lines, day), by_model(lines, day, model)[0]),
}
result = {"model": model}
for name, finder in finders.items():
    for split, folder in (("tuned", HERE), ("held_out", HELD_OUT)):
        r = run(folder, finder)
        result[f"{name}_{split}"] = {k: v for k, v in r.items() if k != "per_transcript"}
print("RESULT " + json.dumps(result, ensure_ascii=False))
