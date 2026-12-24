"""Audio or video to timed lines with faster-whisper, running locally. Optional: pip install class-scribe[audio]."""

import shutil
import subprocess
import wave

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


def transcribe(path: str, model="small", language: str | None = None, device: str = "cpu") -> list[Line]:
    """`model` is a name or a WhisperModel that is already loaded, so a program that has one does not load two."""
    if not isinstance(model, str):
        return _lines(model, path, language)
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("Audio needs faster-whisper: pip install 'class-scribe[audio]'") from e
    whisper = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "default")
    return _lines(whisper, path, language)


def _lines(whisper, path: str, language: str | None) -> list[Line]:
    segments, _ = whisper.transcribe(load_audio(path), language=language, vad_filter=True)
    return sentences([Line(s.start, s.text.strip()) for s in segments])


def to_vtt(lines: list[Line]) -> str:
    def ts(x: float) -> str:
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}"

    rows = ["WEBVTT", ""]
    for a, b in zip(lines, lines[1:] + [None], strict=True):
        end = b.start if b else a.start + 5
        rows += [f"{ts(a.start)} --> {ts(end)}", a.text, ""]
    return "\n".join(rows)
