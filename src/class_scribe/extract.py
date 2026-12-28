"""Find the parts of a class or meeting that people come back for: tasks, exams, decisions, warnings, questions."""

import re
from dataclasses import dataclass, field
from datetime import date

from .dates import find_dates, plain
from .transcript import Line

TASK = (
    "tienen que", "tiene que", "deben ", "deberan", "hay que", "les toca", "les dejo", "de tarea",
    "para la proxima clase",
    "entreguen", "envien", "manden", "suban", "lean ", "traigan", "estudien", "practiquen", "investiguen", "preparen",
    "completen", "hagan ", "resuelvan", "revisen", "voy a enviar", "voy a mandar", "va a enviar", "va a mandar",
    "me encargo", "se encarga", "queda en", "quedo en", "yo envio", "yo mando", "les envio", "les mando", "subo ",
    "we need to", "need to", "action item", "will send", "i'll send", "can you", "make sure", "please send", "todo:",
)  # fmt: skip
EVALUATION = {
    "examen": "exam", "parcial": "exam", "exam": "exam", "midterm": "exam", "quiz": "quiz", "prueba corta": "quiz",
    "presentacion": "presentation", "exposicion": "presentation", "presentation": "presentation",
    "proyecto final": "project", "entrega del proyecto": "project", "deadline": "deadline", "fecha limite": "deadline",
}  # fmt: skip
DECISION = (
    "decidimos", "quedamos en que", "acordamos", "se decidio", "vamos a usar", "nos quedamos con", "queda aprobado",
    "we decided", "let's go with", "we agreed", "agreed to",
)  # fmt: skip
IMPORTANT = (
    "importante", "ojo con", "no olviden", "viene en el examen", "va para el examen", "entra en el examen",
    "recuerden que", "tengan en cuenta", "keep in mind", "on the exam", "don't forget",
)  # fmt: skip
TASK_VERB = re.compile(
    r"\b(entreg|sub[ae]n|subir|envi[ae]n|enviar|mand[ae]n|mandar|lean|leer|prepar|traig|estudi|practi|resuelv|complet"
    r"|hag[ae]n|investig|revis|termin|escrib|confirm|send|finish|review|update|submit|write|read)\w*"
)
COMMIT = re.compile(
    r"\b(yo puedo|puedo revisar|puedo hacer|lo hago|lo confirmo|lo reviso|lo mando|lo envio|me toca|i can do|i can take"
    r"|i'll take|i can look|i'll do|i'll handle|i'll check)\b"
)
PAST = re.compile(r"\b(ya|fue|ayer|yesterday|last week|la semana pasada)\b")
NOT_A_TASK = (
    "no tienen que",
    "no hay que",
    "no deben",
    "no es necesario",
    "don't need to",
    "no need to",
)
OWNER = re.compile(r"\b([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)\s+(?:va a|se encarga|queda en|will|is going to)\b")
FIRST_PERSON = re.compile(
    r"\b(yo me encargo|me encargo|yo envio|yo mando|voy a enviar|voy a mandar|les envio|les mando|i'll|i will)\b"
)


@dataclass
class Item:
    kind: str
    text: str
    start: float
    stamp: str
    speaker: str = ""
    owner: str = ""
    due: date | None = None
    due_words: str = ""
    tags: list[str] = field(default_factory=list)


def _has(t: str, words) -> list[str]:
    return [w for w in words if w in t]


def extract(lines: list[Line], day: date) -> list[Item]:
    items: list[Item] = []
    for line in lines:
        t = plain(line.text) + " "
        dates = find_dates(line.text, day)
        due, words = dates[0] if dates else (None, "")
        evaluation = sorted({v for k, v in EVALUATION.items() if k in t})
        negated = _has(t, NOT_A_TASK)
        owner_named = OWNER.search(line.text)
        asked = line.text.rstrip().endswith("?")
        plan_for_now = re.search(r"\b(vamos a|we're going to|we are going to)\b", t)
        task = not negated and bool(
            _has(t, TASK)
            or (COMMIT.search(t) and not asked)
            or (owner_named and TASK_VERB.search(t))
            or (due and TASK_VERB.search(t) and not asked and not plan_for_now and not PAST.search(t))
        )
        common = dict(
            text=line.text,
            start=line.start,
            stamp=line.stamp,
            speaker=line.speaker,
            due=due,
            due_words=words,
        )
        is_evaluation = bool(evaluation) and bool(due or re.search(r"\b(sera|es el|va a ser|is on)\b", t))
        if is_evaluation:
            items.append(Item("evaluation", tags=evaluation, **common))
        elif task:
            owner = ""
            if owner_named:
                owner = owner_named.group(1)
            elif (FIRST_PERSON.search(t) or COMMIT.search(t)) and line.speaker:
                owner = line.speaker
            items.append(Item("task", owner=owner, **common))
        if _has(t, DECISION) and not line.text.rstrip().endswith("?"):
            items.append(Item("decision", **common))
        if _has(t, IMPORTANT) and not is_evaluation:
            items.append(Item("important", **common))
        if line.text.rstrip().endswith("?") and len(line.text.split()) > 3:
            items.append(Item("question", **common))
    return items


GREETING = re.compile(
    r"^(hola|buen[oa]s (dias|tardes|noches)|buenas|bienvenid|hello|hi|good (morning|afternoon|evening)|welcome)\b"
)


def topics(lines: list[Line], gap: float = 120.0) -> list[tuple[float, str]]:
    """Where the talk moves on: a long silence or a phrase like 'ahora vamos a' or 'next topic'."""
    cues = (
        "ahora vamos a",
        "pasemos a",
        "siguiente tema",
        "el siguiente punto",
        "vamos con",
        "next topic",
        "moving on",
    )
    out, last, waiting = [], None, False
    for line in lines:
        t = plain(line.text)
        waiting |= last is None or line.start - last > gap or any(c in t for c in cues)
        last = line.start
        # A greeting or a question does not say what the talk is about: the next sentence does.
        if waiting and not GREETING.match(t) and not line.text.rstrip().endswith("?"):
            out.append((line.start, line.text if len(line.text) <= 90 else line.text[:89].rsplit(" ", 1)[0] + "…"))
            waiting = False
    return out
