"""Extraktion und Validierung des JSON-Pakets aus einer Anthropic-Antwort."""

import json
import logging

log = logging.getLogger(__name__)

REQUIRED_FIELDS = [
    "title",
    "html",
    "excerpt",
    "tags",
    "sources",
    "linkedin_post",
    "newsletter_absatz",
    "themenwahl_begruendung",
    "focus_keyword",
]
OPTIONAL_FIELDS = ["verworfene_kandidaten", "review_notizen"]

EXCERPT_MAX = 300
TITLE_WARN = 70


class ParserError(Exception):
    """Antwort konnte nicht als gültiges Artikel-Paket geparst werden."""


def last_text_block(content: list) -> str:
    """Liefert den Text des LETZTEN text-Blocks (davor liegen Tool-Use-/Search-Blöcke)."""
    texts = []
    for block in content:
        btype = block.get("type") if isinstance(block, dict) else getattr(block, "type", None)
        if btype == "text":
            text = block.get("text") if isinstance(block, dict) else getattr(block, "text", "")
            texts.append(text)
    if not texts:
        raise ParserError("Antwort enthält keinen Text-Block")
    return texts[-1]


def extract_json(raw: str) -> dict:
    """Entfernt eventuelle ```-Fences und parst das JSON zwischen erstem { und letztem }."""
    text = raw.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ParserError(f"Kein JSON-Objekt gefunden. Rohtext (Anfang): {raw[:400]}")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ParserError(f"JSON ungültig ({exc}). Rohtext (Anfang): {raw[:400]}") from exc


def validate_package(data: dict, raw: str = "") -> dict:
    """Prüft Pflichtfelder, kappt Excerpt hart auf 300 Zeichen, loggt zu lange Titel."""
    missing = [f for f in REQUIRED_FIELDS if f not in data or data[f] in (None, "")]
    if missing:
        raise ParserError(
            f"Pflichtfelder fehlen: {', '.join(missing)}. Rohtext (Anfang): {raw[:400]}"
        )
    if len(data["excerpt"]) > EXCERPT_MAX:
        log.warning("Excerpt > %d Zeichen, wird gekappt", EXCERPT_MAX)
        data["excerpt"] = data["excerpt"][:EXCERPT_MAX]
    if len(data["title"]) > TITLE_WARN:
        log.warning("Titel hat %d Zeichen (> %d): %s", len(data["title"]), TITLE_WARN, data["title"])
    for f in OPTIONAL_FIELDS:
        data.setdefault(f, [] if f == "verworfene_kandidaten" else "")
    return data


def parse_response(content: list) -> dict:
    """Kompletter Weg: letzter Text-Block → JSON → validiertes Paket."""
    raw = last_text_block(content)
    data = extract_json(raw)
    return validate_package(data, raw)
