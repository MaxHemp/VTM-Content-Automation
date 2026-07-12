from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from vtm_autopilot import config, generator


@pytest.fixture
def prompts_dir(tmp_path, monkeypatch):
    d = tmp_path / "prompts"
    d.mkdir()
    (d / "system.md").write_text("SYSTEM-VERFASSUNG", encoding="utf-8")
    (d / "user.md").write_text(
        "Heute ist {HEUTE}.\nBacklog:\n{BACKLOG}\nArtikel:\n{ARTIKEL_LISTE}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "PROMPTS_DIR", d)
    monkeypatch.setattr(config, "LESSONS_FILE", tmp_path / "lessons.md")
    return d


class TestHeuteString:
    def test_german_format(self):
        dt = datetime(2026, 7, 12, 6, 0, tzinfo=ZoneInfo("Europe/Berlin"))
        assert generator.heute_string(dt) == "Sonntag, 12. Juli 2026"

    def test_other_weekday(self):
        dt = datetime(2026, 1, 1, 6, 0, tzinfo=ZoneInfo("Europe/Berlin"))
        assert generator.heute_string(dt) == "Donnerstag, 1. Januar 2026"


class TestBuildUserPrompt:
    def test_all_three_placeholders_replaced(self, prompts_dir):
        posts = [
            {"title": "Artikel A", "url": "https://vtm.de/a"},
            {"title": "Artikel B", "url": "https://vtm.de/b"},
        ]
        dt = datetime(2026, 7, 12, tzinfo=ZoneInfo("Europe/Berlin"))
        prompt = generator.build_user_prompt(posts, "- Thema X (Score 9, vom 2026-07-10): gut", dt)
        assert "{HEUTE}" not in prompt
        assert "{ARTIKEL_LISTE}" not in prompt
        assert "{BACKLOG}" not in prompt
        assert "Sonntag, 12. Juli 2026" in prompt
        assert "- Artikel A — https://vtm.de/a" in prompt
        assert "- Artikel B — https://vtm.de/b" in prompt
        assert "Thema X (Score 9" in prompt

    def test_empty_posts(self, prompts_dir):
        prompt = generator.build_user_prompt([], "(leer)")
        assert "(keine bisherigen Artikel)" in prompt
        assert "(leer)" in prompt


class TestLessons:
    def test_empty_lessons_not_appended(self, prompts_dir, tmp_path):
        (tmp_path / "lessons.md").write_text(
            "<!--\nNur ein Kommentar.\n-->\n\n", encoding="utf-8"
        )
        system = generator.load_system_prompt()
        assert system == "SYSTEM-VERFASSUNG"
        assert generator.LESSONS_HEADER not in system

    def test_missing_lessons_file(self, prompts_dir):
        system = generator.load_system_prompt()
        assert system == "SYSTEM-VERFASSUNG"

    def test_filled_lessons_appended(self, prompts_dir, tmp_path):
        (tmp_path / "lessons.md").write_text(
            "<!-- Kommentar -->\nImmer zwei interne Links setzen.\nExcerpt kürzer halten.\n",
            encoding="utf-8",
        )
        system = generator.load_system_prompt()
        assert generator.LESSONS_HEADER in system
        assert "Immer zwei interne Links setzen." in system
        assert "Excerpt kürzer halten." in system
        assert system.startswith("SYSTEM-VERFASSUNG")


class TestRefusalHandling:
    def test_refusal_raises(self):
        response = SimpleNamespace(stop_reason="refusal", stop_details=None)
        with pytest.raises(generator.GeneratorError):
            generator.check_refusal(response)

    def test_normal_stop_reason_passes(self):
        generator.check_refusal(SimpleNamespace(stop_reason="end_turn"))


class TestRevisionMessages:
    def test_structure(self):
        original_content = [{"type": "text", "text": '{"title": "alt"}'}]
        messages = generator.build_revision_messages(
            "Original-Auftrag", original_content, ["Hinweis 1", "Hinweis 2"]
        )
        assert len(messages) == 3
        assert messages[0] == {"role": "user", "content": "Original-Auftrag"}
        assert messages[1] == {"role": "assistant", "content": original_content}
        assert messages[2]["role"] == "user"
        text = messages[2]["content"]
        assert "Der Chefredakteur hat den Artikel abgelehnt" in text
        assert "- Hinweis 1" in text
        assert "- Hinweis 2" in text
        assert "ausschließlich" in text and "JSON" in text
