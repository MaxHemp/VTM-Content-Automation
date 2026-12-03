"""Konfiguration aus .env / Umgebungsvariablen mit Defaults. Keine Secrets im Code."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Projekt-Root = Verzeichnis oberhalb des Pakets
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "")
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


# Anthropic
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MODEL = os.getenv("MODEL", "claude-fable-5")
GATE_MODEL = os.getenv("GATE_MODEL", "claude-sonnet-4-6")
# Refusal-Fallback für Fable-Modelle (leer = deaktiviert)
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "claude-opus-4-8")
MAX_SEARCHES = _int("MAX_SEARCHES", 12)
MAX_TOKENS = _int("MAX_TOKENS", 20000)
API_TIMEOUT = _int("API_TIMEOUT", 600)

# Ghost
GHOST_API_URL = os.getenv("GHOST_API_URL", "https://versicherungstech-magazin.de").rstrip("/")
GHOST_ADMIN_API_KEY = os.getenv("GHOST_ADMIN_API_KEY", "")

# Briefing
BRIEFING_CHANNEL = os.getenv("BRIEFING_CHANNEL", "email")  # email | webhook | both
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
BRIEFING_FROM = os.getenv("BRIEFING_FROM", "info@versicherungstech-magazin.de")
BRIEFING_TO = os.getenv("BRIEFING_TO", "info@versicherungstech-magazin.de")
MAXBOT_WEBHOOK_URL = os.getenv("MAXBOT_WEBHOOK_URL", "")

# Zeitzone
TIMEZONE = "Europe/Berlin"

# Pfade
PROMPTS_DIR = BASE_DIR / "prompts"
LESSONS_FILE = BASE_DIR / "lessons.md"
BACKLOG_FILE = BASE_DIR / "backlog.json"
STATE_FILE = BASE_DIR / "state.json"
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "autopilot.log"

# Backlog-Regeln
BACKLOG_MAX_AGE_DAYS = 14
BACKLOG_MAX_ENTRIES = 15

ASSET_DIR = Path(os.getenv("VTM_ASSET_DIR", str(BASE_DIR / "asset-staging")))

# Separate trusted design registry; never written by the article/asset generator.
VISUAL_MASTER_DIR = Path(os.getenv("VTM_VISUAL_MASTER_DIR", str(BASE_DIR / "visual-masters")))
