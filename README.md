# class-scribe

Give it the recording or the transcript of a class or a meeting and it gives back what you would otherwise rewatch it for: tasks and who owns them, exam and delivery dates, decisions, what the teacher stressed, and the questions people asked. Each item links to its minute. Deadlines go to a calendar file. Spanish first, English works too. Runs on your computer.

![Notes for a database class](docs/notes.png)

```
pip install -e ".[audio]"          # audio needs faster-whisper; transcripts don't
class-scribe clase.m4a --date 2026-12-23 -o notas.html --ics fechas.ics
class-scribe reunion.vtt --date 2026-12-23
```

Reads recordings (`.mp3`, `.m4a`, `.wav`, `.mp4`, `.webm`...), transcripts from Zoom, Teams, Meet or YouTube (`.vtt`, `.srt`), Whisper JSON and plain text with or without `[mm:ss] Name:` prefixes. The HTML page plays the recording from the minute you click.

## How it works

1. **Transcribe** (recordings only) with faster-whisper on the CPU. The transcript is saved next to the file as `.vtt`.
2. **Sentences.** Caption lines cut sentences in pieces. They are joined back, keeping the minute each sentence started and who said it.
3. **Dates** are resolved against the day of the class: "el viernes", "el lunes de la próxima semana", "en dos semanas", "pasado mañana", "15 de enero", "by Friday".
4. **Rules** find tasks ("tienen que", "les dejo de tarea", "lo suben antes del..."), commitments ("yo me encargo", "Luis va a..."), exams with a date, decisions, warnings ("esto viene en el examen", "ojo con eso") and questions. They skip what is not a task: "no tienen que entregar nada", "ya entregaron", plans for the class itself ("hoy vamos a terminar...").
5. **Model (optional).** `--model qwen2.5:7b` asks a local model through Ollama which sentences hold an item. It can only point at sentence numbers: it cannot write the text, the date comes from the same date parser, and an owner must appear in the sentence or be its speaker. Its items are added to the rules' items.
6. **Output**: Markdown or an HTML page, and an `.ics` file with every dated task and exam, for Google Calendar, Outlook or Apple Calendar.

## Results

Six annotated transcripts in `evals/`: two classes, two meetings and a stand-up in English written before tuning, plus a class and a client meeting written **after** the rules were final and never used to change them.

| | Written before tuning | Held out |
|---|---:|---:|
| Items found | 27 of 27 | **6 of 11** |
| Items found that were not in the answers | 3 | 1 |
| Dates right | 10 of 10 | 3 of 3 |
| Owners right | 6 of 6 | 0 of 1 |

The first run on the tuned set found 19 of 27. I changed the rules until it found all of them, and the held-out set shows what that is worth: about half. The held-out class says "me traen resueltos los problemas" and "eso lo pregunto siempre", which no rule I wrote expects. That gap is why the model step exists.

**With real models** (`evals/llm_eval.py` and `evals/asr_eval.py`, GitHub Actions): results pending. The audio test speaks every transcript with espeak-ng and transcribes it with faster-whisper before scoring. A synthetic voice is much cleaner than a classroom, so it shows that the pipeline survives recognition errors, not how it does in a noisy room.

## Limits

- Six transcripts is a small test, and I wrote all of them.
- Owners are found only when the sentence names them or the speaker commits in first person. "Tú encárgate" is not caught.
- Whisper on the CPU takes a few minutes per hour of audio with `small`. Use `base` for speed.
- Check dates against the recording before you trust them: one misheard word moves a deadline.

## Development

```
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest -q
python evals/run_evals.py
```

## License

MIT
