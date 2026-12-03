import pytest
from vtm_autopilot import editor_gate


@pytest.mark.parametrize("raw, expected", [
    ('{"verdict":"APPROVED","hinweise":[]}', "APPROVED"),
    ('{"verdict":"REJECTED","hinweise":["Zu kurz"]}', "REJECTED"),
    ('```json\n{"verdict":"APPROVED","hinweise":[]}\n```', "APPROVED"),
    ('{"verdict":"approved","hinweise":[]}', "APPROVED"),
])
def test_valid(raw, expected):
    assert editor_gate.parse_verdict(raw)["verdict"] == expected


@pytest.mark.parametrize("raw", [
    "", "no JSON", "[]", "null", '{"verdict":"MAYBE","hinweise":[]}',
    '{"verdict":"APPROVED"}', '{"verdict":"REJECTED","hinweise":[]}',
    '{"verdict":"APPROVED","hinweise":["bad"]}',
    '{"verdict":"REJECTED","hinweise":"x"}',
    '{"verdict":"REJECTED","hinweise":[null]}',
    '{"verdict":"REJECTED","hinweise":[""]}',
    '{"verdict":"REJECTED","hinweise":["1","2","3","4"]}',
    '{"verdict":"REJECTED","verdict":"APPROVED","hinweise":[]}',
    'extra {"verdict":"APPROVED","hinweise":[]}',
    '{"verdict":"APPROVED","hinweise":[',
])
def test_invalid_fails_closed(raw):
    with pytest.raises(editor_gate.GateError):
        editor_gate.parse_verdict(raw)


def test_build_gate_input():
    text = editor_gate.build_gate_input("Titel X", "Excerpt Y", "<p>Body Z</p>")
    assert all(x in text for x in ("Titel X", "Excerpt Y", "<p>Body Z</p>"))
