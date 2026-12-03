"""Durable run checkpoint and single-host process lock (Linux/POSIX)."""

import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config


def _today_iso() -> str:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date().isoformat()


class StateError(RuntimeError):
    pass


def read(path: Path | None = None) -> dict:
    path = path or config.STATE_FILE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state must be an object")
        if "pending" in data and not isinstance(data["pending"], dict):
            raise ValueError("invalid pending run")
        return data
    except (ValueError, OSError) as exc:
        raise StateError("Invalid/unreadable state; investigate before rerunning") from exc


def save(data: dict, path: Path | None = None) -> None:
    """Replace atomically; never truncate the previous checkpoint."""
    path = path or config.STATE_FILE
    fd, name = tempfile.mkstemp(prefix=".vtm-state-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def locked():
    """Serialize normal runs and delivery retries on the same host/filesystem."""
    import fcntl

    path = config.STATE_FILE.with_suffix(".lock")
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise StateError("Another editorial run is active") from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def already_ran_today(path: Path | None = None) -> bool:
    return read(path).get("last_success") == _today_iso()


def mark_success(path: Path | None = None) -> None:
    data = read(path)
    if "pending" in data:
        raise StateError("Cannot mark an unfinished run successful")
    data["last_success"] = _today_iso()
    save(data, path)
