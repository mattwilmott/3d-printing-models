#!/usr/bin/env python3
"""Validate rendered PNGs and their JSON metadata sidecars.

Pure Python (no bpy). Works on the working output tree (renders/out) and the
curated gallery tree (renders/gallery).

Usage:
    python3 renders/scripts/validate_renders.py --out renders/out
    python3 renders/scripts/validate_renders.py --gallery renders/gallery
    python3 renders/scripts/validate_renders.py --out renders/out --gallery renders/gallery
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scenes.registry import SCENES  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
REQUIRED_SIDECAR_KEYS = (
    "schema_version",
    "model",
    "part",
    "style",
    "scene",
    "angle",
    "tier",
    "commit",
    "resolution",
    "samples",
    "seed",
    "settings",
)
MIN_PNG_BYTES = 1024
DEFAULT_OUT = REPO_ROOT / "renders" / "out"
DEFAULT_GALLERY = REPO_ROOT / "renders" / "gallery"


def png_dimensions(path: Path) -> tuple[int, int] | None:
    """Read width/height from the IHDR chunk without decoding the image."""
    try:
        with path.open("rb") as fh:
            header = fh.read(24)
    except OSError:
        return None
    if len(header) < 24 or not header.startswith(PNG_SIGNATURE):
        return None
    if header[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", header[16:24])
    return int(width), int(height)


def image_stats(path: Path) -> dict | None:
    """Return mean/std brightness via Pillow/numpy when available."""
    try:
        from PIL import Image  # type: ignore
        import numpy as np  # type: ignore
    except Exception:
        return None
    try:
        with Image.open(path) as im:
            arr = np.asarray(im.convert("RGB"), dtype="float32")
    except Exception:
        return None
    return {
        "mean": round(float(arr.mean()), 2),
        "std": round(float(arr.std()), 2),
        "min": float(arr.min()),
        "max": float(arr.max()),
    }


def _expected_from_out(path: Path, root: Path) -> tuple[str, str, str, str] | None:
    """renders/out/<model>/<part>/<scene>/<angle>.png"""
    rel = path.relative_to(root).parts
    if len(rel) == 4 and rel[-1].endswith(".png"):
        return rel[0], rel[1], rel[2], rel[3][:-4]
    return None


def _expected_from_gallery(path: Path, root: Path) -> tuple[str, str | None, str, str, str] | None:
    """renders/gallery/<model>/<style>/<scene>-<angle>.png or
    renders/gallery/<model>/<part>/<style>/<scene>-<angle>.png"""
    rel = path.relative_to(root).parts
    if len(rel) == 3 and rel[-1].endswith(".png"):
        model, style, name = rel[0], rel[1], rel[2][:-4]
        part = None
    elif len(rel) == 4 and rel[-1].endswith(".png"):
        model, part, style, name = rel[0], rel[1], rel[2], rel[3][:-4]
    else:
        return None
    scene, sep, angle = name.rpartition("-")
    if not sep:
        return None
    return model, part, style, scene, angle


def validate_tree(root: Path, *, layout: str = "out", check_content: bool = False, min_bytes: int = MIN_PNG_BYTES) -> dict:
    """Validate every PNG under root. layout is 'out' or 'gallery'."""
    errors: list[str] = []
    warnings: list[str] = []
    entries: list[dict] = []
    if not root.exists():
        return {"root": str(root), "layout": layout, "ok": False, "count": 0,
                "errors": [f"input directory does not exist: {root}"], "warnings": [], "renders": []}

    pngs = sorted(p for p in root.rglob("*.png") if p.is_file())
    if not pngs:
        return {"root": str(root), "layout": layout, "ok": False, "count": 0,
                "errors": [f"no PNG renders found under {root}"], "warnings": [], "renders": []}

    for png in pngs:
        rel = png.relative_to(root)
        rec: dict = {"path": str(png), "rel": str(rel)}
        problems: list[str] = []
        size_bytes = png.stat().st_size
        rec["bytes"] = size_bytes
        if size_bytes < min_bytes:
            problems.append(f"PNG too small ({size_bytes} bytes < {min_bytes})")
        dims = png_dimensions(png)
        rec["dimensions"] = list(dims) if dims else None
        if dims is None:
            problems.append("not a valid PNG (bad signature or missing IHDR)")
        elif dims[0] <= 0 or dims[1] <= 0:
            problems.append(f"invalid PNG dimensions: {dims}")

        sidecar_path = png.with_suffix(".json")
        rec["sidecar"] = str(sidecar_path)
        sidecar: dict | None = None
        if not sidecar_path.is_file():
            problems.append(f"missing metadata sidecar: {sidecar_path.relative_to(root)}")
        else:
            try:
                sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
                if not isinstance(sidecar, dict):
                    raise ValueError("sidecar is not a JSON object")
            except (OSError, ValueError) as exc:
                problems.append(f"invalid sidecar JSON: {exc}")
                sidecar = None
        if sidecar is not None:
            missing = [k for k in REQUIRED_SIDECAR_KEYS if k not in sidecar]
            if missing:
                problems.append(f"sidecar missing keys: {', '.join(missing)}")
            if sidecar.get("schema_version") != 1:
                problems.append(f"unsupported sidecar schema_version: {sidecar.get('schema_version')!r}")
            res = sidecar.get("resolution")
            if dims and isinstance(res, (list, tuple)) and len(res) == 2:
                if [int(res[0]), int(res[1])] != [dims[0], dims[1]]:
                    problems.append(f"sidecar resolution {res} != PNG dimensions {list(dims)}")
            elif not isinstance(res, (list, tuple)) or len(res) != 2:
                problems.append(f"sidecar resolution malformed: {res!r}")
            scene = sidecar.get("scene")
            if scene not in SCENES:
                problems.append(f"unknown scene in sidecar: {scene!r}")
            samples = sidecar.get("samples")
            if not (isinstance(samples, int) and samples > 0):
                problems.append(f"invalid samples in sidecar: {samples!r}")
            commit = sidecar.get("commit")
            if not isinstance(commit, str) or not commit:
                problems.append("sidecar commit is empty")
            if not isinstance(sidecar.get("settings"), dict) or not sidecar["settings"]:
                problems.append("sidecar settings missing/empty")

            if layout == "out":
                expected = _expected_from_out(png, root)
                if expected is None:
                    problems.append("path does not match out layout <model>/<part>/<scene>/<angle>.png")
                else:
                    model, part, scene, angle = expected
                    if sidecar.get("model") != model:
                        problems.append(f"sidecar model {sidecar.get('model')!r} != path {model!r}")
                    if sidecar.get("part") != part:
                        problems.append(f"sidecar part {sidecar.get('part')!r} != path {part!r}")
                    if sidecar.get("scene") != scene:
                        problems.append(f"sidecar scene {sidecar.get('scene')!r} != path {scene!r}")
                    if sidecar.get("angle") != angle:
                        problems.append(f"sidecar angle {sidecar.get('angle')!r} != path {angle!r}")
            else:
                expected_g = _expected_from_gallery(png, root)
                if expected_g is None:
                    problems.append("path does not match gallery layout <model>/[<part>/]<style>/<scene>-<angle>.png")
                else:
                    model, part, style, scene, angle = expected_g
                    if sidecar.get("model") != model:
                        problems.append(f"sidecar model {sidecar.get('model')!r} != path {model!r}")
                    if sidecar.get("scene") != scene:
                        problems.append(f"sidecar scene {sidecar.get('scene')!r} != path {scene!r}")
                    if sidecar.get("angle") != angle:
                        problems.append(f"sidecar angle {sidecar.get('angle')!r} != path {angle!r}")
                    if sidecar.get("style") != style:
                        problems.append(f"sidecar style {sidecar.get('style')!r} != path {style!r}")
                    if part is not None and sidecar.get("part") != part:
                        problems.append(f"sidecar part {sidecar.get('part')!r} != path {part!r}")
                    if not isinstance(sidecar.get("gallery"), dict):
                        problems.append("gallery sidecar missing 'gallery' provenance block")

        stats = None
        if check_content and dims is not None:
            stats = image_stats(png)
            if stats is not None:
                rec["stats"] = stats
                if stats["std"] < 1.0:
                    problems.append(f"render appears blank (pixel std {stats['std']})")
                if stats["max"] < 2.0:
                    problems.append("render appears completely black")

        if problems:
            rec["errors"] = problems
            for p in problems:
                errors.append(f"{rel}: {p}")
        else:
            rec["ok"] = True
        entries.append(rec)

    return {
        "root": str(root),
        "layout": layout,
        "ok": not errors,
        "count": len(entries),
        "errors": errors,
        "warnings": warnings,
        "renders": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate render PNGs and sidecars.")
    parser.add_argument("--out", nargs="?", const=str(DEFAULT_OUT), help="validate working output tree (renders/out)")
    parser.add_argument("--gallery", nargs="?", const=str(DEFAULT_GALLERY), help="validate curated gallery tree (renders/gallery)")
    parser.add_argument("--check-content", action="store_true", help="decode images and reject black/blank renders (needs Pillow+numpy)")
    parser.add_argument("--min-bytes", type=int, default=MIN_PNG_BYTES, help="minimum PNG file size in bytes")
    parser.add_argument("--json", action="store_true", help="emit JSON report")
    args = parser.parse_args(argv)

    targets: list[tuple[Path, str]] = []
    if args.out:
        targets.append((Path(args.out).resolve(), "out"))
    if args.gallery:
        targets.append((Path(args.gallery).resolve(), "gallery"))
    if not targets:
        for candidate, layout in ((DEFAULT_OUT, "out"), (DEFAULT_GALLERY, "gallery")):
            if candidate.exists():
                targets.append((candidate, layout))
        if not targets:
            print("error: nothing to validate (no --out/--gallery and no render trees exist)", file=sys.stderr)
            return 2

    reports = [validate_tree(path, layout=layout, check_content=args.check_content, min_bytes=args.min_bytes)
               for path, layout in targets]
    ok = all(r["ok"] for r in reports)
    if args.json:
        print(json.dumps({"ok": ok, "reports": reports}, indent=2))
    else:
        for r in reports:
            label = "out" if r["layout"] == "out" else "gallery"
            print(f"[{label}] {r['root']}: {r['count']} render(s)")
            for e in r["errors"]:
                print(f"  error: {e}", file=sys.stderr)
        print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
