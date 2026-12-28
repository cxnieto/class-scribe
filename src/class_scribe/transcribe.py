"""Audio or video to timed lines with faster-whisper, running locally. Optional: pip install class-scribe[audio]."""

import json
import shutil
import subprocess
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .transcript import Line, sentences

RATE = 16000


def load_audio(path: str) -> np.ndarray:
    """Mono float32 at 16 kHz. ffmpeg reads any format; without it, plain .wav files still work."""
    if shutil.which("ffmpeg"):
        raw = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
            capture_output=True, check=True,
        ).stdout  # fmt: skip
        return np.frombuffer(raw, dtype=np.float32).copy()
    with wave.open(path) as w:
        frames, width, channels, rate = (
            w.readframes(w.getnframes()),
            w.getsampwidth(),
            w.getnchannels(),
            w.getframerate(),
        )
    if width != 2:
        raise RuntimeError("Without ffmpeg only 16-bit .wav files can be read")
    audio = np.frombuffer(frames, dtype=np.int16).reshape(-1, channels).mean(axis=1) / 32768.0
    if rate != RATE:
        t = np.arange(0, len(audio) / rate, 1 / RATE)
        audio = np.interp(t, np.arange(len(audio)) / rate, audio)
    return audio.astype(np.float32)


def transcribe(
    path: str,
    model="small",
    language: str | None = None,
    device: str = "cpu",
    keep: Path | None = None,
    tick: Callable[[float], None] | None = None,
) -> list[Line]:
    """`model` is a name or a WhisperModel that is already loaded, so a program that has one does not load two.

    With `keep`, each piece is written there as soon as it is ready. If the computer goes off, the next time it goes on
    from the last one. `tick` receives how much is done, from 0 to 1.
    """
    if not isinstance(model, str):
        return _lines(model, path, language, keep, "loaded", tick)
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("Audio needs faster-whisper: pip install 'class-scribe[audio]'") from e
    whisper = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "default")
    return _lines(whisper, path, language, keep, model, tick)


def _lines(whisper, path: str, language: str | None, keep: Path | None, name: str, tick) -> list[Line]:
    audio = load_audio(path)
    info = Path(path).stat()
    # What was kept is only good for the same recording, heard with the same model.
    about = {"size": info.st_size, "time": int(info.st_mtime), "model": name, "language": language}
    done = _kept(keep, about) if keep else []
    start = done[-1]["end"] if done else 0.0
    if keep and not done:
        keep.write_text(json.dumps(about) + "\n", encoding="utf-8")
    segments, _ = whisper.transcribe(audio[int(start * RATE) :], language=language, vad_filter=True)
    length = max(1e-6, len(audio) / RATE)
    for s in segments:
        piece = {"start": round(start + s.start, 3), "end": round(start + s.end, 3), "text": s.text.strip()}
        done.append(piece)
        if keep:
            with keep.open("a", encoding="utf-8") as f:
                f.write(json.dumps(piece, ensure_ascii=False) + "\n")
        if tick:
            tick(min(1.0, piece["end"] / length))
    return sentences([Line(p["start"], p["text"]) for p in done])


def _kept(keep: Path, about: dict) -> list[dict]:
    try:
        # The power can go off in the middle of a letter such as "ñ", so the end may not be valid text.
        text = keep.read_bytes().decode("utf-8", "replace")
        first, *rest = text.split("\n")
        whole = rest and not rest.pop()
        if json.loads(first) != about:
            return []
    except (OSError, ValueError):
        return []
    out = []
    for line in rest:
        # A line that was cut by the power failure is the last one, and it is done again.
        try:
            out.append(json.loads(line))
        except ValueError:
            break
    if len(out) < len(rest) or not whole:
        lines = [about, *out]
        keep.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
    return out


def to_vtt(lines: list[Line]) -> str:
    def ts(x: float) -> str:
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}"

    rows = ["WEBVTT", ""]
    for a, b in zip(lines, lines[1:] + [None], strict=True):
        end = b.start if b else a.start + 5
        rows += [f"{ts(a.start)} --> {ts(end)}", a.text, ""]
    return "\n".join(rows)
