from vtm_autopilot import editor_gate


class TestParseVerdict:
    def test_approved(self):
        result = editor_gate.parse_verdict('{"verdict": "APPROVED", "hinweise": []}')
        assert result["verdict"] == "APPROVED"
        assert result["hinweise"] == []

    def test_rejected_with_hints(self):
        raw = '{"verdict": "REJECTED", "hinweise": ["Zu kurz", "Kein Lead", "Buzzwords"]}'
        result = editor_gate.parse_verdict(raw)
        assert result["verdict"] == "REJECTED"
        assert result["hinweise"] == ["Zu kurz", "Kein Lead", "Buzzwords"]

    def test_hints_capped_at_three(self):
        raw = '{"verdict": "REJECTED", "hinweise": ["1", "2", "3", "4", "5"]}'
        assert editor_gate.parse_verdict(raw)["hinweise"] == ["1", "2", "3"]

    def test_fenced_json(self):
        raw = '```json\n{"verdict": "APPROVED", "hinweise": []}\n```'
        assert editor_gate.parse_verdict(raw)["verdict"] == "APPROVED"

    def test_lowercase_verdict_normalized(self):
        assert editor_gate.parse_verdict('{"verdict": "approved"}')["verdict"] == "APPROVED"

    def test_broken_json_defaults_to_approved(self, caplog):
        with caplog.at_level("WARNING"):
            result = editor_gate.parse_verdict("das ist kein json")
        assert result["verdict"] == "APPROVED"
        assert result.get("parse_error") is True

    def test_unknown_verdict_defaults_to_approved(self):
        result = editor_gate.parse_verdict('{"verdict": "MAYBE", "hinweise": ["x"]}')
        assert result["verdict"] == "APPROVED"

    def test_missing_hinweise_key(self):
        result = editor_gate.parse_verdict('{"verdict": "REJECTED"}')
        assert result["verdict"] == "REJECTED"
        assert result["hinweise"] == []


class TestBuildGateInput:
    def test_contains_all_parts(self):
        text = editor_gate.build_gate_input("Titel X", "Excerpt Y", "<p>Body Z</p>")
        assert "TITEL: Titel X" in text
        assert "EXCERPT: Excerpt Y" in text
        assert "<p>Body Z</p>" in text
