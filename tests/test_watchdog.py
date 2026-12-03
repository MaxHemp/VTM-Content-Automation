import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from vtm_autopilot.watchdog import check, evaluate, main


def now(day=4, hour=7, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=ZoneInfo("Europe/Berlin"))


def success(day=4):
    return {"last_success": f"2026-12-{day:02}", "last_completed_at": now(day, 6, 20).isoformat()}


def attempt(status, day=4, hour=6, minute=0):
    return {"started_at": now(day, hour, minute).isoformat(), "status": status}


@pytest.mark.parametrize("data,expected", [
    ({}, "missed_run"),
    (success(), "healthy"),
    (success(3), "missed_run"),
    ({"last_success": "2026-12-04"}, "legacy_unverified"),
    ({"attempt": attempt("running")}, "overdue_run"),
    ({"attempt": attempt("failed")}, "failed_run"),
    ({"attempt": attempt("failed"), "pending": {"date": "2026-12-04"}}, "pending_delivery"),
    ({"pending": {"date": "2026-12-03"}}, "pending_delivery"),
    ({"pending": {"date": "garbage"}}, "invalid_state"),
    ({"attempt": {"status": "running"}}, "invalid_state"),
    ({"last_success": "2026-12-05"}, "invalid_state"),
    ([], "invalid_state"),
])
def test_status(data, expected):
    assert evaluate(data, now()) == (expected, "2026-12-04")


def test_grace_period_uses_previous_due_day():
    assert evaluate(success(3), now(hour=6, minute=25)) == ("healthy", "2026-12-03")


def test_running_within_grace():
    assert evaluate({"attempt": attempt("running")}, now(hour=6, minute=20))[0] == "running"


def test_weekly_schedule():
    assert evaluate(success(), now(day=5), time(6), 45, {4}) == ("healthy", "2026-12-04")


def test_corrupt_file(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{bad")
    assert check(p, now())[0] == "invalid_state"


def test_missing_file(tmp_path):
    assert check(tmp_path / "absent", now())[0] == "missed_run"


def test_cli_read_only_and_nonzero(tmp_path, capsys):
    p = tmp_path / "state.json"
    p.write_text("{}")
    assert main(["--state", str(p)]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "missed_run"
    assert p.read_text() == "{}"
