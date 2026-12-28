"""Final-tier stills: discovery, gallery promotion, contact sheets and manifest.

Pure Python (no bpy). Wraps the existing ``gallery.py`` discovery/promotion
and ``build_contact_sheet.py`` tiling so the final-tier PBR stills can be
published as a curated set with a machine-readable manifest.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from renders.scripts import gallery as gallery_mod
from renders.scripts.manifest import Manifest

STILLS_MANIFEST_SCHEMA = 1


@dataclass
class StillEntry:
    model: str
    part: str
    primary: bool
    style: str
    scene: str
    angle: str
    path: Path
    sidecar: Path
    tier: str
    pbr: bool
    sha256: str = ""
    resolution: list[int] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "part": self.part,
            "primary": self.primary,
            "style": self.style,
            "scene": self.scene,
            "angle": self.angle,
            "path": str(self.path),
            "sidecar": str(self.sidecar),
            "tier": self.tier,
            "pbr": self.pbr,
            "sha256": self.sha256,
            "resolution": self.resolution,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_sidecar(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _sidecar_resolution(sidecar: dict[str, Any], path: Path) -> list[int] | None:
    res = sidecar.get("resolution")
    if isinstance(res, (list, tuple)) and len(res) == 2:
        try:
            return [int(res[0]), int(res[1])]
        except (TypeError, ValueError):
            pass
    try:
        from renders.scripts.validate_renders import png_dimensions

        dims = png_dimensions(path)
        if dims:
            return [int(dims[0]), int(dims[1])]
    except Exception:
        pass
    return None


def collect_stills(
    out_root: str | Path,
    manifest: Manifest,
    *,
    models: Iterable[str] | None = None,
    styles: Iterable[str] | None = None,
    scenes: Iterable[str] | None = None,
    final_only: bool = True,
    require_pbr: bool = False,
) -> list[StillEntry]:
    """Discover still renders under ``<out>/<model>/<part>/<scene>/<angle>.png``.

    ``final_only`` keeps only images whose sidecar says ``tier == 'final'`` (or
    that are tracked in the gallery, where previews are allowed for models
    without final renders). ``require_pbr`` additionally requires PBR usage.
    """
    out_path = Path(out_root)
    model_filter = {m for m in (models or []) if m and m != "all"}
    style_filter = {s for s in (styles or []) if s and s != "all"}
    scene_filter = {s for s in (scenes or []) if s and s != "all"}
    entries: list[StillEntry] = []
    if not out_path.is_dir():
        return entries
    for model in manifest.models:
        if model_filter and model.id not in model_filter and model.folder not in model_filter:
            continue
        primary = model.primary_part()
        for part in model.parts:
            part_root = out_path / model.id / part.id
            if not part_root.is_dir():
                continue
            for scene_dir in sorted(p for p in part_root.iterdir() if p.is_dir()):
                scene = scene_dir.name
                if scene not in model.scenes:
                    continue
                if scene_filter and scene not in scene_filter:
                    continue
                from renders.scenes.registry import SCENES

                spec = SCENES.get(scene)
                style = spec.style if spec else "other"
                if style_filter and style not in style_filter:
                    continue
                for png in sorted(scene_dir.glob("*.png")):
                    sidecar_path = png.with_suffix(".json")
                    sidecar = _load_sidecar(sidecar_path)
                    tier = str(sidecar.get("tier") or "preview")
                    pbr_block = sidecar.get("pbr") or {}
                    pbr_used = bool(pbr_block.get("enabled") and (pbr_block.get("families") or pbr_block.get("hdri")))
                    if final_only and tier != "final":
                        continue
                    if require_pbr and not pbr_used:
                        continue
                    entries.append(
                        StillEntry(
                            model=model.id,
                            part=part.id,
                            primary=part.id == primary.id,
                            style=style,
                            scene=scene,
                            angle=png.stem,
                            path=png,
                            sidecar=sidecar_path,
                            tier=tier,
                            pbr=pbr_used,
                            sha256=sha256_file(png),
                            resolution=_sidecar_resolution(sidecar, png),
                        )
                    )
    return entries


def write_stills_manifest(
    entries: Iterable[StillEntry],
    path: str | Path,
    *,
    root: str | Path | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write a JSON manifest describing the still set (relative paths when ``root`` given)."""
    dest = Path(path)
    root_path = Path(root).resolve() if root else None
    items: list[dict[str, Any]] = []
    for entry in entries:
        data = entry.to_dict()
        if root_path is not None:
            try:
                data["path"] = str(Path(entry.path).resolve().relative_to(root_path))
                data["sidecar"] = str(Path(entry.sidecar).resolve().relative_to(root_path))
            except ValueError:
                pass
        items.append(data)
    payload = {
        "schema_version": STILLS_MANIFEST_SCHEMA,
        "count": len(items),
        "final_count": sum(1 for i in items if i["tier"] == "final"),
        "pbr_count": sum(1 for i in items if i["pbr"]),
        "stills": items,
    }
    if extra:
        payload.update(extra)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def promote_stills(
    manifest: Manifest,
    out_root: str | Path,
    gallery_root: str | Path,
    *,
    curated_only: bool = False,
    models: list[str] | None = None,
    styles: list[str] | None = None,
    scenes: list[str] | None = None,
    copy: bool = True,
) -> list[dict[str, Any]]:
    """Promote rendered stills into the curated gallery and return sidecars."""
    entries = gallery_mod.discover(
        manifest,
        Path(out_root).resolve(),
        Path(gallery_root).resolve(),
        curated_only=curated_only,
        models=models,
        styles=styles,
        scenes=scenes,
    )
    promoted: list[dict[str, Any]] = []
    for entry in entries:
        gallery_mod.promote(entry, manifest, out_root=Path(out_root).resolve(), gallery_root=Path(gallery_root).resolve(), copy=copy)
        promoted.append({"model": entry.model, "part": entry.part, "style": entry.style, "scene": entry.scene, "angle": entry.angle, "path": str(entry.dest_png), "curated": entry.curated})
    return promoted


def build_contact_sheets(
    entries: list[StillEntry],
    out_dir: str | Path,
    *,
    src: str | Path | None = None,
    cols: int = 4,
) -> list[dict[str, Any]]:
    """Tile ``entries`` into labelled contact-sheet PNGs grouped by model."""
    from collections import defaultdict

    from renders.scripts import build_contact_sheet as bcs

    groups: dict[str, list[Path]] = defaultdict(list)
    for entry in entries:
        key = f"{entry.model}__{entry.part}" if not entry.primary else entry.model
        groups[key].append(entry.path)
    if not groups:
        return []
    base = Path(out_dir)
    sheets: list[dict[str, Any]] = []
    source_root = Path(src) if src else None
    for key in sorted(groups):
        paths = groups[key]
        title = key.replace("__", " / ")
        if source_root is not None:
            try:
                info = bcs.build_sheet(paths, source_root, base / f"{bcs._slug(key)}.png", title=title, cols=cols)
            except Exception:
                info = bcs.build_sheet(paths, paths[0].parent, base / f"{bcs._slug(key)}.png", title=title, cols=cols)
        else:
            # Build a synthetic relative structure for labels.
            info = _build_sheet_direct(paths, base / f"{bcs._slug(key)}.png", title=title, cols=cols)
        info["group"] = key
        sheets.append(info)
    return sheets


def _build_sheet_direct(paths: list[Path], out_path: Path, *, title: str, cols: int = 4) -> dict[str, Any]:
    """Contact sheet whose captions come from the render paths, no shared src root."""
    from PIL import Image, ImageDraw

    from renders.scripts import build_contact_sheet as bcs

    cols = max(1, cols)
    rows = (len(paths) + cols - 1) // cols
    tile_w = bcs.THUMB_W + bcs.PAD
    tile_h = bcs.THUMB_H + bcs.LABEL_H + bcs.PAD
    width = bcs.PAD + cols * tile_w
    height = bcs.PAD + bcs.HEADER_H + rows * tile_h
    sheet = Image.new("RGB", (width, height), bcs.BG)
    draw = ImageDraw.Draw(sheet)
    title_font = bcs._fonts(20)
    label_font = bcs._fonts(12)
    small_font = bcs._fonts(11)
    draw.text((bcs.PAD, 12), title, fill=bcs.TEXT, font=title_font)
    draw.text((bcs.PAD, 34), f"{len(paths)} still(s)", fill=bcs.MUTED, font=small_font)
    for index, png in enumerate(paths):
        col = index % cols
        row = index // cols
        x = bcs.PAD + col * tile_w
        y = bcs.PAD + bcs.HEADER_H + row * tile_h
        draw.rectangle([x, y, x + bcs.THUMB_W, y + bcs.THUMB_H], fill=bcs.TILE_BG)
        try:
            thumb = bcs._fit_image(png, bcs.THUMB_W, bcs.THUMB_H)
            ox = x + (bcs.THUMB_W - thumb.width) // 2
            oy = y + (bcs.THUMB_H - thumb.height) // 2
            sheet.paste(thumb, (ox, oy))
        except Exception as exc:  # noqa: BLE001
            draw.text((x + 8, y + 8), f"unreadable: {exc}", fill=(230, 120, 110), font=small_font)
        parts = png.parts
        scene = parts[-2] if len(parts) >= 2 else ""
        draw.text((x + 2, y + bcs.THUMB_H + 5), scene[:44], fill=bcs.TEXT, font=label_font)
        draw.text((x + 2, y + bcs.THUMB_H + 23), png.stem[:52], fill=bcs.MUTED, font=small_font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG", optimize=True)
    return {"sheet": str(out_path), "images": [str(p) for p in paths], "count": len(paths), "size": [width, height]}
