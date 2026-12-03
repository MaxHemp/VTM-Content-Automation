"""Fail-closed asset validation, offline. Approval is external, never model-generated."""

import hashlib
import io
import json
from pathlib import Path
from PIL import Image, ImageStat

from . import config

STYLE = "vtm-editorial-v1"
ROLES = ("cover", "linkedin", "newsletter")
MAX_BYTES = 8_000_000


class AssetError(RuntimeError):
    pass


def package_id(package):
    raw = json.dumps(package, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate(package, root=None):
    """Return checked bytes and metadata, not URLs supplied by a model."""
    key = package_id(package)
    directory = (root or config.ASSET_DIR) / key
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest["package_sha256"] != key or manifest["style"] != STYLE:
            raise AssetError("Asset belongs to another package or style")
        if manifest["visual_approval"] != "APPROVED" or not str(manifest["reviewer"]).strip():
            raise AssetError("Independent visual approval required")
        records = manifest["assets"]
        if set(records) != set(ROLES):
            raise AssetError("Missing or unexpected asset role")
        result = {}
        for role in ROLES:
            item = records[role]
            name = item["file"]
            if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
                raise AssetError("Invalid asset filename")
            path = directory / name
            if path.is_symlink() or path.stat().st_size > MAX_BYTES:
                raise AssetError("Asset too large or unsafe")
            raw = path.read_bytes()
            if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise AssetError("Image changed after review")
            with Image.open(io.BytesIO(raw)) as im:
                fmt = im.format
                w, h = im.size
                if fmt not in ("PNG", "JPEG", "WEBP") or (w, h) != (1600, 900) or getattr(im, "is_animated", False):
                    raise AssetError("Expected static 1600x900 PNG/JPEG/WebP")
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if max(ImageStat.Stat(im.convert("RGB")).stddev) < 3:
                    raise AssetError("Blank image")
            for field in ("alt", "caption", "rights"):
                if not isinstance(item[field], str) or not item[field].strip():
                    raise AssetError(f"Missing {field}")
            if item["rights"] not in ("owned", "licensed", "generated"):
                raise AssetError("Unverified image rights")
            result[role] = {"bytes": raw, "sha256": item["sha256"], "alt": item["alt"],
                            "caption": item["caption"], "mime": {"PNG":"image/png","JPEG":"image/jpeg","WEBP":"image/webp"}[fmt],
                            "name": name, "rights": item["rights"]}
        return result
    except AssetError:
        raise
    except (OSError, KeyError, TypeError, ValueError, Image.DecompressionBombError) as exc:
        raise AssetError(f"Missing/invalid reviewed asset package: {key}") from exc
