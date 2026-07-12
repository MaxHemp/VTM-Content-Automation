"""Tageslock: state.json merkt sich das Datum des letzten erfolgreichen Laufs."""

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config

log = logging.getLogger(__name__)


def _today_iso() -> str:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date().isoformat()


def already_ran_today(path: Path | None = None) -> bool:
    path = path or config.STATE_FILE
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return data.get("last_success") == _today_iso()


def mark_success(path: Path | None = None) -> None:
    path = path or config.STATE_FILE
    path.write_text(
        json.dumps({"last_success": _today_iso()}, indent=2) + "\n", encoding="utf-8"
    )
    log.info("Tageslock gesetzt für %s", _today_iso())
