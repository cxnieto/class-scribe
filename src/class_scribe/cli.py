import argparse
import sys
from datetime import date
from pathlib import Path

from .extract import extract, topics
from .notes import ics, markdown, page
from .transcript import load

AUDIO = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".mp4", ".mkv", ".webm", ".mov"}


def _tick(done: float) -> None:
    if sys.stderr.isatty():
        print(f"\r{done:4.0%}", end="\r", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="class-scribe", description="Notes, tasks and dates from a class or meeting.")
    p.add_argument("input", help="recording (.mp3, .m4a, .mp4...) or transcript (.vtt, .srt, .txt, .json)")
    p.add_argument("--date", type=date.fromisoformat, default=date.today(), help="day of the class (YYYY-MM-DD)")
    p.add_argument("--title", help="title for the notes")
    p.add_argument("-o", "--out", help="notes file: .html or .md (default: print Markdown)")
    p.add_argument("--ics", help="write deadlines to this calendar file")
    p.add_argument("--model", help="also ask a local Ollama model, e.g. qwen2.5:7b")
    p.add_argument("--whisper", default="small", help="faster-whisper model for recordings (default: small)")
    p.add_argument("--language", help="language of the recording, e.g. es")
    a = p.parse_args(argv)
    src = Path(a.input)
    if not src.exists():
        print(f"error: {src} not found", file=sys.stderr)
        return 2
    if src.suffix.lower() in AUDIO:
        from .transcribe import to_vtt, transcribe

        keep = src.with_suffix(".partial.jsonl")
        if keep.exists():
            print("going on from where the last transcription was cut", file=sys.stderr)
        try:
            lines = transcribe(str(src), a.whisper, a.language, keep=keep, tick=_tick)
        except RuntimeError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        src.with_suffix(".vtt").write_text(to_vtt(lines), encoding="utf-8")
        keep.unlink(missing_ok=True)
        print(f"transcript → {src.with_suffix('.vtt')}", file=sys.stderr)
    else:
        lines = load(src)
    items = extract(lines, a.date)
    if a.model:
        from .llm import extract as by_model
        from .llm import merge

        try:
            found, rejected = by_model(lines, a.date, a.model)
            items = merge(items, found)
            if rejected:
                print(f"{rejected} model answers rejected: no such sentence or kind", file=sys.stderr)
        except OSError as e:
            print(f"model skipped: {e}", file=sys.stderr)
    title = a.title or src.stem.replace("_", " ").replace("-", " ").capitalize()
    tops = topics(lines)
    if a.out and a.out.endswith(".html"):
        media = src.name if src.suffix.lower() in AUDIO else ""
        Path(a.out).write_text(page(title, a.date, items, tops, media), encoding="utf-8")
    elif a.out:
        Path(a.out).write_text(markdown(title, a.date, items, tops), encoding="utf-8")
    else:
        print(markdown(title, a.date, items, tops))
    if a.ics:
        Path(a.ics).write_text(ics(title, items), encoding="utf-8", newline="")
    if a.out:
        print(f"{len(items)} items → {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
