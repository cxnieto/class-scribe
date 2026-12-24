"""Dates as people say them in class, resolved against the day of the class: 'el viernes', 'en dos semanas'."""

import re
import unicodedata
from datetime import date, timedelta

DAYS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6,
        "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}  # fmt: skip
MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
          "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12, "january": 1,
          "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8, "september": 9,
          "october": 10, "november": 11, "december": 12}  # fmt: skip
NUMBERS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "ocho": 8, "diez": 10, "quince": 15, "a": 1, "one": 1, "two": 2, "three": 3, "four": 4}  # fmt: skip
DAY = "|".join(DAYS)
MONTH = "|".join(MONTHS)
NUM = r"\d+|" + "|".join(NUMBERS)


def plain(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def _n(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS[word]


def _next_weekday(base: date, wd: int, skip_week: bool) -> date:
    """The coming `wd` after `base` ('el viernes' said on a Friday means next Friday)."""
    ahead = (wd - base.weekday()) % 7 or 7
    return base + timedelta(days=ahead + (7 if skip_week else 0))


def _coming(base: date, day: str, month: int, year: str | None) -> date | None:
    """The date, or next year's if it already passed. None if the calendar has no such day."""
    try:
        d = date(int(year) if year else base.year, month, int(day))
        return d if year or d >= base else date(base.year + 1, d.month, d.day)
    except ValueError:
        return None


def find_dates(text: str, base: date) -> list[tuple[date, str]]:
    """Every date the sentence names, with the words that named it."""
    t = plain(text)
    found: list[tuple[int, date, str]] = []

    def add(m, d):
        if d is None:
            return
        found.append(
            (
                m.start(),
                d,
                text[m.start() : m.end()] if len(text) == len(t) else m.group(0),
            )
        )

    for m in re.finditer(rf"\b(\d{{1,2}}) de ({MONTH})(?: de (\d{{4}}))?", t):
        add(m, _coming(base, m.group(1), MONTHS[m.group(2)], m.group(3)))
    for m in re.finditer(rf"\b({MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?\b", t):
        add(m, _coming(base, m.group(2), MONTHS[m.group(1)], None))
    # "3/15" and "1/2 taza" are fractions. Without a year, a date needs a word before that announces it.
    for m in re.finditer(
        r"(\b(?:el|dia|del|al|es|hasta|fecha|on|by|is|due)\s+)?\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", t
    ):
        if m.group(1) or m.group(4):
            add(m, _coming(base, m.group(2), int(m.group(3)), m.group(4)))
    for m in re.finditer(r"\b(pasado manana|day after tomorrow)\b", t):
        add(m, base + timedelta(days=2))
    for m in re.finditer(r"(?<!pasado )\b(manana|tomorrow)\b(?! por la| en la)", t):
        add(m, base + timedelta(days=1))
    for m in re.finditer(r"\b(hoy|today)\b", t):
        add(m, base)
    weekday = (
        rf"\b(?:el |este |next |this |on )?(proximo |siguiente |next )?({DAY})"
        r"( (?:de la )?(?:proxima|siguiente) semana| que viene)?\b"
    )
    for m in re.finditer(weekday, t):
        if m.group(3) and "semana" in m.group(3):
            add(
                m,
                base - timedelta(days=base.weekday()) + timedelta(days=7 + DAYS[m.group(2)]),
            )
        else:
            add(m, _next_weekday(base, DAYS[m.group(2)], False))
    for m in re.finditer(rf"\b(?:en|dentro de|in) ({NUM}) (dias?|semanas?|days?|weeks?)\b", t):
        k = _n(m.group(1)) * (7 if m.group(2).startswith(("semana", "week")) else 1)
        add(m, base + timedelta(days=k))
    for m in re.finditer(r"\b(la proxima semana|la semana que viene|next week)\b", t):
        if not any(abs(s - m.start()) < 30 for s, _, _ in found):
            add(m, _next_weekday(base, 0, False))
    found.sort()
    out, seen = [], set()
    for _, d, words in found:
        if d not in seen:
            seen.add(d)
            out.append((d, words))
    return out
