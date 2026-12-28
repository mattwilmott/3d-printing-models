"""Blender-side clip renderer: turn a ``ClipSpec`` into frames + H.264 MP4.

Shares scene/model setup with ``environment360.prepare_shot`` so clips match
the still/360 environments. Motions:

* ``turntable`` – rotate the mounted model (``MODEL_SLOT``) through 360°.
* ``orbit`` – keep the model fixed and orbit the camera around it.
* ``push_in`` – dolly the camera towards the subject with a slight lens move.
* ``static`` – fixed camera, single pose repeated across frames.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

from renders.stage import clips as clips_mod
from renders.stage.clips import ClipSpec
from renders.stage.environment360 import prepare_shot

CLIP_SCHEMA_VERSION = 1


def clip_dir(out_root: str | Path, model_id: str, part_id: str, scene: str) -> Path:
    return Path(out_root) / model_id / part_id / "clips" / scene


def render_clip(
    spec: ClipSpec,
    *,
    model_id: str,
    part_id: str | None,
    scene_name: str,
    manifest: Any,
    out_root: str | Path,
    commit: str = "unknown",
    tier: str = "preview",
    pbr_enabled: bool | None = None,
    assets_root: str | None = None,
    scene_params: dict[str, Any] | None = None,
    encode: bool = True,
    skip_existing: bool = False,
    keep_frames: bool = True,
) -> dict[str, Any]:
    """Render ``spec.frames`` PNG frames in Blender and encode the MP4 via ffmpeg."""
    import bpy  # type: ignore

    from renders.scenes import _props as P
    from renders.scripts import blender_utils as bu
    from renders.scripts import render_model as rm
    from renders.scripts.camera import angle_orbit, framing_distance, orbit_position

    tier = "final" if tier == "final" else "preview"
    t0 = time.time()
    ctx = prepare_shot(
        model_id=model_id,
        part_id=part_id,
        scene_name=scene_name,
        manifest=manifest,
        tier=tier,
        pbr_enabled=pbr_enabled,
        assets_root=assets_root,
        seed=spec.seed,
        scene_params=scene_params,
    )
    scene = ctx["scene"]
    meta = ctx["meta"]
    mat = ctx["mat"]
    slot_empty = ctx["slot_empty"]
    slot_loc = ctx["slot_loc"]
    placement = ctx["placement"]
    params = ctx["params"]
    model = ctx["model"]
    part = ctx["part"]
    scene_spec = ctx["scene_spec"]
    job = ctx["job"]
    bsize = ctx["bsize"]

    out_dir = clip_dir(out_root, model.id, part.id, scene_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    video_path = out_dir / spec.output_name
    sidecar_path = video_path.with_suffix(".json")
    frames_dir = out_dir / f"frames-{Path(spec.output_name).stem}"

    if skip_existing and video_path.is_file() and video_path.stat().st_size > 0 and sidecar_path.is_file():
        return {
            "model": model.id,
            "part": part.id,
            "scene": scene_name,
            "skipped": True,
            "video": str(video_path),
            "sidecar": str(sidecar_path),
        }

    w, h = spec.resolution
    bu.configure_render(
        scene,
        width=w,
        height=h,
        samples=int(spec.samples if spec.samples is not None else (32 if tier == "final" else 8)),
        seed=spec.seed,
        exposure=float(meta.get("exposure", 0.0)),
    )

    world_lo, world_hi = rm._world_bounds([o for o in scene.objects if o.type == "MESH"])
    cam_cfg = meta.get("camera") or {}
    lens = float(cam_cfg.get("lens", 50.0))
    margin = float(cam_cfg.get("margin", 1.25))
    target = tuple(
        float(v)
        for v in (meta.get("target") or cam_cfg.get("target") or [(world_lo[i] + world_hi[i]) / 2.0 for i in range(3)])
    )
    aspect = w / float(h)
    distance = framing_distance(bsize, lens, aspect=aspect, margin=margin)
    az, el = angle_orbit(spec.angle)
    angles_override = cam_cfg.get("angles") or {}
    if spec.angle in angles_override:
        az, el = angles_override[spec.angle]

    cam_base_loc = orbit_position(target, distance, az, el)
    cam = bu.camera(
        name="ClipCamera",
        lens=lens,
        location=cam_base_loc,
        target=target,
        dof_distance=distance if cam_cfg.get("dof") else None,
        fstop=float(cam_cfg.get("fstop", 2.8)),
    )
    cam.data.clip_start = max(0.001, min(0.02, distance * 0.02))
    cam.data.clip_end = max(100.0, distance * 100.0)
    scene.camera = cam

    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("frame_*.png"):
        stale.unlink()

    rendered = 0
    frame_paths: list[str] = []
    for idx in range(spec.frames):
        t = idx / max(1, spec.frames) if spec.frames > 1 else 0.0
        if spec.motion == "turntable":
            slot_empty.rotation_euler = (0.0, 0.0, math.radians(360.0 * t))
        elif spec.motion == "orbit":
            # full orbit starting from the chosen azimuth
            theta = az + 360.0 * t
            if cam is not None:
                cam.location = orbit_position(target, distance, theta, el)
                # keep camera aimed at the subject as it moves around the orbit
                from renders.scripts.camera import look_at_euler

                cam.rotation_euler = look_at_euler(tuple(cam.location), target)
        elif spec.motion == "push_in":
            ease = 0.5 - 0.5 * math.cos(math.pi * t)
            d = distance * (1.25 - 0.42 * ease)
            if cam is not None:
                from renders.scripts.camera import look_at_euler

                cam.location = orbit_position(target, d, az, el)
                cam.rotation_euler = look_at_euler(tuple(cam.location), target)
                cam.data.lens = lens * (1.0 + 0.15 * ease)
        # static leaves everything untouched
        bpy.context.view_layer.update()
        fpath = frames_dir / clips_mod.frame_filename(idx + 1)
        bu.render_to(scene, str(fpath))
        frame_paths.append(str(fpath))
        rendered += 1

    slot_empty.rotation_euler = (0.0, 0.0, 0.0)
    if spec.motion == "push_in":
        cam.location = cam_base_loc
        cam.data.lens = lens
    bpy.context.view_layer.update()

    probe: dict[str, Any] | None = None
    if encode:
        probe = clips_mod.encode_video(
            frames_dir / "frame_%04d.png",
            spec.fps,
            video_path,
            codec=spec.codec,
            crf=spec.crf,
            preset=spec.preset,
        )

    sidecar = {
        "schema_version": CLIP_SCHEMA_VERSION,
        "kind": "clip",
        "model": model.id,
        "model_name": model.name,
        "part": part.id,
        "stl": part.file,
        "style": scene_spec.style,
        "scene": scene_name,
        "tier": tier,
        "commit": commit,
        "spec": spec.to_dict(),
        "frames": spec.frames,
        "fps": spec.fps,
        "duration_seconds": round(spec.duration, 4),
        "rendered_frames": rendered,
        "resolution": [w, h],
        "samples": int(spec.samples if spec.samples is not None else (32 if tier == "final" else 8)),
        "material": {"preset": job.material, "colour": job.colour, "name": mat.name, "final": tier == "final"},
        "pbr": {
            "requested": bool(pbr_enabled) if pbr_enabled is not None else None,
            "enabled": P.is_pbr_enabled(),
            "families": P.pbr_used_families(),
            "hdri": P.pbr_used_hdri(),
        },
        "scene_params": params,
        "placement": placement,
        "slot": [round(float(v), 5) for v in slot_loc],
        "camera": {
            "target": [round(float(v), 5) for v in target],
            "lens": lens,
            "azimuth": round(az, 3),
            "elevation": round(el, 3),
            "distance": round(distance, 5),
        },
        "video": probe,
        "frames_dir": str(frames_dir) if keep_frames else None,
        "frame_files": frame_paths if keep_frames else [],
        "blender_version": bpy.app.version_string,
    }
    sidecar_path.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    if not keep_frames:
        for stale in frames_dir.glob("frame_*.png"):
            stale.unlink()
        try:
            frames_dir.rmdir()
        except OSError:
            pass
    result = {
        "model": model.id,
        "part": part.id,
        "scene": scene_name,
        "motion": spec.motion,
        "video": str(video_path),
        "sidecar": str(sidecar_path),
        "frames": spec.frames,
        "fps": spec.fps,
        "duration_seconds": round(spec.duration, 4),
        "rendered_frames": rendered,
        "video_probe": probe,
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    (out_dir / f"{Path(spec.output_name).stem}.render.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result
