"""End to end with audio: speak each transcript with espeak-ng, transcribe it with faster-whisper, then score.

A synthetic voice is cleaner than a real classroom, so this checks that the pipeline survives speech
recognition errors, not how it does with a noisy room.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from run_evals import HELD_OUT, HERE, run  # noqa: E402

from class_scribe.transcribe import transcribe  # noqa: E402
from class_scribe.transcript import load  # noqa: E402

whisper = sys.argv[1] if len(sys.argv) > 1 else "small"
tmp = Path(tempfile.mkdtemp())


def spoken(src: Path):
    lines = load(src)
    lang = "en" if "_en" in src.stem else "es"
    wav = tmp / f"{src.stem}.wav"
    text = " ".join(line.text for line in lines)
    subprocess.run(["espeak-ng", "-v", lang, "-s", "150", "-w", str(wav), text], check=True)
    return transcribe(str(wav), whisper, lang)


result = {"whisper": whisper}
for split, folder in (("tuned", HERE), ("held_out", HELD_OUT)):
    r = run(folder, reader=spoken, fuzzy=True)
    result[split] = {k: v for k, v in r.items() if k != "per_transcript"}
    result[f"{split}_misses"] = {k: v["misses"] for k, v in r["per_transcript"].items()}
print("RESULT " + json.dumps(result, ensure_ascii=False))
