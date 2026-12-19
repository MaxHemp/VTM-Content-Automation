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
    monkeypatch.setattr(config, "BRIEFING_CHANNEL", "email")
    mocks = {}
    cover = {"name": "cover.png", "bytes": b"test", "sha256": "abc", "alt": "Motiv", "caption": "KI-generiert", "mime": "image/png"}
    with (
        patch("vtm_autopilot.assets.validate", return_value={r: cover for r in ("cover", "linkedin", "newsletter")}) as mocks["assets"],
        patch("vtm_autopilot.ghost.upload_image", return_value="https://vtm.example/cover.png") as mocks["upload"],
        patch("vtm_autopilot.ghost.get_recent_posts", return_value=[]) as mocks["posts"],
        patch("vtm_autopilot.ghost.create_draft",
              return_value={"id": "x1", "edit_url": "https://vtm/edit/x1"}) as mocks["draft"],
        patch("vtm_autopilot.generator.generate", return_value=fake_response()) as mocks["generate"],
        patch("vtm_autopilot.generator.revise", return_value=fake_response()) as mocks["revise"],
        patch("vtm_autopilot.editor_gate.review",
              return_value={"verdict": "APPROVED", "hinweise": []}) as mocks["gate"],
        patch("vtm_autopilot.briefing.send_channel") as mocks["briefing"],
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
        assert [e["thema"] for e in backlog_entries] == ["InsurTech-Funding setzt tragfähige Geschäftsmodelle voraus"]

    def test_rejected_triggers_exactly_one_revision(self, orchestrator_mocks):
        orchestrator_mocks["gate"].side_effect = [
            {"verdict": "REJECTED", "hinweise": ["Zu kurz"]},
            {"verdict": "APPROVED", "hinweise": []},
        ]
        assert cli.run() == 0
        orchestrator_mocks["revise"].assert_called_once()
        assert orchestrator_mocks["gate"].call_count == 2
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


def test_failed_delivery_retries_without_draft_or_generation(orchestrator_mocks, tmp_path):
    m = orchestrator_mocks
    m["briefing"].side_effect = RuntimeError("offline")
    with pytest.raises(Exception, match="email"):
        cli.run()
    journal = json.loads((tmp_path / "state.json").read_text())
    assert "last_success" not in journal
    assert journal["pending"]["draft"]["id"] == "x1"
    m["briefing"].side_effect = None
    assert cli.retry_delivery() == 0
    m["draft"].assert_called_once()
    m["generate"].assert_called_once()
    assert m["briefing"].call_count == 2
    assert "pending" not in json.loads((tmp_path / "state.json").read_text())


def test_partial_delivery_retries_only_failed_channel(orchestrator_mocks, monkeypatch):
    monkeypatch.setattr(config, "BRIEFING_CHANNEL", "both")
    m = orchestrator_mocks
    def fail_webhook(channel, *_):
        if channel == "webhook":
            raise RuntimeError("offline")
    m["briefing"].side_effect = fail_webhook
    with pytest.raises(Exception, match="webhook"):
        cli.run()
    m["briefing"].side_effect = None
    assert cli.run(force=True) == 0
    assert [c.args[0] for c in m["briefing"].call_args_list] == ["email", "webhook", "webhook"]
    m["draft"].assert_called_once()
    m["generate"].assert_called_once()


def test_ambiguous_ghost_response_never_reposts(orchestrator_mocks):
    m = orchestrator_mocks
    m["draft"].side_effect = TimeoutError("response lost")
    with pytest.raises(TimeoutError):
        cli.run()
    for attempt in (lambda: cli.run(force=True), cli.retry_delivery):
        with pytest.raises(Exception, match="No confirmed Ghost draft"):
            attempt()
    m["draft"].assert_called_once()
    m["briefing"].assert_not_called()


def test_backlog_failure_preserves_draft(orchestrator_mocks):
    m = orchestrator_mocks
    with patch("vtm_autopilot.backlog.update", side_effect=OSError("disk")):
        with pytest.raises(OSError):
            cli.run()
    assert cli.retry_delivery() == 0
    m["draft"].assert_called_once()
    m["generate"].assert_called_once()


def test_invalid_gate_blocks_draft(orchestrator_mocks):
    from vtm_autopilot.editor_gate import GateError
    m = orchestrator_mocks
    m["gate"].side_effect = GateError("invalid JSON")
    with pytest.raises(GateError):
        cli.run()
    m["draft"].assert_not_called()
    m["briefing"].assert_not_called()


def test_second_rejection_blocks_draft(orchestrator_mocks):
    from vtm_autopilot.editor_gate import GateError
    m = orchestrator_mocks
    m["gate"].return_value = {"verdict": "REJECTED", "hinweise": ["Zu kurz"]}
    with pytest.raises(GateError):
        cli.run()
    m["draft"].assert_not_called()
    m["revise"].assert_called_once()


def test_interrupted_delivery_checkpoint_not_replayed(orchestrator_mocks):
    m = orchestrator_mocks
    m["briefing"].side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        cli.run()
    with pytest.raises(Exception, match="uncertain"):
        cli.retry_delivery()
    m["briefing"].assert_called_once()
    m["draft"].assert_called_once()


def test_corrupt_state_blocks_new_draft(orchestrator_mocks, tmp_path):
    (tmp_path / "state.json").write_text("{broken")
    with pytest.raises(Exception, match="Invalid/unreadable"):
        cli.run(force=True)
    orchestrator_mocks["draft"].assert_not_called()


def test_retry_without_pending_is_noop(orchestrator_mocks):
    assert cli.retry_delivery() == 0
    for name in ("posts", "draft", "generate", "gate", "briefing"):
        orchestrator_mocks[name].assert_not_called()


def test_missing_assets_blocks_draft_and_preserves_package(orchestrator_mocks):
    from vtm_autopilot.assets import AssetError
    m = orchestrator_mocks
    m["assets"].side_effect = AssetError("missing")
    with pytest.raises(AssetError):
        cli.run()
    m["draft"].assert_not_called()
    m["upload"].assert_not_called()
    m["briefing"].assert_not_called()
    m["assets"].side_effect = None
    assert cli.run() == 0
    m["generate"].assert_called_once()
    m["upload"].assert_called_once()
    assert m["draft"].call_args.kwargs["feature_image"] == "https://vtm.example/cover.png"


def test_uncertain_upload_never_reposts(orchestrator_mocks):
    from vtm_autopilot.assets import AssetError
    m = orchestrator_mocks
    m["upload"].side_effect = TimeoutError("lost response")
    with pytest.raises(TimeoutError):
        cli.run()
    with pytest.raises(AssetError, match="Uncertain"):
        cli.run(force=True)
    m["upload"].assert_called_once()
    m["draft"].assert_not_called()
    m["generate"].assert_called_once()
