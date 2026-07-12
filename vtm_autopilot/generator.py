"""Haupt-Call an die Anthropic Messages API: Prompt-Assembly, Web-Search, Korrekturschleife."""

import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import anthropic

from . import config

log = logging.getLogger(__name__)

LESSONS_HEADER = "LESSONS AUS FRÜHEREN LÄUFEN (unbedingt beachten)"

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]

REVISION_TEMPLATE = (
    "Der Chefredakteur hat den Artikel abgelehnt. Hinweise:\n{hinweise}\n"
    "Überarbeite den Artikel entsprechend und gib erneut ausschließlich "
    "das vollständige JSON-Objekt aus."
)


class GeneratorError(Exception):
    """Haupt-Call lieferte keine verwertbare Antwort (z. B. Refusal)."""


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=float(config.API_TIMEOUT))


def _create_message(client: anthropic.Anthropic, **kwargs):
    """Messages-Call; für Fable-Modelle mit Server-seitigem Refusal-Fallback.

    Claude Fable 5 kann Anfragen per Safety-Classifier ablehnen (stop_reason
    "refusal"). Der Fallback lässt dieselbe Anfrage dann auf FALLBACK_MODEL
    weiterlaufen, statt den Tageslauf scheitern zu lassen."""
    if config.MODEL.startswith("claude-fable") and config.FALLBACK_MODEL:
        return client.beta.messages.create(
            betas=["server-side-fallback-2026-06-01"],
            fallbacks=[{"model": config.FALLBACK_MODEL}],
            **kwargs,
        )
    return client.messages.create(**kwargs)


def check_refusal(response) -> None:
    """Wirft GeneratorError, wenn die gesamte Modell-Kette abgelehnt hat."""
    if getattr(response, "stop_reason", None) == "refusal":
        details = getattr(response, "stop_details", None)
        raise GeneratorError(
            f"Modell hat die Anfrage abgelehnt (stop_reason=refusal, details={details})"
        )


def heute_string(now: datetime | None = None) -> str:
    """Deutsches Datum, z. B. „Sonntag, 12. Juli 2026" — unabhängig vom System-Locale."""
    now = now or datetime.now(ZoneInfo(config.TIMEZONE))
    return f"{WOCHENTAGE[now.weekday()]}, {now.day}. {MONATE[now.month - 1]} {now.year}"


def artikel_liste(posts: list[dict]) -> str:
    """Markdown-Liste „- Titel — URL" der letzten Ghost-Posts."""
    if not posts:
        return "(keine bisherigen Artikel)"
    return "\n".join(f"- {p.get('title', '?')} — {p.get('url', '')}" for p in posts)


def load_system_prompt() -> str:
    """system.md, ergänzt um lessons.md, falls dort echter Inhalt steht."""
    system = (config.PROMPTS_DIR / "system.md").read_text(encoding="utf-8")
    lessons = read_lessons()
    if lessons:
        system = f"{system.rstrip()}\n\n{LESSONS_HEADER}\n{lessons}"
    return system


def read_lessons() -> str:
    """Inhalt von lessons.md jenseits von Kommentar-/Leerzeilen, sonst leerer String."""
    if not config.LESSONS_FILE.exists():
        return ""
    text = config.LESSONS_FILE.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    lines = [
        line for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return "\n".join(lines).strip()


def build_user_prompt(posts: list[dict], backlog_md: str, now: datetime | None = None) -> str:
    """user.md laden und die drei Platzhalter füllen."""
    template = (config.PROMPTS_DIR / "user.md").read_text(encoding="utf-8")
    return (
        template.replace("{HEUTE}", heute_string(now))
        .replace("{ARTIKEL_LISTE}", artikel_liste(posts))
        .replace("{BACKLOG}", backlog_md)
    )


def _web_search_tool(max_uses: int) -> dict:
    return {"type": "web_search_20250305", "name": "web_search", "max_uses": max_uses}


def generate(user_prompt: str, system_prompt: str):
    """Haupt-Call: ein agentischer Request mit Web-Search-Tool. Gibt die API-Antwort zurück."""
    log.info("Starte Haupt-Call (Modell %s, max. %d Suchen)", config.MODEL, config.MAX_SEARCHES)
    response = _create_message(
        _client(),
        model=config.MODEL,
        max_tokens=config.MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
        tools=[_web_search_tool(config.MAX_SEARCHES)],
    )
    log.info("Haupt-Call fertig (stop_reason=%s)", response.stop_reason)
    check_refusal(response)
    return response


def build_revision_messages(original_user: str, original_response_content, hinweise: list[str]) -> list[dict]:
    """Messages für die Korrekturschleife: Fortsetzung der Original-Konversation."""
    hinweis_liste = "\n".join(f"- {h}" for h in hinweise)
    return [
        {"role": "user", "content": original_user},
        {"role": "assistant", "content": original_response_content},
        {"role": "user", "content": REVISION_TEMPLATE.format(hinweise=hinweis_liste)},
    ]


def revise(original_user: str, original_response_content, hinweise: list[str], system_prompt: str):
    """Genau eine Korrekturschleife in derselben Konversation, max. 2 Nachrecherchen."""
    log.info("Starte Korrekturschleife mit %d Hinweisen", len(hinweise))
    response = _create_message(
        _client(),
        model=config.MODEL,
        max_tokens=config.MAX_TOKENS,
        system=system_prompt,
        messages=build_revision_messages(original_user, original_response_content, hinweise),
        tools=[_web_search_tool(2)],
    )
    log.info("Korrekturschleife fertig (stop_reason=%s)", response.stop_reason)
    check_refusal(response)
    return response
