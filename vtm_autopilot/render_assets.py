"""Offline reference-locked asset renderer. Produces candidates, never approves or uploads."""

import argparse
import hashlib
import io
import json
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import assets, config, visual_lock

MAX_INPUT = 24_000_000


class RenderError(RuntimeError):
    pass


def read_checked(root, name, digest=None):
    if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
        raise RenderError("Unsafe input filename")
    path = root / name
    if path.is_symlink() or path.stat().st_size > MAX_INPUT:
        raise RenderError("Unsafe input file")
    raw = path.read_bytes()
    if digest is not None and hashlib.sha256(raw).hexdigest() != digest:
        raise RenderError("Trusted input checksum mismatch")
    return raw


def box(value, size):
    if not isinstance(value, list) or len(value) != 4 or any(type(v) is not int for v in value):
        raise RenderError("Invalid layout box")
    x0, y0, x1, y1 = value
    if not (0 <= x0 < x1 <= size[0] and 0 <= y0 < y1 <= size[1]):
        raise RenderError("Layout box outside canvas")
    return tuple(value)


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def paint_headline(canvas, title, highlights, settings, font_bytes, area):
    # A fixed font and font size are design requirements, not suggestions.
    font = ImageFont.truetype(io.BytesIO(font_bytes), settings["font_size"])
    if not title.strip() or "\n" in title or "\r" in title:
        raise RenderError("Invalid headline")
    if len(highlights) > 2 or any(not isinstance(s, str) or not s.strip() or s not in title for s in highlights):
        raise RenderError("Invalid highlight phrases")
    if any(title.count(s) != 1 for s in highlights):
        raise RenderError("Ambiguous highlight phrase")
    spans = sorted((title.index(s), title.index(s) + len(s)) for s in highlights)
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise RenderError("Overlapping highlights")
    # Render complete lines in the exact font; use a mask for highlight pixels
    # rather than changing kerning by drawing independent words.
    x0, y0, x1, y1 = area
    width, height = x1 - x0, y1 - y0
    layer = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(layer)
    lines = []
    start = end = 0
    for word in re.finditer(r"\S+", title):
        candidate = title[start:word.end()]
        bounds = draw.textbbox((0, 0), candidate, font=font, anchor="lt")
        if bounds[2] - min(bounds[0], 0) > width:
            if end <= start:
                raise RenderError("Headline word overflows approved text area")
            lines.append((start, end))
            start = word.start()
            candidate = word.group()
            bounds = draw.textbbox((0, 0), candidate, font=font, anchor="lt")
            if bounds[2] - min(bounds[0], 0) > width:
                raise RenderError("Headline word overflows approved text area")
        end = word.end()
    if end > start:
        lines.append((start, end))
    max_lines = settings["max_lines"]
    if not 1 <= max_lines <= 3 or len(lines) > max_lines:
        raise RenderError("Headline exceeds approved line count")
    ascent, descent = font.getmetrics()
    step = ascent + descent + settings["line_gap"]
    if step <= 0 or len(lines) * step - settings["line_gap"] > height:
        raise RenderError("Headline exceeds approved text height")
    for row, (start, end) in enumerate(lines):
        line = title[start:end]
        mask = Image.new("L", (width, height))
        md = ImageDraw.Draw(mask)
        y = row * step
        left, top, right, bottom = md.textbbox((0, y), line, font=font, anchor="lt")
        shift = -min(left, 0)
        if right + shift > width or bottom > height or top < 0:
            raise RenderError("Headline glyphs exceed approved region")
        md.text((shift, y), line, font=font, anchor="lt", fill=255)
        colors = Image.new("RGB", (width, height), settings["text_color"])
        cd = ImageDraw.Draw(colors)
        for a, b in spans:
            a, b = max(a, start), min(b, end)
            if a < b:
                left = shift + font.getlength(title[start:a])
                right = shift + font.getlength(title[start:b])
                cd.rectangle((int(left), y, min(width - 1, int(right)), min(height - 1, y + step)), fill=settings["highlight_color"])
        # Paste only actual glyphs, leaving the trusted background intact.
        canvas.paste(colors, (x0, y0), mask)


def render_one(package, role, spec, master_root, motif_root):
    root = Path(master_root)
    try:
        registry = json.loads((root / "registry.json").read_text(encoding="utf-8"))
        master_id = spec["master_id"]
        master = registry["masters"][master_id]
        if master["status"] != "APPROVED" or not str(master["approved_by"]).strip() or role not in master["roles"]:
            raise RenderError("No approved master for role")
        layout = master["renderer"]
        base_raw = read_checked(root, layout["base_file"], layout["base_sha256"])
        font_raw = read_checked(root, layout["font_file"], layout["font_sha256"])
        with Image.open(io.BytesIO(base_raw)) as image:
            if image.format != "PNG" or list(image.size) != master["size"]:
                raise RenderError("Invalid trusted base")
            canvas = image.convert("RGB")
        area = box(layout["text_box"], canvas.size)
        motif_area = box(layout["motif_box"], canvas.size)
        if intersects(area, motif_area):
            raise RenderError("Text and motif zones overlap")
        for region in master["locked_regions"]:
            locked = box(region["box"], canvas.size)
            if intersects(locked, area) or intersects(locked, motif_area):
                raise RenderError("Variable zones overlap locked brand pixels")
        for field in ("alt", "caption", "rights"):
            if not isinstance(spec[field], str) or not spec[field].strip():
                raise RenderError(f"Missing {field}")
        if spec["rights"] not in ("owned", "licensed", "generated"):
            raise RenderError("Unverified motif rights")
        motif = read_checked(Path(motif_root), spec["motif_file"], spec["motif_sha256"])
        with Image.open(io.BytesIO(motif)) as image:
            if getattr(image, "is_animated", False):
                raise RenderError("Animated motif unsupported")
            image = ImageOps.exif_transpose(image).convert("RGB")
            size = (motif_area[2] - motif_area[0], motif_area[3] - motif_area[1])
            if image.width < size[0] or image.height < size[1]:
                raise RenderError("Motif resolution insufficient")
            if layout.get("crop_mode", "contain") == "contain":
                fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
                pos = (motif_area[0] + (size[0] - fitted.width)//2, motif_area[1] + (size[1] - fitted.height)//2)
            elif layout["crop_mode"] == "cover":
                fitted = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
                pos = motif_area[:2]
            else:
                raise RenderError("Unknown approved crop mode")
            canvas.paste(fitted, pos)
        title = package["title"]
        paint_headline(canvas, title, spec.get("highlights", []), layout, font_raw, area)
        output = io.BytesIO()
        canvas.save(output, format="PNG", optimize=True)
        raw = output.getvalue()
        if len(raw) > assets.MAX_BYTES:
            raise RenderError("Rendered image exceeds size limit")
        record = {"master_id": master_id, "master_sha256": master["reference_sha256"],
                  "file": role + ".png", "sha256": hashlib.sha256(raw).hexdigest(),
                  "alt": spec["alt"], "caption": spec["caption"], "rights": spec["rights"]}
        visual_lock.verify(raw, record, role, root)
        return raw, record
    except (OSError, KeyError, TypeError, ValueError, visual_lock.VisualLockError) as exc:
        raise RenderError(f"Cannot render {role} with trusted master: {exc}") from exc


def render_package(package, plan, master_root, motif_root, staging_root):
    key = assets.package_id(package)
    if plan.get("package_sha256") != key or set(plan.get("assets", {})) != set(assets.ROLES):
        raise RenderError("Plan must match the final package and all required roles")
    # Compute everything before creating files. Never overwrite an existing review.
    rendered = {role: render_one(package, role, plan["assets"][role], master_root, motif_root)
                for role in assets.ROLES}
    root = Path(staging_root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / key
    target.mkdir(mode=0o700, exist_ok=False)
    manifest = {"package_sha256": key, "style": assets.STYLE, "visual_approval": "PENDING",
                "reviewer": "", "assets": {}}
    for role, (raw, record) in rendered.items():
        (target / record["file"]).write_bytes(raw)
        manifest["assets"][role] = record
    # Manifest last; incomplete staging never passes the gate.
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=config.STATE_FILE)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--motifs", type=Path, required=True)
    parser.add_argument("--masters", type=Path, default=config.VISUAL_MASTER_DIR)
    parser.add_argument("--staging", type=Path, default=config.ASSET_DIR)
    args = parser.parse_args(argv)
    try:
        package = json.loads(args.state.read_text(encoding="utf-8"))["pending"]["package"]
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        print(render_package(package, plan, args.masters, args.motifs, args.staging))
        return 0
    except (RenderError, OSError, KeyError, TypeError, ValueError) as exc:
        print(f"Asset rendering blocked: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
