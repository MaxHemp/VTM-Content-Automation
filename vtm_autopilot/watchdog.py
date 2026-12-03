"""Read-only, offline editorial watchdog; independent of the publishing process."""

import argparse
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def stamp():
    return datetime.now(timezone.utc).isoformat()


def parse_stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("missing timezone")
    return dt


def evaluate(data, now, scheduled=time(6), grace_minutes=45, weekdays=range(7)):
    """Return (status, expected date), using only metadata, never article content."""
    if now.tzinfo is None or grace_minutes < 0 or not weekdays:
        raise ValueError("invalid monitoring configuration")
    day = now.date()
    while day.weekday() not in weekdays or now < (
        datetime.combine(day, scheduled, now.tzinfo) + timedelta(minutes=grace_minutes)
    ):
        day -= timedelta(days=1)
    expected = day.isoformat()
    if not isinstance(data, dict):
        return "invalid_state", expected
    try:
        success = data.get("last_success")
        if success is not None:
            date.fromisoformat(success)
        completed = data.get("last_completed_at")
        if completed is not None and parse_stamp(completed) > now:
            return "invalid_state", expected
        attempt = data.get("attempt")
        pending = data.get("pending")
        if pending is not None:
            if not isinstance(pending, dict):
                return "invalid_state", expected
            pending_day = date.fromisoformat(pending["date"])
            if pending_day > now.date():
                return "invalid_state", expected
        if attempt is not None:
            if not isinstance(attempt, dict):
                return "invalid_state", expected
            started = parse_stamp(attempt["started_at"])
            elapsed = (now - started).total_seconds()
            if elapsed < 0 or attempt["status"] not in ("running", "failed", "finished"):
                return "invalid_state", expected
            if attempt["status"] == "running":
                if elapsed >= grace_minutes * 60 or (
                    started.astimezone(now.tzinfo).date() <= day
                    and success != expected and now.date() == day
                ):
                    return "overdue_run", expected
                return "running", expected
            if attempt["status"] == "failed":
                return ("pending_delivery" if pending is not None else "failed_run"), expected
        if pending is not None:
            return "pending_delivery", expected
        if success is not None and success > now.date().isoformat():
            return "invalid_state", expected
        if success is not None and success >= expected:
            return ("healthy" if completed is not None else "legacy_unverified"), expected
        return "missed_run", expected
    except (KeyError, TypeError, ValueError, OverflowError):
        return "invalid_state", expected


def check(path, now, scheduled=time(6), grace_minutes=45, weekdays=range(7)):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        data = None
    return evaluate(data, now, scheduled, grace_minutes, weekdays)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--state", type=Path, default=Path(__file__).resolve().parent.parent / "state.json")
    cli.add_argument("--timezone", default="Europe/Berlin")
    cli.add_argument("--scheduled", type=time.fromisoformat, default=time(6))
    cli.add_argument("--grace-minutes", type=int, default=45)
    cli.add_argument("--weekdays", default="0,1,2,3,4,5,6", help="0=Monday, 6=Sunday")
    args = cli.parse_args(argv)
    try:
        days = {int(x) for x in args.weekdays.split(",")}
        if not days or not days <= set(range(7)) or not 1 <= args.grace_minutes <= 720 or args.scheduled.tzinfo is not None:
            raise ValueError("invalid schedule")
        now = datetime.now(ZoneInfo(args.timezone))
        status, expected = check(args.state, now, args.scheduled, args.grace_minutes, days)
    except (ValueError, KeyError) as exc:
        cli.error(str(exc))
    print(json.dumps({"status": status, "expected_date": expected, "checked_at": now.isoformat()}))
    return 0 if status in ("healthy", "running") else 1


if __name__ == "__main__":
    raise SystemExit(main())
