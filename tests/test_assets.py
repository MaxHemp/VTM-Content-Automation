import hashlib
import json

import pytest
from PIL import Image, ImageDraw

from vtm_autopilot import assets


@pytest.fixture
def staged(tmp_path, monkeypatch):
    package = {"title": "Test", "html": "<p>Example</p>"}
    key = assets.package_id(package)
    d = tmp_path / key
    d.mkdir()
    im = Image.new("RGB", (1600, 900), "#0D1C3C")
    ImageDraw.Draw(im).rectangle((800, 0, 1599, 899), fill="#1F4EFF")
    image = d / "cover.png"
    im.save(image)
    master_root = tmp_path / "masters"
    master_root.mkdir()
    (master_root / "reference.png").write_bytes(image.read_bytes())
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    registry = {"masters": {"test": {"status": "APPROVED", "approved_by": "test-editor", "roles": list(assets.ROLES), "reference_file": "reference.png", "reference_sha256": digest, "size": [1600, 900], "locked_regions": [{"name": "brand", "box": [0, 0, 100, 100]}]}}}
    (master_root / "registry.json").write_text(json.dumps(registry))
    monkeypatch.setattr(assets.config, "VISUAL_MASTER_DIR", master_root)
    record = {"master_id": "test", "master_sha256": digest, "file": "cover.png", "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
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


def test_changed_brand_pixels_block_even_with_new_asset_hash(staged):
    package, root, image, m, save = staged
    with Image.open(image) as original:
        updated = original.copy()
    updated.putpixel((10, 10), (255, 0, 0))
    updated.save(image)
    for record in m["assets"].values():
        record["sha256"] = hashlib.sha256(image.read_bytes()).hexdigest()
    save()
    with pytest.raises(assets.AssetError, match="Fixed design pixels changed"):
        assets.validate(package, root)


def test_allowed_dynamic_pixels(staged):
    package, root, image, m, save = staged
    with Image.open(image) as original:
        updated = original.copy()
    updated.putpixel((1000, 500), (255, 0, 0))
    updated.save(image)
    for record in m["assets"].values():
        record["sha256"] = hashlib.sha256(image.read_bytes()).hexdigest()
    save()
    assert set(assets.validate(package, root)) == set(assets.ROLES)


def test_no_master_registry_blocks(staged):
    package, root, *_ = staged
    (root / "masters" / "registry.json").unlink()
    with pytest.raises(assets.AssetError, match="master missing"):
        assets.validate(package, root)


def test_master_not_approved_blocks(staged):
    package, root, *_ = staged
    p = root / "masters" / "registry.json"
    registry = json.loads(p.read_text())
    registry["masters"]["test"]["status"] = "DRAFT"
    p.write_text(json.dumps(registry))
    with pytest.raises(assets.AssetError, match="not approved"):
        assets.validate(package, root)


def test_master_wrong_channel_blocks(staged):
    package, root, *_ = staged
    p = root / "masters" / "registry.json"
    registry = json.loads(p.read_text())
    registry["masters"]["test"]["roles"] = ["cover"]
    p.write_text(json.dumps(registry))
    with pytest.raises(assets.AssetError, match="not approved for this channel"):
        assets.validate(package, root)
