"""Read transcripts from Zoom, Teams, Meet or YouTube (.vtt, .srt), Whisper (.json) or plain text."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
SPEAKER_VTT = re.compile(r"<v(?:\.[^ >]*)?\s+([^>]+)>")
SPEAKER_PREFIX = re.compile(r"^([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?: [A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)?):\s+")


@dataclass
class Line:
    start: float
    text: str
    speaker: str = ""

    @property
    def stamp(self) -> str:
        s = int(self.start)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def seconds(stamp: str) -> float:
    m = TIME.search(stamp)
    h, mi, s, ms = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 10 ** len(m.group(4))


def _cues(text: str) -> list[Line]:
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        rows = [r for r in block.strip().split("\n") if r.strip()]
        idx = next((i for i, r in enumerate(rows) if "-->" in r), None)
        if idx is None:
            continue
        body = " ".join(rows[idx + 1 :])
        speaker = ""
        m = SPEAKER_VTT.search(body)
        if m:
            speaker = m.group(1).strip()
        body = re.sub(r"<[^>]+>", "", body).strip()
        p = SPEAKER_PREFIX.match(body)
        if p and not speaker:
            speaker, body = p.group(1), body[p.end() :]
        if body:
            out.append(Line(seconds(rows[idx].split("-->")[0]), body, speaker))
    return out


def _plain(text: str) -> list[Line]:
    out = []
    for i, row in enumerate(r for r in text.splitlines() if r.strip()):
        t = 0.0
        m = re.match(r"^\[?((?:\d+:)?\d{1,2}:\d{2})\]?\s+", row)
        if m:
            parts = [int(x) for x in m.group(1).split(":")]
            t = sum(v * 60**k for k, v in enumerate(reversed(parts)))
            row = row[m.end() :]
        p = SPEAKER_PREFIX.match(row)
        speaker = ""
        if p:
            speaker, row = p.group(1), row[p.end() :]
        out.append(Line(t if m else float(i), row.strip(), speaker))
    return out


def sentences(lines: list[Line]) -> list[Line]:
    """Captions cut sentences in pieces. Join them, keeping the time the sentence started and its speaker."""
    out: list[Line] = []
    buf: list[str] = []
    start, speaker = 0.0, ""
    for line in lines:
        if buf and line.speaker and line.speaker != speaker:
            out.append(Line(start, " ".join(buf), speaker))
            buf = []
        if not buf:
            start, speaker = line.start, line.speaker or speaker
        for piece in re.split(r"(?<=[.!?¿¡])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", line.text):
            buf.append(piece)
            if re.search(r"[.!?]$", piece):
                out.append(Line(start, " ".join(buf), speaker))
                buf, start = [], line.start
    if buf:
        out.append(Line(start, " ".join(buf), speaker))
    return [s for s in out if s.text.strip()]


def load(path: str | Path) -> list[Line]:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    if p.suffix.lower() == ".json":
        data = json.loads(text)
        segs = data["segments"] if isinstance(data, dict) else data
        lines = [Line(float(s["start"]), s["text"].strip(), s.get("speaker", "")) for s in segs]
    elif "-->" in text:
        lines = _cues(text)
    else:
        lines = _plain(text)
    return sentences(lines)
