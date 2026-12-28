#!/usr/bin/env python3
"""Validate the render manifest, model STLs, materials and scene modules.

Runs with the system Python (no bpy required). Exits non-zero when any
problem is found so it can be wired into pre-commit / CI / Taskfile.

Usage:
    python3 renders/scripts/validate_assets.py [--manifest PATH] [--json] [--skip-shell] [--skip-stl] [--skip-pbr-hashes]
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.materials import pbr as pbr_lib  # noqa: E402
from renders.scripts.manifest import load_manifest, validate_manifest  # noqa: E402
from renders.scripts.stl import STLParseError, parse_stl  # noqa: E402
from renders.scenes.registry import SCENES  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "renders" / "config.yaml"
REQUIRED_SIDECAR_FIELDS = ("schema_version", "model", "style", "angle", "scene", "commit", "settings")


def check_scene_modules() -> list[str]:
    """Ensure every registered scene module exists and exposes build(scene, params)."""
    errors: list[str] = []
    for name, spec in sorted(SCENES.items()):
        path = REPO_ROOT / (spec.module.replace(".", "/") + ".py")
        if not path.is_file():
            errors.append(f"scene {name!r}: module file missing: {path.relative_to(REPO_ROOT)}")
            continue
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (OSError, SyntaxError) as exc:
            errors.append(f"scene {name!r}: cannot parse {path.relative_to(REPO_ROOT)}: {exc}")
            continue
        builds = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "build"]
        if not builds:
            errors.append(f"scene {name!r}: {path.relative_to(REPO_ROOT)} has no top-level build() function")
            continue
        fn = builds[0]
        # build(scene, params=None) must accept at least two positional args.
        pos = [a for a in fn.args.args if a.arg not in ("self", "cls")]
        if len(pos) < 2:
            errors.append(f"scene {name!r}: build() must accept (scene, params)")
        if not any(isinstance(n, ast.Return) for n in ast.walk(fn)):
            errors.append(f"scene {name!r}: build() never returns scene metadata")
        if spec.style not in STYLE_NAMES:
            errors.append(f"scene {name!r}: unknown style {spec.style!r}")
    return errors


def check_asset_library(manifest: Any, *, files: bool = True) -> dict:
    """Validate the props asset library manifest and its GLB files."""
    from renders.stage import placement

    props_root = Path(getattr(manifest, "props_root", REPO_ROOT / "renders" / "assets" / "props"))
    props_manifest = props_root / "manifest.yaml"
    if not props_manifest.is_file():
        return {"ok": False, "errors": [f"props manifest not found: {props_manifest}"], "props": 0, "bytes": 0}
    report = placement.validate_props_manifest(props_manifest, check_files=files, check_hashes=True, check_bounds=True)
    return {
        "ok": report["ok"],
        "errors": list(report.get("errors") or []),
        "warnings": list(report.get("warnings") or []),
        "props": report.get("props", 0),
        "bytes": report.get("bytes", 0),
        "manifest": str(props_manifest),
    }


def check_scene_libraries(manifest: Any = None, *, check_film: bool = True, check_briefs: bool = True) -> dict:
    """Validate scene brief YAML files and film project YAML files."""
    from renders.film.project import FilmValidationError, load_film_yaml
    from renders.llm.schema import SchemaError, validate_brief

    errors: list[str] = []
    briefs: list[str] = []
    films: list[str] = []
    brief_rel = (manifest.pipeline.get("briefs_root") if manifest is not None else None) or "renders/scenes/briefs"
    brief_dir = Path(brief_rel) if Path(brief_rel).is_absolute() else REPO_ROOT / brief_rel
    for path in (sorted(brief_dir.glob("*.yaml")) if brief_dir.is_dir() and check_briefs else []):
        try:
            import yaml

            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            validate_brief(data)
            briefs.append(path.name)
        except (SchemaError, Exception) as exc:  # noqa: BLE001
            errors.append(f"brief {path.name}: {exc}")
    film_paths = sorted((REPO_ROOT / "renders" / "film").glob("*.yaml")) if (REPO_ROOT / "renders" / "film").is_dir() else []
    for path in (film_paths if check_film else []):
        try:
            load_film_yaml(path, project_id=path.stem)
            films.append(path.name)
        except (FilmValidationError, Exception) as exc:  # noqa: BLE001
            errors.append(f"film {path.name}: {exc}")
    return {"ok": not errors, "briefs": briefs, "films": films, "errors": errors}


def check_assets(
    manifest_path: Path,
    *,
    stl: bool = True,
    pbr_hashes: bool = True,
    props: bool = True,
    libraries: bool = True,
    film: bool = True,
    briefs: bool = True,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    manifest = load_manifest(manifest_path, repo_root=REPO_ROOT)
    errors.extend(validate_manifest(manifest, check_files=True, check_stl=False))

    assets_report = None
    try:
        assets_report = pbr_lib.validate_asset_manifests(manifest.assets_root, verify_hashes=pbr_hashes)
        errors.extend(assets_report["errors"])
        warnings.extend(assets_report["warnings"])
    except Exception as exc:
        errors.append(f"PBR assets: {exc}")

    models_report: list[dict] = []
    for model in manifest.models:
        parts_report = []
        model_dir = manifest.models_root / model.folder
        for part in model.parts:
            path = model.resolve_path(part, manifest.models_root)
            entry: dict = {"id": part.id, "file": part.file, "path": str(path), "exists": path.is_file(), "primary": part.primary}
            if path.is_file():
                entry["bytes"] = path.stat().st_size
                if entry["bytes"] == 0:
                    errors.append(f"{model.id}/{part.id}: STL is empty")
                if stl:
                    try:
                        stats = parse_stl(path)
                        entry["format"] = stats.format
                        entry["triangles"] = stats.triangles
                        entry["vertices"] = stats.vertices
                        entry["size_mm"] = list(stats.size)
                        if stats.triangles <= 0:
                            errors.append(f"{model.id}/{part.id}: STL contains no triangles")
                        if stats.surface_area <= 0:
                            errors.append(f"{model.id}/{part.id}: STL surface area is not positive")
                        for dim in stats.size:
                            if dim <= 0:
                                errors.append(f"{model.id}/{part.id}: STL has a zero/negative dimension {stats.size}")
                    except STLParseError as exc:
                        errors.append(f"{model.id}/{part.id}: {exc}")
            else:
                errors.append(f"{model.id}/{part.id}: STL missing: {path}")
            parts_report.append(entry)
        # Extra non-STL source files in the model folder are fine (e.g. FreeCAD .FCStd).
        extras = sorted(p.name for p in model_dir.iterdir() if p.is_file()) if model_dir.is_dir() else []
        declared = {p.file for p in model.parts}
        undeclared = [name for name in extras if name.lower().endswith(".stl") and name not in declared]
        for name in undeclared:
            warnings.append(f"{model.id}: STL in folder not referenced by manifest: {name}")
        models_report.append({
            "id": model.id,
            "name": model.name,
            "folder": model.folder,
            "material": model.material,
            "colour": model.colour,
            "printers": model.printers,
            "scenes": model.scenes,
            "curated": model.curated,
            "parts": parts_report,
            "other_files": [n for n in extras if not n.lower().endswith(".stl")],
        })

    errors.extend(check_scene_modules())

    props_report = None
    if props:
        try:
            props_report = check_asset_library(manifest)
            errors.extend(props_report["errors"])
            warnings.extend(props_report.get("warnings") or [])
        except Exception as exc:  # noqa: BLE001
            errors.append(f"props library: {exc}")

    libraries_report = None
    if libraries:
        try:
            libraries_report = check_scene_libraries(manifest, check_film=film, check_briefs=briefs)
            errors.extend(libraries_report["errors"])
        except Exception as exc:  # noqa: BLE001
            errors.append(f"scene libraries: {exc}")

    return {
        "ok": not errors,
        "manifest": str(manifest_path),
        "models": models_report,
        "scenes": sorted(SCENES.keys()),
        "pbr_assets": assets_report,
        "props_library": props_report,
        "libraries": libraries_report,
        "errors": errors,
        "warnings": warnings,
    }


STYLE_NAMES = ("clean", "printer", "lifelike", "household", "outdoor")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate render manifest, STL assets and scene modules.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="path to config.yaml")
    parser.add_argument("--skip-stl", action="store_true", help="skip parsing STL contents (faster)")
    parser.add_argument("--skip-pbr-hashes", action="store_true", help="skip sha256 verification of PBR/HDRI assets")
    parser.add_argument("--skip-shell", action="store_true", help="accepted for compatibility (scene AST checks always run)")
    parser.add_argument("--skip-props", action="store_true", help="skip the props asset library manifest/GLB checks")
    parser.add_argument("--skip-briefs", action="store_true", help="skip brief and film YAML validation")
    parser.add_argument("--skip-film", action="store_true", help="skip film project YAML validation")
    parser.add_argument("--json", action="store_true", help="emit JSON report")
    args = parser.parse_args(argv)

    path = Path(args.manifest).resolve()
    if not path.is_file():
        print(f"error: manifest not found: {path}", file=sys.stderr)
        return 2
    try:
        report = check_assets(
            path,
            stl=not args.skip_stl,
            pbr_hashes=not args.skip_pbr_hashes,
            props=not args.skip_props,
            libraries=not (args.skip_briefs and args.skip_film),
            briefs=not args.skip_briefs,
            film=not args.skip_film,
        )
    except Exception as exc:  # manifest parse/load errors
        if args.json:
            print(json.dumps({"ok": False, "errors": [str(exc)], "warnings": []}, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Manifest: {report['manifest']}")
        print(f"Models: {len(report['models'])}, scenes: {len(report['scenes'])}")
        assets = report.get("pbr_assets") or {}
        if assets:
            mb = assets.get("total_bytes", 0) / (1024 * 1024)
            print(
                f"PBR assets: {len(assets.get('families') or {})} families, "
                f"{len(assets.get('hdris') or {})} HDRIs, {mb:.1f} MiB ({assets.get('assets_root')})"
            )
        props_report = report.get("props_library") or {}
        if props_report:
            print(f"Props library: {props_report.get('props', 0)} props, {props_report.get('bytes', 0) / (1024 * 1024):.1f} MiB")
        libraries = report.get("libraries") or {}
        if libraries:
            print(f"Briefs: {len(libraries.get('briefs') or [])}, film projects: {len(libraries.get('films') or [])}")
        for m in report["models"]:
            print(f"  - {m['id']}: {len(m['parts'])} part(s), {len(m['scenes'])} scene(s), {len(m['curated'])} curated")
            for p in m["parts"]:
                if "triangles" in p:
                    size = "x".join(f"{v:g}" for v in p["size_mm"])
                    print(f"      {p['id']}: {p['format']} STL, {p['triangles']} tris, {size} mm")
        for w in report["warnings"]:
            print(f"warning: {w}")
        for e in report["errors"]:
            print(f"error: {e}", file=sys.stderr)
        print("OK" if report["ok"] else f"FAILED ({len(report['errors'])} error(s))")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
