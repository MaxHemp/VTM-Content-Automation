# vtm-autopilot

Täglicher Content-Autopilot für das VersicherungsTech Magazin (Ghost CMS). Python 3.11+, keine Agent-Frameworks — nur `anthropic`, `requests`, `PyJWT`, `python-dotenv`.

## Architektur

- `vtm_autopilot/__main__.py` — CLI (`run [--dry-run] [--force]`) und Orchestrierung; jeder Fehler führt zu Fehler-Briefing + Exit ≠ 0
- `config.py` — alle Einstellungen aus `.env` mit Defaults; niemals Secrets im Code
- `ghost.py` — Ghost Admin API v5, JWT (HS256, Key-Format `id:secret`, `aud=/admin/`, 5 Min TTL)
- `generator.py` — Haupt-Call (Web-Search-Tool `web_search_20250305`) + Korrekturschleife `revise()` als Fortsetzung derselben Konversation. Für Fable-Modelle läuft der Call mit Server-seitigem Refusal-Fallback auf `FALLBACK_MODEL` (Default `claude-opus-4-8`, Beta `server-side-fallback-2026-06-01`); ein endgültiges `stop_reason: refusal` wirft `GeneratorError`
- `editor_gate.py` — zweiter Call mit frischem Kontext, ohne Web-Tool; bei kaputtem Gate-JSON gilt APPROVED (Gate darf den Lauf nie blockieren)
- `parser.py` — JSON aus dem LETZTEN text-Block extrahieren (davor liegen Tool-Use-Blöcke); Excerpt hart auf 300 Zeichen
- `backlog.py` — `backlog.json`, 14-Tage-Verfall, max. 15 Einträge (niedrigste Scores fliegen zuerst)
- `state.py` — Tageslock über `state.json` (Datum Europe/Berlin)
- `briefing.py` — SMTP (STARTTLS) und/oder Webhook, gesteuert über `BRIEFING_CHANNEL`

## Invarianten (nicht brechen)

- Ghost-Posts entstehen ausschließlich als `status: draft`, nie publish
- Genau EINE Korrekturschleife nach REJECTED, danach kein zweites Gate
- `--dry-run` schreibt nichts: kein Ghost, kein Backlog, kein State, kein Versand
- Prompts liegen in `prompts/` (system.md, user.md, gate.md); Platzhalter `{HEUTE}`, `{ARTIKEL_LISTE}`, `{BACKLOG}` nur in user.md
- `lessons.md`-Inhalt (jenseits von Kommentaren) wird dem System-Prompt angehängt

## Arbeiten im Repo

```bash
python -m pytest tests/ -q        # Tests, komplett ohne Live-API
python -m vtm_autopilot run --dry-run
```

Zeitzone ist überall Europe/Berlin (zoneinfo). Tests, die Datumslogik prüfen, müssen `backlog._today()` bzw. `state._today_iso()` verwenden, nicht `date.today()`.
