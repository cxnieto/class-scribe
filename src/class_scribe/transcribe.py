"""Audio or video to timed lines with faster-whisper, running locally. Optional: pip install class-scribe[audio]."""

from .transcript import Line, sentences


def transcribe(path: str, model: str = "small", language: str | None = None) -> list[Line]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("Audio needs faster-whisper: pip install 'class-scribe[audio]'") from e
    whisper = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = whisper.transcribe(path, language=language, vad_filter=True)
    return sentences([Line(s.start, s.text.strip()) for s in segments])


def to_vtt(lines: list[Line]) -> str:
    def ts(x: float) -> str:
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}"

    rows = ["WEBVTT", ""]
    for a, b in zip(lines, lines[1:] + [None], strict=True):
        end = b.start if b else a.start + 5
        rows += [f"{ts(a.start)} --> {ts(end)}", a.text, ""]
    return "\n".join(rows)
