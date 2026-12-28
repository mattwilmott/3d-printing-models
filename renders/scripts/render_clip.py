#!/usr/bin/env python3
"""Render a turntable/orbit/push-in clip to H.264 MP4.

Run inside headless Blender (ffmpeg/ffprobe must be on PATH):

    blender -b --factory-startup -P renders/scripts/render_clip.py -- \
        --model <id|folder|stl-stem|comma-list|all> \
        [--part <part-id>] [--scene <scene>] [--angle NAME] \
        [--motion turntable|orbit|push_in|static] [--preset NAME] \
        [--frames N] [--fps N] [--tier preview|final] \
        [--samples N] [--resolution WxH] [--out DIR] \
        [--pbr|--no-pbr] [--assets-root DIR] [--skip-existing] \
        [--keep-frames] [--no-encode] [--seed N] [--dry-run]

Outputs live under ``<out>/<model>/<part>/clips/<scene>/`` as
``<motion>-<frames>f-<fps>fps.mp4`` with a JSON sidecar containing clip spec,
commit, PBR usage and ffprobe validation, plus the rendered PNG frames in a
``frames-*`` subdirectory (deleted unless ``--keep-frames``).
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
from renders.stage.clips import ClipError, ClipSpec  # noqa: E402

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
    p = argparse.ArgumentParser(prog="render_clip.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--model", action="append", required=True, help="Model id/folder/stl stem, comma list, or 'all'")
    p.add_argument("--part", default=None, help="Part id (defaults to the primary part)")
    p.add_argument("--scene", default=None, help="Scene name (defaults to the model's first scene)")
    p.add_argument("--angle", default="three_quarter", help="Camera angle preset")
    p.add_argument("--motion", choices=["turntable", "orbit", "push_in", "static"], default=None)
    p.add_argument("--preset", default=None, help="Named clip preset from config clips.presets")
    p.add_argument("--frames", type=int, default=None, help="Number of frames")
    p.add_argument("--fps", type=float, default=None, help="Frames per second")
    p.add_argument("--tier", choices=["preview", "final"], default="preview")
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--resolution", default=None, help="Output WxH, e.g. 1280x720")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="Output root")
    p.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    p.add_argument("--pbr", dest="pbr", action="store_true", default=None)
    p.add_argument("--no-pbr", dest="pbr", action="store_false")
    p.add_argument("--assets-root", default=None)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--keep-frames", action="store_true", help="Keep the rendered PNG frame sequence")
    p.add_argument("--no-encode", action="store_true", help="Render frames only; skip ffmpeg encode")
    p.add_argument("--dry-run", action="store_true", help="Print the resolved clip plan as JSON and exit")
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
    if not chosen:
        raise ManifestError(f"no models matched: {', '.join(sorted(wanted))}")
    return chosen


def build_specs(args, manifest) -> list[tuple[str, str | None, str, ClipSpec]]:
    clip_cfg = manifest.clips or {}
    defaults = clip_cfg.get("defaults") or {}
    preset_cfg = (clip_cfg.get("presets") or {}).get(args.preset) if args.preset else None
    if args.preset and not preset_cfg:
        raise ClipError(f"unknown clip preset {args.preset!r}")
    preset_cfg = preset_cfg or {}
    tiers = manifest.tiers or {}
    tier_cfg = tiers.get(args.tier) or {}
    motion = args.motion or preset_cfg.get("motion") or defaults.get("motion") or "turntable"
    frames = args.frames if args.frames is not None else int(preset_cfg.get("frames", defaults.get("frames", 48)))
    fps = args.fps if args.fps is not None else float(preset_cfg.get("fps", defaults.get("fps", 24)))
    angle = args.angle if args.angle != "three_quarter" or not preset_cfg.get("angle") else preset_cfg["angle"]
    if args.resolution:
        width, height = parse_resolution(args.resolution)
    elif args.tier == "final":
        res = tier_cfg.get("resolution") or [1280, 720]
        width, height = int(res[0]), int(res[1])
    else:
        res = tier_cfg.get("resolution") or [640, 480]
        width, height = int(res[0]), int(res[1])
    samples = args.samples if args.samples is not None else int(tier_cfg.get("samples", 16))
    specs = []
    for model in _resolve_models(manifest, _split(args.model)):
        part = model.part(args.part) if args.part else model.primary_part()
        scene = args.scene or (model.scenes[0] if model.scenes else "studio_clean")
        spec = ClipSpec(
            name=motion,
            frames=frames,
            fps=fps,
            motion=motion,
            angle=angle,
            resolution=(width, height),
            samples=samples,
            codec=defaults.get("codec", "libx264"),
            crf=int(defaults.get("crf", 18)),
            preset=defaults.get("preset", "medium"),
            seed=args.seed,
            extra={"tier": args.tier, "clips_preset": args.preset},
        )
        specs.append((model.id, part.id, scene, spec))
    return specs


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(_raw_args(argv))
    try:
        manifest = load_manifest(args.manifest)
        specs = build_specs(args, manifest)
    except (ManifestError, ClipError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        plan = [
            {
                "model": model_id,
                "part": part_id,
                "scene": scene,
                "spec": spec.to_dict(),
                "output": str(Path(args.out) / model_id / part_id / "clips" / scene / spec.output_name),
            }
            for model_id, part_id, scene, spec in specs
        ]
        print(json.dumps(plan, indent=2))
        return 0

    try:
        import bpy  # noqa: F401
    except Exception:
        print("error: render_clip.py must be run inside Blender (blender -b --factory-startup -P ...)", file=sys.stderr)
        return 2

    from renders.scripts import render_model as rm
    from renders.stage import clip_render

    rm._ensure_ocio(_raw_args(argv))
    commit = rm._git_commit()
    results: list[dict] = []
    failed = 0
    for model_id, part_id, scene, spec in specs:
        try:
            res = clip_render.render_clip(
                spec,
                model_id=model_id,
                part_id=part_id,
                scene_name=scene,
                manifest=manifest,
                out_root=args.out,
                commit=commit,
                tier=args.tier,
                pbr_enabled=args.pbr,
                assets_root=args.assets_root,
                encode=not args.no_encode,
                skip_existing=args.skip_existing,
                keep_frames=args.keep_frames,
            )
            results.append(res)
            print(
                f"ok: {model_id}/{scene} -> {res.get('video')} "
                f"({res.get('frames')} frames @ {res.get('fps')} fps, {res.get('duration_seconds')}s)"
            )
        except (ClipError, Exception) as exc:  # noqa: BLE001
            failed += 1
            print(f"error: {model_id}/{scene}: {exc}", file=sys.stderr)

    summary = {"ok": failed == 0, "count": len(results), "failed": failed, "results": results}
    print(json.dumps(summary, indent=2))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
