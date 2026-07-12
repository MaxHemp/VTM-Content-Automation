import json

import pytest

from tests.conftest import VALID_PACKAGE_JSON
from vtm_autopilot import parser


def valid_package() -> dict:
    return json.loads(VALID_PACKAGE_JSON)


class TestLastTextBlock:
    def test_takes_last_text_block(self, mixed_content_blocks):
        assert parser.last_text_block(mixed_content_blocks) == VALID_PACKAGE_JSON

    def test_no_text_block_raises(self):
        with pytest.raises(parser.ParserError):
            parser.last_text_block([{"type": "server_tool_use"}])

    def test_object_style_blocks(self):
        class Block:
            def __init__(self, type, text=""):
                self.type = type
                self.text = text

        blocks = [Block("server_tool_use"), Block("text", "erster"), Block("text", '{"a": 1}')]
        assert parser.last_text_block(blocks) == '{"a": 1}'


class TestExtractJson:
    def test_plain_json(self):
        assert parser.extract_json('{"a": 1}') == {"a": 1}

    def test_json_with_fences(self):
        assert parser.extract_json('```json\n{"a": 1}\n```') == {"a": 1}

    def test_json_with_bare_fences(self):
        assert parser.extract_json('```\n{"a": 1}\n```') == {"a": 1}

    def test_json_with_surrounding_text(self):
        assert parser.extract_json('Hier ist das Ergebnis: {"a": 1} Ende.') == {"a": 1}

    def test_no_json_raises_with_raw_prefix(self):
        with pytest.raises(parser.ParserError) as exc_info:
            parser.extract_json("kein json hier")
        assert "kein json hier" in str(exc_info.value)

    def test_invalid_json_raises(self):
        with pytest.raises(parser.ParserError):
            parser.extract_json('{"a": kaputt,}')

    def test_error_includes_first_400_chars_only(self):
        raw = "x" * 1000
        with pytest.raises(parser.ParserError) as exc_info:
            parser.extract_json(raw)
        assert "x" * 400 in str(exc_info.value)
        assert "x" * 401 not in str(exc_info.value)


class TestValidatePackage:
    def test_valid_package_passes(self):
        data = parser.validate_package(valid_package())
        assert data["title"].startswith("Allianz")

    @pytest.mark.parametrize("field", parser.REQUIRED_FIELDS)
    def test_missing_required_field_raises(self, field):
        data = valid_package()
        del data[field]
        with pytest.raises(parser.ParserError) as exc_info:
            parser.validate_package(data)
        assert field in str(exc_info.value)

    def test_empty_required_field_raises(self):
        data = valid_package()
        data["html"] = ""
        with pytest.raises(parser.ParserError):
            parser.validate_package(data)

    def test_excerpt_hard_capped_at_300(self):
        data = valid_package()
        data["excerpt"] = "a" * 350
        result = parser.validate_package(data)
        assert len(result["excerpt"]) == 300

    def test_long_title_logged_not_capped(self, caplog):
        data = valid_package()
        data["title"] = "T" * 90
        with caplog.at_level("WARNING"):
            result = parser.validate_package(data)
        assert len(result["title"]) == 90
        assert any("90" in r.message for r in caplog.records)

    def test_optional_fields_defaulted(self):
        data = valid_package()
        del data["verworfene_kandidaten"]
        del data["review_notizen"]
        result = parser.validate_package(data)
        assert result["verworfene_kandidaten"] == []
        assert result["review_notizen"] == ""


class TestParseResponse:
    def test_full_pipeline_with_mixed_blocks(self, mixed_content_blocks):
        data = parser.parse_response(mixed_content_blocks)
        assert data["focus_keyword"] == "Kernsystem-Migration"
        assert len(data["tags"]) == 2
