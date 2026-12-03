import hashlib
import json

import pytest
from PIL import Image, ImageDraw

from vtm_autopilot import assets


@pytest.fixture
def staged(tmp_path):
    package = {"title": "Test", "html": "<p>Example</p>"}
    key = assets.package_id(package)
    d = tmp_path / key
    d.mkdir()
    im = Image.new("RGB", (1600, 900), "#0D1C3C")
    ImageDraw.Draw(im).rectangle((800, 0, 1599, 899), fill="#1F4EFF")
    image = d / "cover.png"
    im.save(image)
    record = {"file": "cover.png", "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
              "alt": "Illustration", "caption": "KI-generiert", "rights": "generated"}
    manifest = {"package_sha256": key, "style": assets.STYLE, "visual_approval": "APPROVED",
                "reviewer": "test-editor", "assets": {role: dict(record) for role in assets.ROLES}}
    def save():
        (d / "manifest.json").write_text(json.dumps(manifest))
    save()
    return package, tmp_path, image, manifest, save


def test_valid(staged):
    package, root, *_ = staged
    assert set(assets.validate(package, root)) == set(assets.ROLES)


@pytest.mark.parametrize("kind", ["missing", "hash", "approval", "role", "rights", "alt", "size", "blank"])
def test_invalid(staged, kind):
    package, root, image, m, save = staged
    if kind == "missing":
        image.unlink()
    elif kind == "hash":
        m["assets"]["cover"]["sha256"] = "bad"
    elif kind == "approval":
        m["visual_approval"] = "REJECTED"
    elif kind == "role":
        del m["assets"]["linkedin"]
    elif kind == "rights":
        m["assets"]["cover"]["rights"] = "unknown"
    elif kind == "alt":
        m["assets"]["cover"]["alt"] = ""
    elif kind in ("size", "blank"):
        Image.new("RGB", (100, 100) if kind == "size" else (1600, 900)).save(image)
        for record in m["assets"].values():
            record["sha256"] = hashlib.sha256(image.read_bytes()).hexdigest()
    save()
    with pytest.raises(assets.AssetError):
        assets.validate(package, root)
