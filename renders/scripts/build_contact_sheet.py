#!/usr/bin/env python3
"""Build labelled contact-sheet PNGs from rendered images.

Pure Python; needs Pillow (PIL). Groups renders by model/part and scene style,
then tiles thumbnails into a labelled PNG per group.

Usage:
    python3 renders/scripts/build_contact_sheet.py --src renders/out --out renders/out/contact_sheets
    python3 renders/scripts/build_contact_sheet.py --src renders/gallery --out renders/gallery/contact_sheets --group model
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_SRC = REPO_ROOT / "renders" / "out"
DEFAULT_OUT = REPO_ROOT / "renders" / "out" / "contact_sheets"
THUMB_W, THUMB_H = 320, 240
PAD = 14
LABEL_H = 44
HEADER_H = 46
BG = (24, 26, 30)
TILE_BG = (34, 37, 42)
TEXT = (235, 232, 226)
MUTED = (158, 162, 168)


def _fonts(size: int):
    from PIL import ImageFont

    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _fit_image(path: Path, width: int, height: int):
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((width, height), Image.LANCZOS)
        return im.copy()


def _label_for(png: Path, src: Path) -> tuple[str, str]:
    rel = png.relative_to(src).parts
    if len(rel) == 4:
        # out: <model>/<part>/<scene>/<angle>.png
        return rel[2], f"{rel[2]} / {rel[3][:-4]}"
    if len(rel) >= 3:
        # gallery: <model>/[<part>/]<style>/<scene>-<angle>.png
        return rel[-2], rel[-1][:-4]
    return png.parent.name, png.stem


def _group_key(png: Path, src: Path, group_mode: str) -> str:
    rel = png.relative_to(src).parts
    if group_mode == "scene":
        return rel[-2] if len(rel) >= 2 else "renders"
    if len(rel) == 4:
        return f"{rel[0]}__{rel[1]}"
    if len(rel) >= 3:
        return rel[0]
    return "renders"


def _slug(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text).strip("_") or "renders"


def build_sheet(images: list[Path], src: Path, out_path: Path, *, title: str, cols: int = 4) -> dict:
    from PIL import Image, ImageDraw

    cols = max(1, cols)
    rows = (len(images) + cols - 1) // cols
    tile_w = THUMB_W + PAD
    tile_h = THUMB_H + LABEL_H + PAD
    width = PAD + cols * tile_w
    height = PAD + HEADER_H + rows * tile_h
    sheet = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(sheet)
    title_font = _fonts(20)
    label_font = _fonts(12)
    small_font = _fonts(11)
    draw.text((PAD, 12), title, fill=TEXT, font=title_font)
    draw.text((PAD, 34), f"{len(images)} render(s)", fill=MUTED, font=small_font)

    for index, png in enumerate(images):
        col = index % cols
        row = index // cols
        x = PAD + col * tile_w
        y = PAD + HEADER_H + row * tile_h
        draw.rectangle([x, y, x + THUMB_W, y + THUMB_H], fill=TILE_BG)
        try:
            thumb = _fit_image(png, THUMB_W, THUMB_H)
            ox = x + (THUMB_W - thumb.width) // 2
            oy = y + (THUMB_H - thumb.height) // 2
            sheet.paste(thumb, (ox, oy))
        except Exception as exc:
            draw.text((x + 8, y + 8), f"unreadable: {exc}", fill=(230, 120, 110), font=small_font)
        _, caption = _label_for(png, src)
        rel_parts = png.relative_to(src).parts
        detail = " / ".join(rel_parts[:-1]) if len(rel_parts) > 1 else ""
        draw.text((x + 2, y + THUMB_H + 5), caption[:44], fill=TEXT, font=label_font)
        draw.text((x + 2, y + THUMB_H + 23), detail[:52], fill=MUTED, font=small_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG", optimize=True)
    return {"sheet": str(out_path), "images": [str(p) for p in images], "count": len(images),
            "size": [width, height]}


def build_all(src: Path, out_dir: Path, *, group_mode: str = "model", cols: int = 4,
              manifest: str | None = None) -> dict:
    pngs = sorted(p for p in src.rglob("*.png") if p.is_file())
    # Avoid including previously generated contact sheets when re-running.
    try:
        out_rel = out_dir.resolve().relative_to(src.resolve())
        pngs = [p for p in pngs if out_rel not in p.resolve().relative_to(src.resolve()).parents]
    except ValueError:
        pass
    if not pngs:
        return {"ok": False, "sheets": [], "errors": [f"no PNG renders found under {src}"]}

    groups: dict[str, list[Path]] = defaultdict(list)
    for png in pngs:
        groups[_group_key(png, src, group_mode)].append(png)

    sheets: list[dict] = []
    from renders.scripts.validate_renders import png_dimensions

    for key in sorted(groups):
        info = build_sheet(groups[key], src, out_dir / f"{_slug(key)}.png", title=key.replace("__", " / "), cols=cols)
        info["group"] = key
        sheets.append(info)
    return {"ok": all(png_dimensions(Path(s["sheet"])) is not None for s in sheets),
            "sheets": sheets, "errors": []}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build labelled contact sheets from renders.")
    parser.add_argument("--src", default=str(DEFAULT_SRC), help="rendered output or gallery root")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="directory for contact-sheet PNGs")
    parser.add_argument("--group", choices=["model", "scene"], default="model", help="how to split sheets")
    parser.add_argument("--cols", type=int, default=4, help="thumbnail columns per sheet")
    parser.add_argument("--json", action="store_true", help="emit JSON summary")
    args = parser.parse_args(argv)

    src = Path(args.src).resolve()
    out_dir = Path(args.out).resolve()
    if not src.is_dir():
        print(f"error: source directory not found: {src}", file=sys.stderr)
        return 2
    try:
        import PIL  # noqa: F401
    except Exception:
        print("error: Pillow is required to build contact sheets (pip install pillow)", file=sys.stderr)
        return 2

    result = build_all(src, out_dir, group_mode=args.group, cols=args.cols)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for sheet in result["sheets"]:
            size = "x".join(str(v) for v in sheet["size"])
            print(f"{sheet['sheet']} ({sheet['count']} images, {size})")
        for err in result["errors"]:
            print(f"error: {err}", file=sys.stderr)
    return 0 if result["ok"] and not result["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
