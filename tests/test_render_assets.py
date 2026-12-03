import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image, ImageFont

from vtm_autopilot import assets, render_assets


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def inputs(tmp_path):
    root = tmp_path / "master"
    root.mkdir()
    base = root / "base.png"
    Image.new("RGB", (1600, 900), "#0d1c3c").save(base)
    ref = root / "ref.png"
    ref.write_bytes(base.read_bytes())
    # Fixture font only; production never falls back to this.
    font = ImageFont.truetype("DejaVuSans.ttf", 20)
    (root / "font.ttf").write_bytes(Path(font.path).read_bytes())
    profile = {"status": "APPROVED", "approved_by": "test-editor", "roles": list(assets.ROLES),
               "reference_file": "ref.png", "reference_sha256": digest(ref), "size": [1600, 900],
               "locked_regions": [{"name": "brand", "box": [0, 0, 1600, 80]}],
               "renderer": {"base_file": "base.png", "base_sha256": digest(base),
                            "font_file": "font.ttf", "font_sha256": digest(root / "font.ttf"),
                            "text_box": [80, 160, 780, 740], "motif_box": [800, 100, 1600, 900],
                            "font_size": 64, "max_lines": 3, "line_gap": 12,
                            "text_color": "#ffffff", "highlight_color": "#ffd700", "crop_mode": "contain"}}
    registry = {"masters": {"test": profile}}
    def save():
        (root / "registry.json").write_text(json.dumps(registry))
    save()
    motifs = tmp_path / "motifs"
    motifs.mkdir()
    motif = motifs / "motif.png"
    Image.new("RGB", (800, 800), "#2266ff").save(motif)
    package = {"title": "KI in der Versicherung"}
    record = {"master_id": "test", "motif_file": "motif.png", "motif_sha256": digest(motif),
              "alt": "Testmotiv", "caption": "Testillustration", "rights": "generated", "highlights": ["KI"]}
    plan = {"package_sha256": assets.package_id(package), "assets": {role: dict(record) for role in assets.ROLES}}
    return package, plan, root, motifs, tmp_path / "staging", profile, save


def test_reproducible_and_pending(inputs):
    package, plan, root, motifs, staging, *_ = inputs
    output = render_assets.render_package(package, plan, root, motifs, staging)
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["visual_approval"] == "PENDING"
    with pytest.raises(assets.AssetError, match="approval"):
        assets.validate(package, staging, root)
    first, _ = render_assets.render_one(package, "cover", plan["assets"]["cover"], root, motifs)
    assert first == (output / "cover.png").read_bytes()
    with pytest.raises(FileExistsError):
        render_assets.render_package(package, plan, root, motifs, staging)
    # Simulate the independent operator, not the renderer.
    manifest["visual_approval"] = "APPROVED"
    manifest["reviewer"] = "test-editor"
    (output / "manifest.json").write_text(json.dumps(manifest))
    assert set(assets.validate(package, staging, root)) == set(assets.ROLES)


@pytest.mark.parametrize("failure", ["font", "overlap", "unapproved", "wrong_package", "missing_motif", "overflow", "highlight"])
def test_blocks_invalid(inputs, failure):
    package, plan, root, motifs, staging, profile, save = inputs
    if failure == "font":
        profile["renderer"]["font_sha256"] = "bad"
    elif failure == "overlap":
        profile["renderer"]["text_box"] = [0, 0, 780, 740]
    elif failure == "unapproved":
        profile["status"] = "DRAFT"
    elif failure == "wrong_package":
        plan["package_sha256"] = "bad"
    elif failure == "missing_motif":
        (motifs / "motif.png").unlink()
    elif failure == "overflow":
        package["title"] = "W" * 150
        plan["package_sha256"] = assets.package_id(package)
        for spec in plan["assets"].values():
            spec["highlights"] = []
    elif failure == "highlight":
        plan["assets"]["cover"]["highlights"] = ["nicht vorhanden"]
    save()
    with pytest.raises(render_assets.RenderError):
        render_assets.render_package(package, plan, root, motifs, staging)
    assert not staging.exists()
