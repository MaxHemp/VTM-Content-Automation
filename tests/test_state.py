import json
from datetime import date, timedelta

import pytest

from vtm_autopilot import state


def berlin_today() -> date:
    return date.fromisoformat(state._today_iso())


@pytest.fixture
def state_file(tmp_path):
    return tmp_path / "state.json"


class TestLock:
    def test_no_file_means_not_ran(self, state_file):
        assert state.already_ran_today(state_file) is False

    def test_mark_success_sets_lock(self, state_file):
        state.mark_success(state_file)
        assert state.already_ran_today(state_file) is True

    def test_yesterday_does_not_lock(self, state_file):
        yesterday = (berlin_today() - timedelta(days=1)).isoformat()
        state_file.write_text(json.dumps({"last_success": yesterday}), encoding="utf-8")
        assert state.already_ran_today(state_file) is False

    def test_broken_state_file(self, state_file):
        state_file.write_text("{kaputt", encoding="utf-8")
        with pytest.raises(state.StateError):
            state.already_ran_today(state_file)


def test_parallel_lock_blocks_second_writer(tmp_path, monkeypatch):
    from vtm_autopilot import config
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "state.json")
    with state.locked():
        with pytest.raises(state.StateError, match="Another editorial"):
            with state.locked():
                pass
