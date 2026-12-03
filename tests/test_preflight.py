import json

from vtm_autopilot import config, preflight


def test_preflight_does_not_expose_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "secret-test-key")
    monkeypatch.setattr(config, "GHOST_ADMIN_API_KEY", "secret-id:" + "ab"*32)
    monkeypatch.setattr(config, "VISUAL_MASTER_DIR", tmp_path)
    assert preflight.main([]) == 1
    raw = capsys.readouterr().out
    assert "secret-test-key" not in raw and "secret-id" not in raw
    report = json.loads(raw)
    assert report["production_verified"] is False
    assert report["checks"]["ghost_key_format"] is True
    assert not any(report["checks"]["approved_renderable_master_by_role"].values())


def test_unapproved_design_is_not_ready(tmp_path):
    (tmp_path / "registry.json").write_text(json.dumps({"masters":{"x":{"status":"DRAFT","roles":["cover"]}}}))
    assert not any(preflight.check_masters(tmp_path).values())
