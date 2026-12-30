import io
import json
import os
import subprocess
import sys
import wave
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from class_scribe import llm
from class_scribe.cli import main
from class_scribe.dates import find_dates
from class_scribe.extract import Item, extract
from class_scribe.llm import merge
from class_scribe.notes import ics, page
from class_scribe.transcribe import _kept, transcribe
from class_scribe.transcript import Line, load, sentences

EVALS = Path(__file__).parents[1] / "evals" / "transcripts"
DAY = date(2026, 12, 23)


def test_dates_relative_to_the_class():
    assert find_dates("Entreguen el viernes", DAY)[0][0] == date(2026, 12, 25)
    assert find_dates("el examen es el lunes de la próxima semana", DAY)[0][0] == date(2026, 12, 28)
    assert find_dates("en dos semanas presentan", DAY)[0][0] == date(2027, 1, 6)
    assert find_dates("el 15 de enero es el parcial", DAY)[0][0] == date(2027, 1, 15)
    assert find_dates("pasado mañana", DAY)[0][0] == date(2026, 12, 25)
    assert find_dates("Send it by Friday", DAY)[0][0] == date(2026, 12, 25)


def test_readers_keep_time_and_speaker():
    vtt = load(EVALS / "clase_bd.vtt")
    assert vtt[0].speaker == "Profesora" and vtt[0].stamp == "0:05"
    srt = load(EVALS / "clase_programacion.srt")
    assert srt[-1].start == 312.5
    txt = load(EVALS / "reunion_equipo.txt")
    assert next(t for t in txt if t.speaker == "Luis").start == 15


def test_caption_pieces_become_sentences():
    lines = sentences(
        [Line(1, "Para el jueves tienen que leer"), Line(3, "el capítulo siete. Y el lab"), Line(5, "lo suben.")]
    )
    assert [s.text for s in lines] == ["Para el jueves tienen que leer el capítulo siete.", "Y el lab lo suben."]
    assert lines[0].start == 1


def test_tasks_exams_and_traps():
    items = extract(load(EVALS / "clase_bd.vtt"), DAY)
    kinds = {(i.kind, i.due) for i in items}
    assert ("evaluation", date(2026, 12, 28)) in kinds and ("task", date(2027, 1, 15)) in kinds
    texts = " ".join(i.text for i in items if i.kind == "task")
    assert "no tienen que entregar" not in texts and "Ya entregaron" not in texts


def test_owners():
    items = extract(load(EVALS / "reunion_equipo.txt"), DAY)
    owners = {i.owner for i in items if i.kind == "task"}
    assert {"Luis", "Carla", "Ana"} <= owners


def test_merge_keeps_one_per_sentence():
    a = extract([Line(0, "Hay que leer el capítulo dos para el viernes.")], DAY)
    b = extract([Line(0, "Hay que leer el capítulo dos para el viernes.")], DAY)
    assert len(merge(a, b)) == 1


def test_ics_has_the_deadlines():
    cal = ics("BD", extract(load(EVALS / "clase_bd.vtt"), DAY))
    assert cal.count("BEGIN:VEVENT") == 3 and "DTSTART;VALUE=DATE:20261228" in cal and cal.endswith("\r\n")


def test_cli(tmp_path, capsys):
    out, cal = tmp_path / "n.html", tmp_path / "d.ics"
    assert main([str(EVALS / "clase_bd.vtt"), "--date", "2026-12-23", "-o", str(out), "--ics", str(cal)]) == 0
    assert "Exámenes y entregas" in out.read_text(encoding="utf-8") and cal.exists()
    assert main([str(EVALS / "reunion_equipo.txt"), "--date", "2026-12-23"]) == 0
    assert "Decisiones" in capsys.readouterr().out
    assert main([str(tmp_path / "missing.vtt")]) == 2


def test_whisper_json(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"segments": [{"start": 4.0, "text": "Hay que entregar el informe el viernes."}]}))
    (item,) = extract(load(p), DAY)
    assert item.kind == "task" and item.due == date(2026, 12, 25) and item.stamp == "0:04"


def test_wav_without_ffmpeg(tmp_path, monkeypatch):
    import wave

    import numpy as np

    from class_scribe import transcribe

    p = tmp_path / "a.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes((np.sin(np.arange(22050) / 10) * 10000).astype(np.int16).tobytes())
    monkeypatch.setattr(transcribe.shutil, "which", lambda _: None)
    audio = transcribe.load_audio(str(p))
    assert audio.dtype == np.float32 and abs(len(audio) - 16000) <= 1


def test_impossible_dates_and_fractions_are_not_dates():
    day = date(2026, 12, 23)
    for text in ("entreguen el 31 de noviembre", "usen 3/15 de la muestra", "agreguen 1/2 taza", "el 15/13"):
        assert find_dates(text, day) == [], text
    assert find_dates("entreguen el 15/1", day)[0][0] == date(2027, 1, 15)
    assert find_dates("el 29 de febrero", date(2028, 3, 1)) == []


def test_calendar_ids_do_not_change_between_runs():
    code = (
        "from datetime import date; from class_scribe.extract import Item; from class_scribe.notes import ics;"
        "print([r for r in ics('BD', [Item('task', 'x', 5, '0:05', due=date(2027, 1, 8))]).split() if 'UID' in r])"
    )
    runs = {
        subprocess.run(
            [sys.executable, "-c", code], env=os.environ | {"PYTHONHASHSEED": seed}, capture_output=True, text=True
        ).stdout
        for seed in ("1", "2")
    }
    assert len(runs) == 1 and "UID" in runs.pop()


def test_a_loaded_model_is_reused(tmp_path):
    class Loaded:
        def transcribe(self, audio, language, vad_filter):
            return [type("S", (), {"start": 0.0, "end": 1.0, "text": "Hola a todos."})()], None

    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(b"\0\0" * 1600)
    assert transcribe(str(path), Loaded())[0].text == "Hola a todos."


def test_a_transcription_that_was_cut_goes_on(tmp_path):
    path, keep = tmp_path / "a.wav", tmp_path / "a.partial.jsonl"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(2 * 16000 * 10))
    asked = []

    class Whisper:
        def __init__(self, dies_after=None):
            self.dies_after = dies_after

        def transcribe(self, audio, language, vad_filter):
            asked.append(len(audio) / 16000)

            def pieces():
                for k in range(int(len(audio) / 16000 / 2)):
                    if k == self.dies_after:
                        raise KeyboardInterrupt
                    second = 10 - len(audio) / 16000 + k * 2
                    yield SimpleNamespace(start=k * 2.0, end=k * 2.0 + 2, text=f" Frase {second:.0f}.")

            return pieces(), None

    whole = transcribe(str(path), Whisper())
    with pytest.raises(KeyboardInterrupt):
        transcribe(str(path), Whisper(dies_after=3), keep=keep)
    # The computer went off while it wrote a line.
    with keep.open("a", encoding="utf-8") as f:
        f.write('{"start": 6.0, "en')
    seen = []
    assert transcribe(str(path), Whisper(), keep=keep, tick=seen.append) == whole
    assert asked == [10, 10, 4] and seen == [0.8, 1.0]
    # With another language what was kept is no use.
    transcribe(str(path), Whisper(), language="es", keep=keep)
    assert asked[-1] == 10


def test_a_cut_at_any_byte_loses_at_most_the_last_line(tmp_path):
    about, keep = {"size": 1}, tmp_path / "k"
    pieces = [{"start": k, "end": k + 1, "text": "Mañana, señal número"} for k in range(3)]
    whole = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in [about, *pieces]).encode()
    last = whole[:-1].rfind(b"\n") + 1
    for cut in range(last, len(whole) + 1):
        keep.write_bytes(whole[:cut])
        kept = _kept(keep, about)
        assert kept[:2] == pieces[:2] and len(kept) >= 2
        # What comes next starts on its own line.
        assert keep.read_bytes().endswith(b"\n") and _kept(keep, about) == kept


def test_a_class_without_deadlines_still_has_a_page():
    assert "No se encontraron" in page("BD", DAY, [], [])
    assert "Usen índices" in page("BD", DAY, [Item("important", "Usen índices", 5, "0:05")], [])


def test_the_calendar_follows_the_standard():
    text = "Entregar el informe; con portada, índice y bibliografía\nen la plataforma antes de la medianoche"
    cal = ics("Física, II", [Item("task", text, 5, "0:05", due=date(2027, 1, 8))])
    assert all(len(line.encode()) <= 75 for line in cal.split("\r\n")) and "\n" not in cal.replace("\r\n", "")
    whole = cal.replace("\r\n ", "")
    assert "DESCRIPTION:Física\\, II · minuto 0:05\\nEntregar el informe\\; con portada\\, índice" in whole


@pytest.mark.parametrize(
    ("reply", "found"),
    [
        ('<think>{"items": []}</think>{"items": [{"id": 0, "kind": "important"}, "x"]}', 1),
        ('{"items": [{"id": 0, "ki', 0),
        ("[1]", 0),
        ('{"items": 3}', 0),
    ],
)
def test_a_strange_reply_does_not_lose_the_class(monkeypatch, reply, found):
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: io.BytesIO(json.dumps({"response": reply}).encode()))
    assert len(llm.extract([Line(0, "Prof", "Esto va en el examen")], DAY)[0]) == found
