"""Chefredakteur-Gate: zweiter API-Call mit frischem Kontext, ohne Web-Tool."""

import logging

import anthropic

from . import config
from .parser import ParserError, extract_json

log = logging.getLogger(__name__)

GATE_MAX_TOKENS = 1500


def build_gate_input(title: str, excerpt: str, html: str) -> str:
    return f"TITEL: {title}\n\nEXCERPT: {excerpt}\n\nARTIKEL (HTML):\n{html}"


def parse_verdict(raw: str) -> dict:
    """Robustes Parsing der Gate-Antwort. Bei kaputtem JSON: APPROVED mit Log-Warnung,
    damit ein defektes Gate den Lauf nie blockiert."""
    try:
        data = extract_json(raw)
    except ParserError:
        log.warning("Gate-Antwort nicht parsebar, werte als APPROVED: %s", raw[:200])
        return {"verdict": "APPROVED", "hinweise": [], "parse_error": True}
    verdict = str(data.get("verdict", "")).strip().upper()
    if verdict not in ("APPROVED", "REJECTED"):
        log.warning("Unbekanntes Gate-Verdict %r, werte als APPROVED", verdict)
        return {"verdict": "APPROVED", "hinweise": [], "parse_error": True}
    hinweise = data.get("hinweise") or []
    if not isinstance(hinweise, list):
        hinweise = [str(hinweise)]
    return {"verdict": verdict, "hinweise": [str(h) for h in hinweise[:3]]}


def review(title: str, excerpt: str, html: str) -> dict:
    """Prüft den Artikel gegen prompts/gate.md. Rückgabe: {"verdict": ..., "hinweise": [...]}."""
    system_prompt = (config.PROMPTS_DIR / "gate.md").read_text(encoding="utf-8")
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=float(config.API_TIMEOUT))
    log.info("Starte Chefredakteur-Gate (Modell %s)", config.GATE_MODEL)
    response = client.messages.create(
        model=config.GATE_MODEL,
        max_tokens=GATE_MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": build_gate_input(title, excerpt, html)}],
    )
    raw = "".join(
        getattr(block, "text", "") for block in response.content
        if getattr(block, "type", None) == "text"
    )
    result = parse_verdict(raw)
    log.info("Gate-Ergebnis: %s (%d Hinweise)", result["verdict"], len(result["hinweise"]))
    return result
