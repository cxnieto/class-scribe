"""Annotated transcripts: what the rules find, what they miss, what they add, and whether dates are right."""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from class_scribe.dates import plain  # noqa: E402
from class_scribe.extract import extract  # noqa: E402
from class_scribe.transcript import load  # noqa: E402

HERE = Path(__file__).parent / "transcripts"
HELD_OUT = Path(__file__).parent / "heldout"


def contains(key: str, text: str, fuzzy: bool) -> bool:
    if not fuzzy:
        return plain(key) in plain(text)
    words = [w for w in plain(key).split() if len(w) > 2]
    have = set(plain(text).replace(",", " ").replace(".", " ").split())
    return sum(w in have for w in words) >= 0.7 * len(words)


def score(items, expected, fuzzy: bool = False) -> dict:
    found = due_ok = due_total = owner_ok = owner_total = 0
    used = set()
    misses = []
    for e in expected:
        key = plain(e["contains"])
        match = next(
            (i for i, it in enumerate(items) if it.kind == e["kind"] and key in plain(it.text) and i not in used), None
        )
        if match is None:
            misses.append(f"{e['kind']}: {e['contains']}")
            continue
        used.add(match)
        found += 1
        it = items[match]
        if "due" in e:
            due_total += 1
            due_ok += it.due is not None and it.due.isoformat() == e["due"]
        if "owner" in e:
            owner_total += 1
            owner_ok += it.owner == e["owner"]
    extra = [f"{it.kind}: {it.text}" for i, it in enumerate(items) if i not in used]
    return {"expected": len(expected), "found": found, "extra": extra, "misses": misses,
            "dates": [due_ok, due_total], "owners": [owner_ok, owner_total]}  # fmt: skip


def run(folder: Path = HERE, finder=extract, reader=load, fuzzy: bool = False) -> dict:
    rows = {}
    for ann in sorted(folder.glob("*.json")):
        meta = json.loads(ann.read_text(encoding="utf-8"))
        src = next(p for p in folder.glob(ann.stem + ".*") if p.suffix != ".json")
        rows[ann.stem] = score(finder(reader(src), date.fromisoformat(meta["day"])), meta["expected"], fuzzy)
    total = {k: sum(r[k] for r in rows.values()) for k in ("expected", "found")}
    extra = sum(len(r["extra"]) for r in rows.values())
    dates = [sum(r["dates"][i] for r in rows.values()) for i in (0, 1)]
    owners = [sum(r["owners"][i] for r in rows.values()) for i in (0, 1)]
    return {
        "items_found": f"{total['found']}/{total['expected']}",
        "extra_items": extra,
        "dates_right": f"{dates[0]}/{dates[1]}",
        "owners_right": f"{owners[0]}/{owners[1]}",
        "per_transcript": rows,
    }


if __name__ == "__main__":
    result = {"tuned": run(), "held_out": run(HELD_OUT)}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    (Path(__file__).parent / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
