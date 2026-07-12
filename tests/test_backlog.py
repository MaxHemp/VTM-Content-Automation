import json
from datetime import timedelta

import pytest

from vtm_autopilot import backlog


@pytest.fixture
def backlog_file(tmp_path):
    return tmp_path / "backlog.json"


def write(path, entries):
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")


def entry(thema, score=5, days_ago=0):
    return {
        "thema": thema,
        "begruendung": f"Begründung {thema}",
        "score": score,
        "quelle_url": "https://example.com",
        "datum": (backlog._today() - timedelta(days=days_ago)).isoformat(),
    }


class TestLoad:
    def test_missing_file(self, backlog_file):
        assert backlog.load(backlog_file) == []

    def test_expired_entries_filtered(self, backlog_file):
        write(backlog_file, [entry("frisch", days_ago=3), entry("alt", days_ago=15)])
        themen = [e["thema"] for e in backlog.load(backlog_file)]
        assert themen == ["frisch"]

    def test_boundary_14_days_kept(self, backlog_file):
        write(backlog_file, [entry("grenze", days_ago=14)])
        assert len(backlog.load(backlog_file)) == 1

    def test_broken_json(self, backlog_file):
        backlog_file.write_text("{kaputt", encoding="utf-8")
        assert backlog.load(backlog_file) == []


class TestUpdate:
    def test_append_new_candidates(self, backlog_file):
        write(backlog_file, [entry("bestand")])
        result = backlog.update(
            [{"thema": "neu", "begruendung": "b", "score": 8, "quelle_url": "u"}],
            gewaehltes_thema="anderes",
            path=backlog_file,
        )
        themen = [e["thema"] for e in result]
        assert themen == ["bestand", "neu"]
        neu = result[1]
        assert neu["datum"] == backlog._today().isoformat()

    def test_chosen_topic_removed(self, backlog_file):
        write(backlog_file, [entry("Gewähltes Thema"), entry("bleibt")])
        result = backlog.update([], gewaehltes_thema="gewähltes thema", path=backlog_file)
        assert [e["thema"] for e in result] == ["bleibt"]

    def test_expired_dropped_on_update(self, backlog_file):
        write(backlog_file, [entry("alt", days_ago=20), entry("frisch")])
        result = backlog.update([], gewaehltes_thema="", path=backlog_file)
        assert [e["thema"] for e in result] == ["frisch"]

    def test_capped_at_15_lowest_scores_dropped(self, backlog_file):
        write(backlog_file, [entry(f"t{i}", score=i) for i in range(14)])  # Scores 0..13
        result = backlog.update(
            [
                {"thema": "hoch1", "score": 20},
                {"thema": "hoch2", "score": 21},
                {"thema": "tief", "score": -5},
            ],
            gewaehltes_thema="",
            path=backlog_file,
        )
        assert len(result) == 15
        scores = [e["score"] for e in result]
        assert -5 not in scores and 0 not in scores
        assert 20 in scores and 21 in scores

    def test_duplicate_topics_not_appended(self, backlog_file):
        write(backlog_file, [entry("Thema A")])
        result = backlog.update(
            [{"thema": "thema a", "score": 3}], gewaehltes_thema="", path=backlog_file
        )
        assert len(result) == 1

    def test_persisted_to_disk(self, backlog_file):
        backlog.update([{"thema": "neu", "score": 1}], gewaehltes_thema="", path=backlog_file)
        on_disk = json.loads(backlog_file.read_text(encoding="utf-8"))
        assert on_disk[0]["thema"] == "neu"


class TestAsMarkdown:
    def test_empty(self):
        assert backlog.as_markdown([]) == "(leer)"

    def test_format(self):
        md = backlog.as_markdown(
            [{"thema": "X", "score": 9, "datum": "2026-07-10", "begruendung": "stark"}]
        )
        assert md == "- X (Score 9, vom 2026-07-10): stark"
