"""Themen-Backlog: verworfene Kandidaten früherer Läufe in backlog.json."""

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config

log = logging.getLogger(__name__)


def _today() -> date:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date()


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        log.warning("backlog.json ungültig, starte mit leerer Liste")
        return []


def _entry_date(entry: dict) -> date | None:
    try:
        return date.fromisoformat(str(entry.get("datum", ""))[:10])
    except ValueError:
        return None


def _fresh(entries: list[dict], today: date) -> list[dict]:
    cutoff = today - timedelta(days=config.BACKLOG_MAX_AGE_DAYS)
    result = []
    for e in entries:
        d = _entry_date(e)
        if d is not None and d >= cutoff:
            result.append(e)
    return result


def load(path: Path | None = None) -> list[dict]:
    """Kandidaten der letzten 14 Tage."""
    path = path or config.BACKLOG_FILE
    return _fresh(_read(path), _today())


def update(neue_kandidaten: list[dict], gewaehltes_thema: str, path: Path | None = None) -> list[dict]:
    """Neue Kandidaten anhängen, gewähltes Thema entfernen, Verfall + 15er-Kappung anwenden."""
    path = path or config.BACKLOG_FILE
    today = _today()
    entries = _fresh(_read(path), today)

    chosen = (gewaehltes_thema or "").strip().lower()
    if chosen:
        entries = [e for e in entries if str(e.get("thema", "")).strip().lower() != chosen]

    existing = {str(e.get("thema", "")).strip().lower() for e in entries}
    for k in neue_kandidaten or []:
        thema = str(k.get("thema", "")).strip()
        if not thema or thema.lower() == chosen or thema.lower() in existing:
            continue
        entries.append(
            {
                "thema": thema,
                "begruendung": k.get("begruendung", ""),
                "score": k.get("score", 0),
                "quelle_url": k.get("quelle_url", ""),
                "datum": k.get("datum") or today.isoformat(),
            }
        )
        existing.add(thema.lower())

    if len(entries) > config.BACKLOG_MAX_ENTRIES:
        entries.sort(key=lambda e: e.get("score", 0), reverse=True)
        entries = entries[: config.BACKLOG_MAX_ENTRIES]

    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("Backlog aktualisiert: %d Einträge", len(entries))
    return entries


def as_markdown(entries: list[dict]) -> str:
    """Backlog als Markdown-Liste für den Prompt, oder „(leer)"."""
    if not entries:
        return "(leer)"
    lines = []
    for e in entries:
        lines.append(
            f"- {e.get('thema', '?')} (Score {e.get('score', '?')}, vom {e.get('datum', '?')}): "
            f"{e.get('begruendung', '')}"
        )
    return "\n".join(lines)
