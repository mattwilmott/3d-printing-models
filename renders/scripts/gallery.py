#!/usr/bin/env python3
"""Promote rendered images from the working tree into the curated gallery.

Copies PNGs (and enriched metadata sidecars) from renders/out to
renders/gallery, renaming scenes into a stable, human-friendly layout:

    renders/gallery/<model-id>/<style>/<scene>-<angle>.png        (primary part)
    renders/gallery/<model-id>/<part-id>/<style>/<scene>-<angle>.png
    renders/gallery/<model-id>/<part-id>/<style>/<scene>-<angle>.json

Pure Python (no bpy).

Usage:
    python3 renders/scripts/gallery.py --from renders/out --to renders/gallery --curated
    python3 renders/scripts/gallery.py --from renders/out --to renders/gallery --model wall-hook --style clean
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scripts.manifest import Manifest, load_manifest  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "renders" / "config.yaml"
DEFAULT_OUT = REPO_ROOT / "renders" / "out"
DEFAULT_GALLERY = REPO_ROOT / "renders" / "gallery"
SCHEMA_VERSION = 1


@dataclass
class GalleryEntry:
    model: str
    part: str
    primary: bool
    style: str
    scene: str
    angle: str
    source_png: Path
    source_sidecar: Path
    dest_png: Path
    dest_sidecar: Path
    curated: bool


def _split(values: list[str] | None) -> list[str]:
    tokens: list[str] = []
    for item in values or []:
        tokens.extend(t.strip() for t in str(item).split(",") if t.strip())
    return tokens


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dest_for(model, part, style: str, scene: str, angle: str, gallery_root: Path, is_primary: bool) -> Path:
    name = f"{scene}-{angle}"
    if is_primary:
        return gallery_root / model.id / style / name
    return gallery_root / model.id / part.id / style / name


def _curated_keys(manifest: Manifest, model) -> set[tuple[str | None, str, str]]:
    keys: set[tuple[str | None, str, str]] = set()
    for entry in model.curated:
        scene = entry.get("scene")
        angle = entry.get("angle")
        part = entry.get("part")
        if scene and angle:
            keys.add((part, scene, angle))
    return keys


def discover(manifest: Manifest, out_root: Path, gallery_root: Path, *, curated_only: bool,
             models: list[str] | None = None, styles: list[str] | None = None,
             scenes: list[str] | None = None) -> list[GalleryEntry]:
    """Find rendered PNGs in out_root and map them to gallery destinations."""
    model_filter = set(_split(models)) if models else set()
    style_filter = set(_split(styles)) if styles else set()
    scene_filter = set(_split(scenes)) if scenes else set()
    if "all" in model_filter:
        model_filter = set()
    if "all" in style_filter:
        style_filter = set()
    if "all" in scene_filter:
        scene_filter = set()

    entries: list[GalleryEntry] = []
    for model in manifest.models:
        if model_filter and not any(tok in (model.id, model.folder) for tok in model_filter):
            continue
        primary = model.primary_part()
        curated = _curated_keys(manifest, model)
        for part in model.parts:
            part_root = out_root / model.id / part.id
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
                    angle = png.stem
                    sidecar = png.with_suffix(".json")
                    is_primary = part.id == primary.id
                    part_curated = (part.id, scene, angle) in curated
                    primary_curated = (None, scene, angle) in curated
                    is_curated = part_curated or (is_primary and primary_curated)
                    if curated_only and not is_curated:
                        continue
                    dest_base = _dest_for(model, part, style, scene, angle, gallery_root, is_primary)
                    entries.append(GalleryEntry(
                        model=model.id,
                        part=part.id,
                        primary=is_primary,
                        style=style,
                        scene=scene,
                        angle=angle,
                        source_png=png,
                        source_sidecar=sidecar,
                        dest_png=dest_base.with_suffix(".png"),
                        dest_sidecar=dest_base.with_suffix(".json"),
                        curated=is_curated,
                    ))
    return entries


def promote(entry: GalleryEntry, manifest: Manifest, *, out_root: Path, gallery_root: Path,
            copy: bool = True) -> dict:
    """Copy a rendered PNG to the gallery and write an enriched sidecar."""
    if not entry.source_png.is_file():
        raise FileNotFoundError(f"source render missing: {entry.source_png}")
    if entry.source_png.stat().st_size == 0:
        raise ValueError(f"source render is empty: {entry.source_png}")
    entry.dest_png.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        shutil.copy2(entry.source_png, entry.dest_png)

    sidecar: dict = {}
    if entry.source_sidecar.is_file():
        try:
            loaded = json.loads(entry.source_sidecar.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                sidecar = loaded
        except (OSError, ValueError):
            sidecar = {}
    try:
        source_rel = str(entry.source_png.resolve().relative_to(out_root.resolve()))
    except ValueError:
        source_rel = str(entry.source_png)
    try:
        gallery_rel = str(entry.dest_png.resolve().relative_to(gallery_root.resolve()))
    except ValueError:
        gallery_rel = str(entry.dest_png)

    model = manifest.model(entry.model)
    sidecar.update({
        "schema_version": sidecar.get("schema_version", SCHEMA_VERSION),
        "model": entry.model,
        "model_name": sidecar.get("model_name", model.name),
        "part": entry.part,
        "style": entry.style,
        "scene": entry.scene,
        "angle": entry.angle,
        "gallery": {
            "path": gallery_rel,
            "source": source_rel,
            "curated": entry.curated,
            "primary_part": entry.primary,
            "sha256": _sha256(entry.dest_png),
        },
    })
    entry.dest_sidecar.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    return sidecar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Promote rendered PNGs into the curated gallery.")
    parser.add_argument("--from", dest="src", default=str(DEFAULT_OUT), help="rendered output root (default: renders/out)")
    parser.add_argument("--to", dest="dst", default=str(DEFAULT_GALLERY), help="gallery root (default: renders/gallery)")
    parser.add_argument("--curated", action="store_true", help="only promote manifest 'curated' entries")
    parser.add_argument("--model", action="append", help="model id/folder, comma list or 'all'")
    parser.add_argument("--style", action="append", help="style bucket (clean|printer|lifelike|household|outdoor), comma list or 'all'")
    parser.add_argument("--scene", action="append", help="scene name, comma list or 'all'")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="path to config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="list planned promotions without copying")
    parser.add_argument("--json", action="store_true", help="emit JSON summary")
    args = parser.parse_args(argv)

    manifest = load_manifest(Path(args.manifest).resolve(), repo_root=REPO_ROOT)
    out_root = Path(args.src).resolve()
    gallery_root = Path(args.dst).resolve()
    if not out_root.is_dir():
        print(f"error: rendered output root not found: {out_root}", file=sys.stderr)
        return 2

    entries = discover(manifest, out_root, gallery_root, curated_only=args.curated,
                       models=args.model, styles=args.style, scenes=args.scene)
    if not entries:
        print("error: no matching renders found to promote", file=sys.stderr)
        return 1

    promoted: list[dict] = []
    errors: list[str] = []
    for entry in entries:
        item = {
            "model": entry.model,
            "part": entry.part,
            "style": entry.style,
            "scene": entry.scene,
            "angle": entry.angle,
            "curated": entry.curated,
            "from": str(entry.source_png),
            "to": str(entry.dest_png),
        }
        if args.dry_run:
            promoted.append(item)
            continue
        try:
            promote(entry, manifest, out_root=out_root, gallery_root=gallery_root)
            promoted.append(item)
        except (OSError, ValueError) as exc:
            errors.append(f"{entry.source_png}: {exc}")

    if args.json:
        print(json.dumps({"ok": not errors, "promoted": promoted, "errors": errors}, indent=2))
    else:
        for item in promoted:
            rel = Path(item["to"]).resolve()
            try:
                rel = rel.relative_to(REPO_ROOT)
            except ValueError:
                pass
            print(f"{'[dry-run] ' if args.dry_run else ''}{rel}")
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        print(f"{'Would promote' if args.dry_run else 'Promoted'} {len(promoted)} render(s)"
              + (f", {len(errors)} error(s)" if errors else ""))
    if errors:
        return 1
    if not args.dry_run:
        from renders.scripts.validate_renders import validate_tree

        report = validate_tree(gallery_root, layout="gallery")
        if not report["ok"]:
            for err in report["errors"]:
                print(f"gallery validation error: {err}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
