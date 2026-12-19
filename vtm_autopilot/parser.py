"""Extraktion und Validierung des JSON-Pakets aus einer Anthropic-Antwort."""

import html
import json
import logging
import re
import unicodedata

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


class TitleRuleError(ParserError):
    """Deterministic title-rule violations that can enter the normal revision loop."""

    def __init__(self, hints: list[str]):
        self.hints = hints
        super().__init__("; ".join(hints))


# Deliberately conservative heuristics: the editorial gate also evaluates meaning.
# Word boundaries prevent false positives such as "Obwohl", "Wichtig" or "Wiege".
_QUESTION_START = re.compile(
    r"^(?:wie|warum|wieso|weshalb|weswegen|wodurch|woran|womit|wofür|wozu|"
    r"worauf|worüber|wovon|was|wer|wen|wem|wessen|wann|wo|woher|wohin|"
    r"welch(?:e[smnr]?|er|es)?|ob|inwiefern|inwieweit)\b",
    re.IGNORECASE,
)
_VERB_START = re.compile(
    r"^(?:ist|sind|war|waren|wird|werden|wurde|wurden|wäre|wären|"
    r"kann|können|könnte|könnten|muss|müssen|müsste|müssten|"
    r"soll|sollen|sollte|sollten|darf|dürfen|dürfte|dürften|"
    r"hat|haben|hätte|hätten|braucht|brauchen|lohnt|bringt|spart|senkt|"
    r"steigert|hilft|gelingt|droht|funktioniert|verändert|ersetzt|löst|"
    r"scheitert|bedeutet|geht|kommt|bleibt|macht|schützt|taugt|rechnet|"
    r"gilt|setzt|bietet|klappt|reicht|reichen)\b",
    re.IGNORECASE,
)
_OPEN_QUESTION = re.compile(
    r"\b(?:frage(?:n)?(?:\s+(?:bleibt|ist|lautet))?|fragt?\s+sich|fragen\s+sich|"
    r"(?:noch\s+)?(?:offen|ungeklärt|unklar|ungewiss)(?:\s+(?:ist|bleibt))?|"
    r"bleibt\s+(?:offen|ungeklärt|unklar|ungewiss)|"
    r"es\s+ist\s+(?:offen|ungeklärt|unklar|ungewiss))\s*[,;:]\s*"
    r"(?:ob|wie|warum|was|wer|wann|wo|welch\w*|wieso|weshalb|inwiefern|inwieweit)\b",
    re.IGNORECASE,
)
_ELLIPTICAL_QUESTION = re.compile(
    r"^(?:fluch\s+oder\s+segen|chance\s+oder\s+risiko|hype\s+oder\s+realität|"
    r"sinn\s+oder\s+unsinn|zukunft\s+oder\s+hype)[.!…]*$",
    re.IGNORECASE,
)
_TITLE_SEGMENTS = re.compile(r"[:;]|\s+[–—-]\s+|[.!]\s+")


def title_rule_violation(value: object) -> str | None:
    """Return a reason for a detectable question; None is NOT semantic approval."""
    if not isinstance(value, str) or not value.strip():
        return "ist kein nichtleerer Text"
    normalized = unicodedata.normalize("NFKC", html.unescape(value))
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    normalized = " ".join(normalized.split())
    if not normalized:
        return "ist kein nichtleerer Text"
    if any(c in normalized for c in "?؟‽⁇⁈⁉"):
        return "enthält ein Fragezeichen"
    if _OPEN_QUESTION.search(normalized):
        return "enthält eine indirekte, offene Frage"
    for part in _TITLE_SEGMENTS.split(normalized):
        part = part.strip(" \"'„“”‚‘’«»([{*-")
        if _QUESTION_START.match(part):
            return "beginnt einen Titelteil mit einer Frageform"
        if _VERB_START.match(part):
            return "beginnt einen Titelteil mit einer möglichen Entscheidungsfrage"
        if _ELLIPTICAL_QUESTION.fullmatch(part):
            return "enthält eine offene Alternativfrage"
    return None


def validate_titles(data: dict) -> None:
    """Check article and every proposed title; never silently strip or rewrite."""
    hints = []
    reason = title_rule_violation(data.get("title"))
    if reason:
        hints.append(f"TITEL {reason}. Formuliere eine konkrete Antwort, Lösung, These "
                     "oder einen Diskussionsansatz als Aussage; kein bloßes Entfernen von Satzzeichen.")
    candidates = data.get("verworfene_kandidaten", [])
    if not isinstance(candidates, list):
        hints.append("THEMENVORSCHLÄGE müssen eine Liste von Kandidaten mit konkretem Arbeitstitel sein.")
    else:
        invalid = []
        for i, candidate in enumerate(candidates, 1):
            value = candidate.get("thema") if isinstance(candidate, dict) else None
            reason = title_rule_violation(value)
            if reason:
                invalid.append(f"{i} ({reason})")
        if invalid:
            hints.append("THEMENVORSCHLÄGE " + ", ".join(invalid) +
                         ": jeden Arbeitstitel als konkrete Antwort, Lösung, These oder "
                         "Diskussionsansatz ohne Frageform formulieren.")
    if hints:
        raise TitleRuleError(hints)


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


def validate_package(data: dict, raw: str = "", *, check_title_rules: bool = True) -> dict:
    """Validate shape and titles; orchestration can defer title checks to its revision gate."""
    if not isinstance(data, dict):
        raise ParserError("Artikel-Paket muss ein JSON-Objekt sein")
    missing = [f for f in REQUIRED_FIELDS if f not in data or data[f] in (None, "")]
    if missing:
        raise ParserError(
            f"Pflichtfelder fehlen: {', '.join(missing)}. Rohtext (Anfang): {raw[:400]}"
        )
    if len(data["excerpt"]) > EXCERPT_MAX:
        log.warning("Excerpt > %d Zeichen, wird gekappt", EXCERPT_MAX)
        data["excerpt"] = data["excerpt"][:EXCERPT_MAX]
    if isinstance(data["title"], str) and len(data["title"]) > TITLE_WARN:
        log.warning("Titel hat %d Zeichen (> %d): %s", len(data["title"]), TITLE_WARN, data["title"])
    for f in OPTIONAL_FIELDS:
        data.setdefault(f, [] if f == "verworfene_kandidaten" else "")
    if check_title_rules:
        validate_titles(data)
    return data


def parse_response(content: list, *, check_title_rules: bool = True) -> dict:
    """Kompletter Weg: letzter Text-Block → JSON → validiertes Paket."""
    raw = last_text_block(content)
    data = extract_json(raw)
    return validate_package(data, raw, check_title_rules=check_title_rules)
