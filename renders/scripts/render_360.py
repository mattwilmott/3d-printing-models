#!/usr/bin/env python3
"""Render 360 environment outputs (equirectangular panorama and/or turntable orbit).

Run inside headless Blender:

    blender -b --factory-startup -P renders/scripts/render_360.py -- \
        --model <id|folder|stl-stem|comma-list|all> \
        [--part <part-id>] [--scene <scene>] [--tier preview|final] \
        [--mode pano|orbit|both] [--frames N] [--fps N] [--angle NAME] \
        [--format png|exr] [--resolution WxH] [--samples N] [--out DIR] \
        [--pbr|--no-pbr] [--assets-root DIR] [--skip-existing] \
        [--manifest PATH] [--dry-run]

Outputs live under ``<out>/<model>/<part>/environments/<scene>/`` as
``pano.<png|exr>`` and/or ``orbit/frame_####.png`` + ``orbit.mp4`` with JSON
sidecars. Scene is chosen from ``--scene`` or the model's first scene when
omitted; tier defaults drive pano/orbit resolution and samples.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scripts.camera import parse_resolution  # noqa: E402
from renders.scripts.manifest import ManifestError, load_manifest  # noqa: E402
from renders.stage.environment360 import EnvironmentError, EnvironmentSpec  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "renders" / "config.yaml"
DEFAULT_OUT = REPO_ROOT / "renders" / "out"


def _raw_args(argv: list[str] | None = None) -> list[str]:
    argv = sys.argv if argv is None else argv
    if "--" in argv:
        return argv[argv.index("--") + 1 :]
    return argv[1:]


def _split(values: list[str] | None) -> list[str]:
    out: list[str] = []
    for item in values or []:
        out.extend(t.strip() for t in str(item).split(",") if t.strip())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="render_360.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--model", action="append", required=True, help="Model id/folder/stl stem, comma list, or 'all'")
    p.add_argument("--part", default=None, help="Part id (defaults to the primary part)")
    p.add_argument("--scene", default=None, help="Scene name (defaults to the model's first scene or environment default)")
    p.add_argument("--tier", choices=["preview", "final"], default="preview")
    p.add_argument("--mode", choices=["pano", "orbit", "both"], default=None, help="Output mode (default environments.defaults.mode)")
    p.add_argument("--frames", type=int, default=None, help="Orbit frame count")
    p.add_argument("--fps", type=float, default=None, help="Orbit clip fps")
    p.add_argument("--angle", default="three_quarter", help="Base camera angle preset")
    p.add_argument("--format", dest="image_format", choices=["png", "exr"], default="png", help="Panorama image format")
    p.add_argument("--resolution", default=None, help="Override pano resolution WxH (default from tier/environments)")
    p.add_argument("--orbit-resolution", default=None, help="Override orbit frame resolution WxH")
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    p.add_argument("--pbr", dest="pbr", action="store_true", default=None)
    p.add_argument("--no-pbr", dest="pbr", action="store_false")
    p.add_argument("--assets-root", default=None)
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--no-encode", action="store_true", help="Write orbit frames but skip the MP4 encode")
    p.add_argument("--dry-run", action="store_true")
    return p


def _resolve_models(manifest, tokens: list[str]) -> list:
    if not tokens or "all" in tokens:
        return list(manifest.models)
    wanted = set(tokens)
    chosen = []
    for model in manifest.models:
        ids = {model.id, model.folder, model.primary_part().stem}
        for part in model.parts:
            ids.add(part.stem)
        if ids & wanted:
            chosen.append(model)
    missing = wanted - {i for m in chosen for i in (m.id, m.folder)}
    if missing and not chosen:
        raise ManifestError(f"no models matched: {', '.join(sorted(missing))}")
    return chosen


def build_specs(args, manifest) -> list[EnvironmentSpec]:
    env_cfg = manifest.environments or {}
    defaults = env_cfg.get("defaults") or {}
    tiers = manifest.tiers or {}
    tier_cfg = tiers.get(args.tier) or {}
    pano_res = args.resolution or defaults.get("pano_resolution") or tier_cfg.get("resolution") or [4096, 2048]
    orbit_res = args.orbit_resolution or defaults.get("orbit_resolution") or [640, 480]
    frames = args.frames if args.frames is not None else int(defaults.get("orbit_frames", 24))
    fps = args.fps if args.fps is not None else float(defaults.get("fps", 24))
    mode = args.mode or defaults.get("mode", "both")
    samples = args.samples if args.samples is not None else (int(tier_cfg.get("samples", 64)) if args.tier == "final" else int(tier_cfg.get("samples", 16)))
    specs: list[EnvironmentSpec] = []
    for model in _resolve_models(manifest, _split(args.model)):
        part = model.part(args.part) if args.part else model.primary_part()
        scene = args.scene or (model.scenes[0] if model.scenes else defaults.get("scene") or "studio_clean")
        specs.append(
            EnvironmentSpec(
                model=model.id,
                part=part.id,
                scene=scene,
                style="",
                mode=mode,
                frames=frames,
                fps=fps,
                angle=args.angle,
                tier=args.tier,
                pano_resolution=parse_resolution(pano_res),
                orbit_resolution=parse_resolution(orbit_res),
                samples=samples,
                seed=args.seed,
                image_format=args.image_format,
                pbr_enabled=args.pbr,
                assets_root=args.assets_root,
                skip_existing=args.skip_existing,
            )
        )
    return specs


def main(argv: list[str] | None = None) -> int:
    raw = _raw_args(argv)
    args = build_parser().parse_args(raw)
    try:
        manifest = load_manifest(Path(args.manifest).resolve(), repo_root=REPO_ROOT)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        specs = build_specs(args, manifest)
    except (ManifestError, EnvironmentError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not specs:
        print("error: no models matched", file=sys.stderr)
        return 2

    if args.dry_run:
        for spec in specs:
            print(json.dumps(spec.to_dict()))
        return 0

    try:
        import bpy  # noqa: F401
    except Exception:
        print(
            "error: render_360.py must run inside Blender "
            "(blender -b --factory-startup -P renders/scripts/render_360.py -- ...)",
            file=sys.stderr,
        )
        return 2

    from renders.scripts.render_model import _ensure_ocio, _git_commit
    from renders.stage.environment360 import render_environment

    _ensure_ocio(raw)
    commit = _git_commit()
    rc = 0
    for spec in specs:
        try:
            result = render_environment(spec, manifest, out_root=Path(args.out), commit=commit, encode_clip=not args.no_encode)
        except Exception as exc:  # noqa: BLE001
            print(f"error: {spec.model}/{spec.scene}: {exc}", file=sys.stderr)
            rc = 1
            continue
        print(json.dumps({"model": spec.model, "part": spec.part, "scene": spec.scene, "files": result["files"]}, indent=2))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
