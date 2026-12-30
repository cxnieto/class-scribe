"""Optional: a local model reads the transcript and points at sentences. It can only point, not write.

Every item must name a sentence by its number. The date is read from that sentence by the same parser as the
rules, so the model cannot invent a deadline, and an owner must appear in the sentence or be its speaker.
"""

import json
import re
import urllib.request

from .dates import find_dates, plain
from .extract import Item
from .transcript import Line

KINDS = {"task", "evaluation", "decision", "important", "question"}
PROMPT = """Below is a transcript of a class or meeting, one numbered sentence per line.
List the sentences that contain: a task someone has to do ("task"), an exam, quiz, presentation or deadline with
a date ("evaluation"), a decision the group made ("decision"), something the teacher stresses as important or as
coming in the exam ("important"), or a real question someone asked ("question").
Answer only JSON: {{"items": [{{"id": 12, "kind": "task", "owner": "name or empty"}}]}}.
Leave out small talk and things already done.

{lines}"""


def _ask(prompt: str, model: str, host: str) -> list[dict]:
    body = json.dumps(
        {"model": model, "prompt": prompt, "stream": False, "format": "json",
         "options": {"temperature": 0, "num_predict": 800}}
    ).encode()  # fmt: skip
    req = urllib.request.Request(f"{host}/api/generate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        reply = re.sub(r"^.*</think>", "", json.loads(r.read())["response"], flags=re.DOTALL)
    try:
        items = json.loads(reply).get("items")
    except (ValueError, AttributeError):  # cut by num_predict, or not an object: the rules still have their items
        return []
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def extract(
    lines: list[Line],
    day,
    model: str = "qwen2.5:7b",
    host: str = "http://localhost:11434",
    chunk: int = 60,
):
    items: list[Item] = []
    rejected = 0
    for start in range(0, len(lines), chunk):
        part = lines[start : start + chunk]
        numbered = "\n".join(
            f"[{start + i}] {(ln.speaker + ': ') if ln.speaker else ''}{ln.text}" for i, ln in enumerate(part)
        )
        for raw in _ask(PROMPT.format(lines=numbered), model, host):
            digits = re.search(r"\d+", str(raw.get("id", "")))
            kind = str(raw.get("kind", "")).strip().lower()
            if not digits:
                rejected += 1
                continue
            idx = int(digits.group())
            if kind not in KINDS or not start <= idx < start + len(part):
                rejected += 1
                continue
            line = lines[idx]
            owner = str(raw.get("owner") or "").strip()
            if owner and plain(owner) not in plain(line.text) and plain(owner) != plain(line.speaker):
                owner = ""
            dates = find_dates(line.text, day)
            due, words = dates[0] if dates else (None, "")
            if kind == "evaluation" and not due:
                kind = "important"
            items.append(
                Item(
                    kind,
                    line.text,
                    line.start,
                    line.stamp,
                    line.speaker,
                    owner,
                    due,
                    words,
                )
            )
    seen, out = set(), []
    for it in items:
        if (it.kind, it.start, it.text) not in seen:
            seen.add((it.kind, it.start, it.text))
            out.append(it)
    return out, rejected


def merge(rules: list[Item], model: list[Item]) -> list[Item]:
    """Union of both, one item per sentence and kind. The rules' owner wins when both have one."""
    out = {(it.kind, re.sub(r"\s+", " ", it.text)): it for it in model}
    for it in rules:
        out[(it.kind, re.sub(r"\s+", " ", it.text))] = it
    return sorted(out.values(), key=lambda it: it.start)
