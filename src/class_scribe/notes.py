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
DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
CSS = files(__package__).joinpath("notes.css").read_text(encoding="utf-8")


def day_label(d: date) -> str:
    return f"{DAYS[d.weekday()]} {d:%d/%m}"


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
        out += ["## Temas", ""] + [f"- [{int(t) // 60}:{int(t) % 60:02d}] {text}" for t, text in topics] + [""]
    return "\n".join(out)


def page(title: str, day: date, items: list[Item], topics: list[tuple[float, str]], media: str = "") -> str:
    sections = []
    for kind in ORDER:
        group = sorted((i for i in items if i.kind == kind), key=lambda i: (i.due or date.max, i.start))
        if not group:
            continue
        rows = "".join(
            f'<li><button class="t" data-t="{it.start:.0f}">{it.stamp}</button> {html.escape(it.text)}'
            + (f' <span class="due">{day_label(it.due)}</span>' if it.due else "")
            + (f' <span class="who">{html.escape(it.owner)}</span>' if it.owner else "")
            + "</li>"
            for it in group
        )
        sections.append(
            f'<section class="{kind}"><h2>{TITLES[kind]} <small>{len(group)}</small></h2><ul>{rows}</ul></section>'
        )
    tl = "".join(
        f'<li><button class="t" data-t="{t:.0f}">{int(t) // 60}:{int(t) % 60:02d}</button> {html.escape(x)}</li>'
        for t, x in topics
    )
    player = f'<audio id="player" controls src="{html.escape(media)}"></audio>' if media else ""
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main><h1>{html.escape(title)}</h1>
<p class="dim">{day:%d/%m/%Y} · {len(items)} puntos encontrados</p>{player}
{"".join(sections) or '<p class="dim">No se encontraron tareas, fechas ni decisiones.</p>'}
{f"<section><h2>Temas</h2><ul>{tl}</ul></section>" if tl else ""}
<p class="dim">Revisa el audio en los minutos marcados antes de fiarte de una fecha.</p></main>
<script>const p=document.getElementById("player");
document.addEventListener("click",e=>{{const b=e.target.closest(".t");
if(b&&p){{p.currentTime=+b.dataset.t;p.play();}}}});
</script></body></html>"""


def uid(title: str, it: Item) -> str:
    """The same event always gets the same id, so importing the file again updates it and does not copy it."""
    return hashlib.sha256(f"{title}|{it.start:.0f}|{it.text}".encode()).hexdigest()[:24]


def ics(title: str, items: list[Item]) -> str:
    """All-day events for every item with a date. Works in Google Calendar, Outlook and Apple Calendar."""
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    rows = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//class-scribe//ES", "CALSCALE:GREGORIAN"]
    for it in (i for i in items if i.due and i.kind in ("task", "evaluation")):
        text = it.text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        rows += [
            "BEGIN:VEVENT",
            f"UID:{uid(title, it)}@class-scribe",
            f"DTSTAMP:{now}",
            f"DTSTART;VALUE=DATE:{it.due:%Y%m%d}",
            f"SUMMARY:{text[:70]}",
            f"DESCRIPTION:{title} · minuto {it.stamp}\\n{text}",
            "END:VEVENT",
        ]
    rows.append("END:VCALENDAR")
    return "\r\n".join(rows) + "\r\n"
