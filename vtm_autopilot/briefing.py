"""Morgen-Briefing per SMTP-Mail und/oder Webhook, plus Fehler-Benachrichtigung."""

import logging
import smtplib
import traceback
from email.mime.text import MIMEText

import requests

from . import config

log = logging.getLogger(__name__)


class BriefingError(Exception):
    """Versand des Briefings fehlgeschlagen."""


def build_briefing_text(package: dict, gate_result: dict, revised: bool, draft: dict | None) -> str:
    """Plaintext-Briefing mit allen Lauf-Ergebnissen."""
    gate_line = gate_result.get("verdict", "?")
    if gate_result.get("hinweise"):
        gate_line += "\nHinweise:\n" + "\n".join(f"  - {h}" for h in gate_result["hinweise"])
    if revised:
        gate_line += "\n(Artikel wurde nach Revision übernommen)"

    sources = package.get("sources") or []
    source_lines = "\n".join(
        f"  - {s.get('titel', '?')} ({s.get('datum', '?')}): {s.get('url', '')}" for s in sources
    ) or "  (keine)"

    excerpt = package.get("excerpt", "")
    edit_url = draft["edit_url"] if draft else "(kein Draft angelegt — Dry-Run)"
    asset_lines = "\n".join(f"  - {role}: {item['url']}" for role, item in (draft or {}).get("assets", {}).items()) or "(noch nicht geprüft)"
    backlog_count = len(package.get("verworfene_kandidaten") or [])

    parts = [
        f"TITEL: {package.get('title', '')}",
        f"FOCUS-KEYWORD: {package.get('focus_keyword', '')}",
        "",
        f"THEMENWAHL: {package.get('themenwahl_begruendung', '')}",
        "",
        f"CHEFREDAKTEUR-GATE: {gate_line}",
        "",
        f"EXCERPT ({len(excerpt)} Zeichen): {excerpt}",
        "",
        "LINKEDIN-POST:",
        package.get("linkedin_post", ""),
        "",
        "NEWSLETTER-ABSATZ:",
        package.get("newsletter_absatz", ""),
        "",
        "QUELLEN:",
        source_lines,
        "",
        f"REVIEW-NOTIZEN: {package.get('review_notizen', '') or '(keine)'}",
        f"NEUE BACKLOG-KANDIDATEN: {backlog_count}",
        "",
        f"GHOST-EDIT-URL: {edit_url}",
        f"ASSETS:\n{asset_lines}",
        "",
        "Der Artikel liegt als DRAFT in Ghost und wartet auf Freigabe.",
    ]
    return "\n".join(parts)


def _send_email(subject: str, text: str) -> None:
    msg = MIMEText(text, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = config.BRIEFING_FROM
    msg["To"] = config.BRIEFING_TO
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as server:
        server.starttls()
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASS)
        refused = server.sendmail(config.BRIEFING_FROM, [config.BRIEFING_TO], msg.as_string())
        if refused:
            raise BriefingError("SMTP recipient refused")
    log.info("Briefing-Mail an %s versendet", config.BRIEFING_TO)


def _send_webhook(subject: str, text: str) -> None:
    resp = requests.post(
        config.MAXBOT_WEBHOOK_URL, json={"subject": subject, "text": text}, timeout=30, allow_redirects=False
    )
    if not 200 <= resp.status_code < 300:
        raise BriefingError(f"Webhook antwortete {resp.status_code}: {resp.text[:200]}")
    log.info("Briefing-Webhook versendet (%d)", resp.status_code)


def configured_channels() -> tuple[str, ...]:
    channel = config.BRIEFING_CHANNEL.lower()
    if channel == "both":
        return ("email", "webhook")
    if channel in ("email", "webhook"):
        return (channel,)
    raise BriefingError("Unbekannter BRIEFING_CHANNEL")


def send_channel(channel: str, subject: str, text: str) -> None:
    if channel == "email":
        _send_email(subject, text)
    elif channel == "webhook":
        _send_webhook(subject, text)
    else:
        raise BriefingError(f"Unbekannter Versandkanal: {channel}")


def send(subject: str, text: str) -> None:
    """Versand über die in BRIEFING_CHANNEL konfigurierten Kanäle."""
    channel = config.BRIEFING_CHANNEL.lower()
    errors = []
    if channel in ("email", "both"):
        try:
            _send_email(subject, text)
        except Exception as exc:  # noqa: BLE001 — Fehler sammeln, zweiten Kanal nicht blockieren
            errors.append(f"E-Mail: {exc}")
    if channel in ("webhook", "both"):
        try:
            _send_webhook(subject, text)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Webhook: {exc}")
    if channel not in ("email", "webhook", "both"):
        raise BriefingError(f"Unbekannter BRIEFING_CHANNEL: {config.BRIEFING_CHANNEL}")
    if errors:
        raise BriefingError("; ".join(errors))


def send_briefing(package: dict, gate_result: dict, revised: bool, draft: dict | None) -> None:
    subject = f"VTM Draft: {package.get('title', '')}"
    send(subject, build_briefing_text(package, gate_result, revised, draft))


def send_error(exc: BaseException) -> None:
    """Fehler-Benachrichtigung über denselben Kanal; darf selbst nie werfen."""
    tb = "".join(traceback.format_exception(exc))
    if len(tb) > 3000:
        tb = tb[:1500] + "\n[...gekürzt...]\n" + tb[-1500:]
    text = f"Der VTM-Autopilot-Lauf ist fehlgeschlagen.\n\n{type(exc).__name__}: {exc}\n\n{tb}"
    try:
        send("VTM Autopilot FEHLER", text)
    except Exception:  # noqa: BLE001
        log.exception("Fehler-Benachrichtigung konnte nicht versendet werden")
