import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from tests.conftest import VALID_PACKAGE_JSON
from vtm_autopilot import __main__ as cli
from vtm_autopilot import config


def fake_response():
    return SimpleNamespace(
        content=[{"type": "text", "text": VALID_PACKAGE_JSON}], stop_reason="end_turn"
    )


@pytest.fixture
def orchestrator_mocks(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROMPTS_DIR", config.BASE_DIR / "prompts")
    monkeypatch.setattr(config, "LESSONS_FILE", tmp_path / "lessons.md")
    monkeypatch.setattr(config, "BACKLOG_FILE", tmp_path / "backlog.json")
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "state.json")
    mocks = {}
    with (
        patch("vtm_autopilot.ghost.get_recent_posts", return_value=[]) as mocks["posts"],
        patch("vtm_autopilot.ghost.create_draft",
              return_value={"id": "x1", "edit_url": "https://vtm/edit/x1"}) as mocks["draft"],
        patch("vtm_autopilot.generator.generate", return_value=fake_response()) as mocks["generate"],
        patch("vtm_autopilot.generator.revise", return_value=fake_response()) as mocks["revise"],
        patch("vtm_autopilot.editor_gate.review",
              return_value={"verdict": "APPROVED", "hinweise": []}) as mocks["gate"],
        patch("vtm_autopilot.briefing.send_briefing") as mocks["briefing"],
    ):
        yield mocks


class TestDryRun:
    def test_no_side_effects(self, orchestrator_mocks, tmp_path, capsys):
        assert cli.run(dry_run=True) == 0
        orchestrator_mocks["draft"].assert_not_called()
        orchestrator_mocks["briefing"].assert_not_called()
        assert not (tmp_path / "state.json").exists()
        assert not (tmp_path / "backlog.json").exists()
        out = capsys.readouterr().out
        assert "DRY-RUN" in out
        assert "Allianz migriert Bestandssystem" in out
        assert "APPROVED" in out


class TestFullRun:
    def test_approved_path(self, orchestrator_mocks, tmp_path):
        assert cli.run() == 0
        orchestrator_mocks["draft"].assert_called_once()
        orchestrator_mocks["revise"].assert_not_called()
        orchestrator_mocks["briefing"].assert_called_once()
        assert json.loads((tmp_path / "state.json").read_text())["last_success"]
        backlog_entries = json.loads((tmp_path / "backlog.json").read_text())
        assert [e["thema"] for e in backlog_entries] == ["InsurTech-Funding"]

    def test_rejected_triggers_exactly_one_revision(self, orchestrator_mocks):
        orchestrator_mocks["gate"].return_value = {
            "verdict": "REJECTED", "hinweise": ["Zu kurz"]
        }
        assert cli.run() == 0
        orchestrator_mocks["revise"].assert_called_once()
        orchestrator_mocks["gate"].assert_called_once()  # kein zweites Gate
        orchestrator_mocks["draft"].assert_called_once()

    def test_daily_lock_skips_second_run(self, orchestrator_mocks):
        assert cli.run() == 0
        assert cli.run() == 0
        orchestrator_mocks["draft"].assert_called_once()

    def test_force_overrides_lock(self, orchestrator_mocks):
        assert cli.run() == 0
        assert cli.run(force=True) == 0
        assert orchestrator_mocks["draft"].call_count == 2


class TestErrorPath:
    def test_error_sends_notification_and_exits_nonzero(self, orchestrator_mocks):
        orchestrator_mocks["generate"].side_effect = RuntimeError("API kaputt")
        with patch("vtm_autopilot.briefing.send_error") as mock_error:
            assert cli.main(["run", "--force"]) == 1
        mock_error.assert_called_once()
