"""Chefredakteur-Gate: zweiter API-Call mit frischem Kontext, ohne Web-Tool."""

import json
import logging

import anthropic

from . import config

log = logging.getLogger(__name__)

GATE_MAX_TOKENS = 1500


def build_gate_input(title: str, excerpt: str, html: str, candidates: list[dict] | None = None) -> str:
    titles = [candidate["thema"] for candidate in (candidates or [])]
    return (f"TITEL: {title}\n\nEXCERPT: {excerpt}\n\nARTIKEL (HTML):\n{html}"
            f"\n\nTHEMENVORSCHLÄGE (JSON-Liste, nummeriert ab 1):\n"
            f"{json.dumps(titles, ensure_ascii=False)}")


class GateError(RuntimeError):
    """No valid editorial decision; processing must stop."""


def parse_verdict(raw: str) -> dict:
    """Fail closed on malformed, incomplete or contradictory decisions."""
    if not isinstance(raw, str):
        raise GateError("Gate response is not text")
    value = raw.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if lines[0].lower() not in ("```", "```json") or lines[-1] != "```":
            raise GateError("Invalid gate response fence")
        value = "\n".join(lines[1:-1])
    try:
        def unique_object(pairs):
            obj = {}
            for key, item in pairs:
                if key in obj:
                    raise ValueError("Duplicate JSON key")
                obj[key] = item
            return obj
        data = json.loads(value, object_pairs_hook=unique_object)
    except ValueError as exc:
        raise GateError("Invalid gate JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("verdict"), str):
        raise GateError("Missing or invalid gate verdict")
    verdict = data["verdict"].strip().upper()
    hints = data.get("hinweise")
    if verdict not in ("APPROVED", "REJECTED"):
        raise GateError("Unknown gate verdict")
    if not isinstance(hints, list) or len(hints) > 3 or any(
        not isinstance(h, str) or not h.strip() for h in hints
    ):
        raise GateError("Invalid gate hints")
    if (verdict == "APPROVED" and hints) or (verdict == "REJECTED" and not hints):
        raise GateError("Contradictory or incomplete gate decision")
    return {"verdict": verdict, "hinweise": [h.strip() for h in hints]}


def review(title: str, excerpt: str, html: str, candidates: list[dict] | None = None) -> dict:
    """Prüft den Artikel gegen prompts/gate.md. Rückgabe: {"verdict": ..., "hinweise": [...]}."""
    system_prompt = (config.PROMPTS_DIR / "gate.md").read_text(encoding="utf-8")
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=float(config.API_TIMEOUT))
    log.info("Starte Chefredakteur-Gate (Modell %s)", config.GATE_MODEL)
    response = client.messages.create(
        model=config.GATE_MODEL,
        max_tokens=GATE_MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": build_gate_input(title, excerpt, html, candidates)}],
    )
    if getattr(response, "stop_reason", None) != "end_turn":
        raise GateError("Gate response incomplete or refused")
    raw = "".join(
        getattr(block, "text", "") for block in response.content
        if getattr(block, "type", None) == "text"
    )
    result = parse_verdict(raw)
    log.info("Gate-Ergebnis: %s (%d Hinweise)", result["verdict"], len(result["hinweise"]))
    return result
