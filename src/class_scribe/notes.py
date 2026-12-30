"""Notes as Markdown, a self-contained HTML page, and an .ics file so deadlines land in the calendar."""

import hashlib
import html
from datetime import UTC, date, datetime
from importlib.resources import files

from .extract import Item

TITLES = {
    "evaluation": "Exámenes y entregas",
    "task": "Tareas y pendientes",
    "decision": "Decisiones",
    "important": "Lo que remarcaron",
    "question": "Preguntas",
}
ORDER = list(TITLES)
HEIGHT = {"evaluation": 34, "task": 28, "decision": 28, "important": 20, "question": 12}
DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
CSS = files(__package__).joinpath("notes.css").read_text(encoding="utf-8")


def day_label(d: date) -> str:
    return f"{DAYS[d.weekday()]} {d:%d/%m}"


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _when(it: Item) -> str:
    return f" — **{day_label(it.due)}** ({it.due_words})" if it.due else ""


def markdown(title: str, day: date, items: list[Item], topics: list[tuple[float, str]]) -> str:
    out = [f"# {title}", "", f"{day:%d/%m/%Y}", ""]
    for kind in ORDER:
        group = [i for i in items if i.kind == kind]
        if not group:
            continue
        out += [f"## {TITLES[kind]}", ""]
        for it in sorted(group, key=lambda i: (i.due or date.max, i.start)):
            who = f" · {it.owner}" if it.owner else ""
            out.append(f"- [{it.stamp}] {it.text}{_when(it)}{who}")
        out.append("")
    if topics:
        out += ["## Temas", ""] + [f"- [{clock(t)}] {text}" for t, text in topics] + [""]
    return "\n".join(out)


def page(title: str, day: date, items: list[Item], topics: list[tuple[float, str]], media: str = "") -> str:
    def stamp(t: float, text: str) -> str:
        # Without the recording there is nothing to play, so the minute is only text.
        tag, extra = ("button", f' data-t="{t:.0f}" title="Escuchar desde aquí"') if media else ("span", "")
        return f'<{tag} class="t"{extra}>{text}</{tag}>'

    end = max([i.start for i in items] + [t for t, _ in topics] + [1.0]) * 1.03
    sections, marks = [], []
    for kind in ORDER:
        group = sorted((i for i in items if i.kind == kind), key=lambda i: (i.due or date.max, i.start))
        rows = []
        for n, it in enumerate(group):
            row = f"{kind}-{n}"
            rows.append(
                f'<li id="{row}">{stamp(it.start, it.stamp)}<span>{html.escape(it.text)}</span>'
                + (f'<span class="due">{day_label(it.due)}</span>' if it.due else "")
                + (f'<span class="who">Lo hace {html.escape(it.owner)}</span>' if it.owner else "")
                + "</li>"
            )
            hint = html.escape(f"{it.stamp} · {it.text}")
            marks.append(
                f'<button class="{kind}" style="left:{it.start / end:.2%};--h:{HEIGHT[kind]}px" data-go="{row}" '
                f'title="{hint}" aria-label="{hint}"></button>'
            )
        if rows:
            sections.append(
                f'<section class="{kind}"><h2>{TITLES[kind]} <small>{len(rows)}</small></h2>'
                f"<ul>{''.join(rows)}</ul></section>"
            )
    if topics:
        rows = "".join(f"<li>{stamp(t, clock(t))}<span>{html.escape(x)}</span></li>" for t, x in topics)
        sections.append(f'<section class="topics"><h2>De qué se habló</h2><ul>{rows}</ul></section>')
    ahead = sorted(
        (i for i in items if i.due and i.due >= day and i.kind in ("evaluation", "task")), key=lambda i: i.due
    )
    first = "".join(
        f'<p class="next">Lo primero que vence<b>{day_label(i.due)}</b>{html.escape(i.text)}</p>' for i in ahead[:1]
    )
    line = (
        f'<div class="line"><div class="track">{"".join(marks)}</div>'
        f'<div class="ends"><span>0:00</span><span>Cada marca es algo que se dijo. Tócala para verlo.</span>'
        f"<span>{clock(end)}</span></div></div>"
    )
    count = "1 punto encontrado" if len(items) == 1 else f"{len(items)} puntos encontrados"
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main><h1>{html.escape(title)}</h1>
<p class="dim">{day:%d/%m/%Y}, {count}</p>{first}{line if marks else ""}
{f'<audio id="player" controls src="{html.escape(media)}"></audio>' if media else ""}
{"" if items else '<p class="dim">No se encontraron tareas, fechas ni decisiones.</p>'}{"".join(sections)}
<footer>Antes de fiarte de una fecha, escucha ese minuto de la grabación.</footer></main>
<script>const p=document.getElementById("player");
document.addEventListener("click",e=>{{const t=e.target.closest("button.t"),m=e.target.closest("[data-go]");
if(t&&p){{p.currentTime=+t.dataset.t;p.play();}}
if(m)location.hash=m.dataset.go;}});
</script></body></html>"""


def uid(title: str, it: Item) -> str:
    """The same event always gets the same id, so importing the file again updates it and does not copy it."""
    return hashlib.sha256(f"{title}|{it.start:.0f}|{it.text}".encode()).hexdigest()[:24]


def _escape(text: str) -> str:
    for a, b in (("\\", "\\\\"), (",", "\\,"), (";", "\\;"), ("\r", ""), ("\n", "\\n")):
        text = text.replace(a, b)
    return text


def _fold(line: str) -> str:
    """RFC 5545: no line has more than 75 bytes. The rest goes on in another one that starts with a space."""
    parts, now = [], b""
    for raw in (c.encode() for c in line):
        if len(now) + len(raw) > (74 if parts else 75):
            parts.append(now)
            now = b""
        now += raw
    return "\r\n ".join(p.decode() for p in [*parts, now])


def ics(title: str, items: list[Item]) -> str:
    """All-day events for every item with a date. Works in Google Calendar, Outlook and Apple Calendar."""
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    rows = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//class-scribe//ES", "CALSCALE:GREGORIAN"]
    for it in (i for i in items if i.due and i.kind in ("task", "evaluation")):
        rows += [
            "BEGIN:VEVENT",
            f"UID:{uid(title, it)}@class-scribe",
            f"DTSTAMP:{now}",
            f"DTSTART;VALUE=DATE:{it.due:%Y%m%d}",
            f"SUMMARY:{_escape(it.text[:70])}",
            f"DESCRIPTION:{_escape(f'{title} · minuto {it.stamp}' + chr(10) + it.text)}",
            "END:VEVENT",
        ]
    rows.append("END:VCALENDAR")
    return "\r\n".join(map(_fold, rows)) + "\r\n"
