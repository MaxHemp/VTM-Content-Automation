"""Compare locked design regions with separately approved original reference pixels.

The master registry is an operator-controlled trust boundary, outside staging.
A staging manifest cannot approve a design or change the allowed regions.
"""

import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageChops


class VisualLockError(RuntimeError):
    pass


def verify(raw, item, role, master_root):
    root = Path(master_root)
    try:
        registry = json.loads((root / "registry.json").read_text(encoding="utf-8"))
        master_id = item["master_id"]
        master = registry["masters"][master_id]
        if master["status"] != "APPROVED" or not isinstance(master["approved_by"], str) or not master["approved_by"].strip():
            raise VisualLockError("Master design not approved")
        if role not in master["roles"]:
            raise VisualLockError("Master not approved for this channel")
        name = master["reference_file"]
        if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
            raise VisualLockError("Invalid master reference path")
        reference = root / name
        if reference.is_symlink() or reference.stat().st_size > 8_000_000:
            raise VisualLockError("Unsafe master reference")
        original = reference.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        if digest != master["reference_sha256"] or digest != item["master_sha256"]:
            raise VisualLockError("Master reference changed or mismatched")
        regions = master["locked_regions"]
        if not isinstance(regions, list) or not regions:
            raise VisualLockError("No fixed design regions defined")
        with Image.open(io.BytesIO(original)) as ref, Image.open(io.BytesIO(raw)) as out:
            if ref.size != out.size or list(out.size) != master["size"]:
                raise VisualLockError("Output dimensions differ from approved original")
            if out.format != "PNG":
                raise VisualLockError("Lossless PNG required for exact design comparison")
            ref, out = ref.convert("RGB"), out.convert("RGB")
            width, height = out.size
            for region in regions:
                box = region["box"]
                if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
                    raise VisualLockError("Invalid locked region")
                x0, y0, x1, y1 = box
                if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                    raise VisualLockError("Locked region outside canvas")
                if ImageChops.difference(ref.crop(box), out.crop(box)).getbbox():
                    raise VisualLockError(f"Fixed design pixels changed: {region.get('name', 'unnamed')}")
        return master_id
    except VisualLockError:
        raise
    except (OSError, KeyError, TypeError, ValueError, Image.DecompressionBombError) as exc:
        raise VisualLockError("Approved original master missing or invalid") from exc
