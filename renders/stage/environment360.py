"""360 environment outputs: equirectangular panoramas, turntable orbits and sidecars.

Pure-Python pieces (``EnvironmentSpec``, ``orbit_angles``, path layout, sidecar
building) are importable without Blender. :func:`render_environment` runs inside
headless Blender and builds the scene through the same scene modules and helper
functions as ``render_model.py``.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from renders.scripts.camera import parse_resolution

ENV_SCHEMA_VERSION = 1


class EnvironmentError(RuntimeError):
    pass


@dataclass
class EnvironmentSpec:
    model: str
    part: str
    scene: str
    style: str = "clean"
    mode: str = "both"
    frames: int = 24
    fps: float = 24.0
    angle: str = "three_quarter"
    tier: str = "preview"
    pano_resolution: tuple[int, int] = (4096, 2048)
    orbit_resolution: tuple[int, int] = (640, 480)
    samples: int = 16
    seed: int = 0
    image_format: str = "png"
    pbr_enabled: bool | None = None
    assets_root: str | None = None
    skip_existing: bool = False
    principled: str = "default"
    raw: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.mode = str(self.mode).lower()
        if self.mode not in ("pano", "orbit", "both"):
            raise EnvironmentError(f"mode must be pano|orbit|both, got {self.mode!r}")
        self.frames = int(self.frames)
        if self.frames < 1:
            raise EnvironmentError(f"frames must be >= 1, got {self.frames}")
        self.fps = float(self.fps)
        if not 1 <= self.fps <= 120:
            raise EnvironmentError(f"fps must be 1..120, got {self.fps}")
        self.image_format = str(self.image_format).lower().lstrip(".")
        if self.image_format not in ("png", "exr"):
            raise EnvironmentError(f"format must be png|exr, got {self.image_format!r}")
        self.pano_resolution = parse_resolution(self.pano_resolution)
        self.orbit_resolution = parse_resolution(self.orbit_resolution)
        if self.pano_resolution[0] % 2 or self.pano_resolution[1] % 2:
            raise EnvironmentError("pano resolution must be even in both dimensions")

    @property
    def wants_pano(self) -> bool:
        return self.mode in ("pano", "both")

    @property
    def wants_orbit(self) -> bool:
        return self.mode in ("orbit", "both")

    @property
    def duration(self) -> float:
        return self.frames / self.fps

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "part": self.part,
            "scene": self.scene,
            "style": self.style,
            "mode": self.mode,
            "frames": self.frames,
            "fps": self.fps,
            "duration_seconds": round(self.duration, 4),
            "angle": self.angle,
            "tier": self.tier,
            "pano_resolution": list(self.pano_resolution),
            "orbit_resolution": list(self.orbit_resolution),
            "samples": self.samples,
            "seed": self.seed,
            "format": self.image_format,
            "raw": dict(self.raw),
        }


def orbit_angles(frames: int, *, start_deg: float = 0.0, clockwise: bool = True) -> list[float]:
    """Return ``frames`` evenly spaced turntable angles in degrees (exclusive of 360)."""
    frames = int(frames)
    if frames < 1:
        raise ValueError(f"frames must be >= 1, got {frames}")
    step = 360.0 / frames
    sign = -1.0 if clockwise else 1.0
    return [round((start_deg + sign * i * step) % 360.0, 6) for i in range(frames)]


def frame_path(frames_dir: str | Path, index: int) -> Path:
    return Path(frames_dir) / f"frame_{int(index):04d}.png"


def environment_dir(out_root: str | Path, model_id: str, part_id: str, scene: str) -> Path:
    return Path(out_root) / model_id / part_id / "environments" / scene


def _same_res(a: Sequence[int], b: Sequence[int]) -> bool:
    return int(a[0]) == int(b[0]) and int(a[1]) == int(b[1])


def prepare_shot(
    *,
    model_id: str,
    part_id: str | None,
    scene_name: str,
    manifest: Any,
    tier: str = "preview",
    pbr_enabled: bool | None = None,
    assets_root: str | None = None,
    seed: int = 0,
    scene_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reset the scene, build the environment, import/mount the model and assign its material."""
    import importlib

    import bpy  # type: ignore

    from renders.materials import filament
    from renders.materials import pbr as pbr_lib
    from renders.scenes import _props as P
    from renders.scenes.registry import get_scene_spec
    from renders.scripts import blender_utils as bu
    from renders.scripts import render_model as rm

    model = manifest.model(model_id)
    part = model.part(part_id) if part_id else model.primary_part()
    stl = model.root / part.file
    tier = "final" if tier == "final" else "preview"

    scene = bu.reset_scene()
    filament._clear_cache()
    pbr_lib.clear_pbr_cache()
    pbr_on = bool(pbr_enabled if pbr_enabled is not None else manifest.assets.get("pbr_enabled", True))
    P.configure_pbr(pbr_on and tier == "final", Path(assets_root) if assets_root else None)

    class _Job:
        pass

    job = _Job()
    job.stl = stl
    job.material = part.material or model.material
    job.colour = part.colour or model.colour
    job.tier = tier

    obj, _lo, _hi, size = rm._import_model(job, part)
    mat = rm._assign_material(obj, job)

    scene_spec = get_scene_spec(scene_name)
    scene_module = importlib.import_module(scene_spec.module)
    params = dict(scene_spec.params or {})
    params.update(scene_params or {})
    params.update(
        {
            "model_id": model.id,
            "part_id": part.id,
            "material": job.material,
            "colour": job.colour,
            "model_size": size,
            "seed": seed,
        }
    )
    build = getattr(scene_module, "build", None)
    if build is None:
        raise EnvironmentError(f"scene {scene_name!r} has no build()")
    meta = build(scene, params) or {}

    slot_loc, placement = rm._mount_model(obj, part, meta)
    slot_empty = bu.new_empty("MODEL_SLOT", location=slot_loc, size=0.05)
    obj.parent = slot_empty
    obj.name = "ModelPart"
    bpy.context.view_layer.update()
    return {
        "scene": scene,
        "meta": meta,
        "obj": obj,
        "mat": mat,
        "slot_empty": slot_empty,
        "slot_loc": slot_loc,
        "placement": placement,
        "params": params,
        "model": model,
        "part": part,
        "scene_spec": scene_spec,
        "job": job,
        "size": size,
        "bsize": tuple(max(v, 1e-3) for v in size),
        "tier": tier,
    }


def render_environment(
    spec: EnvironmentSpec,
    manifest: Any,
    *,
    out_root: str | Path,
    commit: str = "unknown",
    scene_params: dict[str, Any] | None = None,
    encode_clip: bool = True,
) -> dict[str, Any]:
    """Render panorama and/or turntable orbit frames for one model part in Blender.

    Returns a summary dict and writes ``pano.<ext>`` / ``orbit.mp4`` with JSON
    sidecars under ``<out_root>/<model>/<part>/environments/<scene>/``.
    """
    import bpy  # type: ignore

    from renders.scenes import _props as P
    from renders.stage import clips
    from renders.scripts import blender_utils as bu
    from renders.scripts import render_model as rm

    tier = "final" if spec.tier == "final" else "preview"
    t0 = time.time()
    ctx = prepare_shot(
        model_id=spec.model,
        part_id=spec.part,
        scene_name=spec.scene,
        manifest=manifest,
        tier=tier,
        pbr_enabled=spec.pbr_enabled,
        assets_root=spec.assets_root,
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

    out_dir = environment_dir(out_root, model.id, part.id, spec.scene)
    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {
        "model": model.id,
        "part": part.id,
        "scene": spec.scene,
        "style": scene_spec.style,
        "tier": tier,
        "commit": commit,
        "output_dir": str(out_dir),
        "files": {},
        "scenes": {},
    }

    exposure = float(meta.get("exposure", 0.0))

    world_lo, world_hi = rm._world_bounds([o for o in scene.objects if o.type == "MESH"])
    centre = tuple((world_lo[i] + world_hi[i]) / 2.0 for i in range(3))

    # ---- Panorama (equirectangular 360) ----------------------------------
    if spec.wants_pano:
        ext = "exr" if spec.image_format == "exr" else "png"
        pano_path = out_dir / f"pano.{ext}"
        if spec.skip_existing and pano_path.is_file() and pano_path.stat().st_size > 0 and pano_path.with_suffix(".json").is_file():
            results["files"]["pano"] = str(pano_path)
        else:
            pw, ph = spec.pano_resolution
            bu.configure_render(
                scene,
                width=pw,
                height=ph,
                samples=spec.samples,
                seed=spec.seed,
                exposure=exposure,
            )
            centre = tuple((world_lo[i] + world_hi[i]) / 2.0 for i in range(3))
            # Place the panorama at roughly eye/stand height near the product slot.
            eye = (slot_loc[0], slot_loc[1], max(float(slot_loc[2]) + bsize[2] * 0.5, float(centre[2])))
            cam_data = bpy.data.cameras.new("PanoCamera")
            cam_data.type = "PANO"
            try:
                cam_data.panorama_type = "EQUIRECTANGULAR"
            except Exception:
                try:
                    cam_data.cycles.panorama_type = "EQUIRECTANGULAR"
                except Exception:
                    pass
            cam_data.lens = 24.0
            cam_data.clip_start = 0.01
            cam_data.clip_end = max(200.0, 200.0 * max(bsize))
            cam_obj = bpy.data.objects.new("PanoCamera", cam_data)
            bpy.context.collection.objects.link(cam_obj)
            cam_obj.location = eye
            cam_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
            prev_cam = scene.camera
            scene.camera = cam_obj
            if ext == "exr":
                scene.render.image_settings.file_format = "OPEN_EXR"
                scene.render.image_settings.color_depth = "16"
                scene.render.image_settings.exr_codec = "ZIP"
            else:
                scene.render.image_settings.file_format = "PNG"
                scene.render.image_settings.color_mode = "RGB"
            bu.render_to(scene, str(pano_path))
            scene.camera = prev_cam
            if ext == "exr":
                scene.render.image_settings.file_format = "PNG"
                scene.render.image_settings.color_depth = "8"
            sidecar = {
                "schema_version": ENV_SCHEMA_VERSION,
                "kind": "pano",
                "model": model.id,
                "model_name": model.name,
                "part": part.id,
                "stl": part.file,
                "style": scene_spec.style,
                "scene": spec.scene,
                "tier": tier,
                "commit": commit,
                "format": ext,
                "resolution": [pw, ph],
                "samples": spec.samples,
                "camera": {"type": "EQUIRECTANGULAR", "location": [round(v, 5) for v in eye]},
                "material": {"preset": job.material, "colour": job.colour, "name": mat.name, "final": tier == "final"},
                "pbr": {
                    "requested": bool(spec.pbr_enabled) if spec.pbr_enabled is not None else None,
                    "enabled": P.is_pbr_enabled(),
                    "families": P.pbr_used_families(),
                    "hdri": P.pbr_used_hdri(),
                },
                "scene_params": params,
                "placement": placement,
                "slot": [round(float(v), 5) for v in slot_loc],
                "blender_version": bpy.app.version_string,
            }
            pano_path.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
            results["files"]["pano"] = str(pano_path)
            results["files"]["pano_sidecar"] = str(pano_path.with_suffix(".json"))
            results["scenes"]["pano"] = sidecar

    # ---- Orbit turntable --------------------------------------------------
    if spec.wants_orbit:
        ow, oh = spec.orbit_resolution
        frames_dir = out_dir / "orbit"
        frames_dir.mkdir(parents=True, exist_ok=True)
        bu.configure_render(
            scene,
            width=ow,
            height=oh,
            samples=spec.samples,
            seed=spec.seed,
            exposure=exposure,
        )
        # Use a dedicated camera framed like the still camera for the chosen angle.
        cam_cfg = meta.get("camera") or {}
        lens = float(cam_cfg.get("lens", 50.0))
        margin = float(cam_cfg.get("margin", 1.25))
        from renders.scripts.camera import angle_orbit, framing_distance, orbit_position

        az, el = angle_orbit(spec.angle)
        angles_override = cam_cfg.get("angles") or {}
        if spec.angle in angles_override:
            az, el = angles_override[spec.angle]
        target = tuple(float(v) for v in (meta.get("target") or cam_cfg.get("target") or [(world_lo[i] + world_hi[i]) / 2.0 for i in range(3)]))
        aspect = ow / float(oh)
        distance = framing_distance(bsize, lens, aspect=aspect, margin=margin)
        cam_loc = orbit_position(target, distance, az, el)
        cam = bu.camera(
            name="OrbitCamera",
            lens=lens,
            location=cam_loc,
            target=target,
            dof_distance=distance if cam_cfg.get("dof") else None,
            fstop=float(cam_cfg.get("fstop", 2.8)),
        )
        cam.data.clip_start = max(0.001, min(0.02, distance * 0.02))
        cam.data.clip_end = max(100.0, distance * 100.0)
        scene.camera = cam

        frame_paths: list[str] = []
        rendered = 0
        for idx, deg in enumerate(orbit_angles(spec.frames, start_deg=0.0), start=1):
            fpath = frame_path(frames_dir, idx)
            frame_paths.append(str(fpath))
            if spec.skip_existing and fpath.is_file() and fpath.stat().st_size > 0:
                continue
            slot_empty.rotation_euler = (0.0, 0.0, math.radians(deg))
            bpy.context.view_layer.update()
            bu.render_to(scene, str(fpath))
            rendered += 1
        slot_empty.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()

        video_path = out_dir / "orbit.mp4"
        probe: dict[str, Any] | None = None
        if encode_clip:
            if spec.skip_existing and video_path.is_file() and video_path.stat().st_size > 0:
                try:
                    probe = clips.probe_video(video_path)
                except Exception:
                    probe = None
            if probe is None:
                probe = clips.encode_video(frames_dir / "frame_%04d.png", spec.fps, video_path, start_number=1)

        sidecar = {
            "schema_version": ENV_SCHEMA_VERSION,
            "kind": "orbit",
            "model": model.id,
            "model_name": model.name,
            "part": part.id,
            "stl": part.file,
            "style": scene_spec.style,
            "scene": spec.scene,
            "tier": tier,
            "commit": commit,
            "angle": spec.angle,
            "frames": spec.frames,
            "fps": spec.fps,
            "duration_seconds": round(spec.duration, 4),
            "resolution": [ow, oh],
            "samples": spec.samples,
            "rendered_frames": rendered,
            "camera": {
                "location": [round(v, 5) for v in cam_loc],
                "target": [round(float(v), 5) for v in target],
                "lens": lens,
                "azimuth": round(az, 3),
                "elevation": round(el, 3),
                "distance": round(distance, 5),
            },
            "material": {"preset": job.material, "colour": job.colour, "name": mat.name, "final": tier == "final"},
            "pbr": {
                "requested": bool(spec.pbr_enabled) if spec.pbr_enabled is not None else None,
                "enabled": P.is_pbr_enabled(),
                "families": P.pbr_used_families(),
                "hdri": P.pbr_used_hdri(),
            },
            "video": probe,
            "scene_params": params,
            "placement": placement,
            "slot": [round(float(v), 5) for v in slot_loc],
            "blender_version": bpy.app.version_string,
        }
        sidecar_path = out_dir / "orbit.json"
        sidecar_path.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        results["files"]["orbit_frames"] = str(frames_dir)
        results["files"]["orbit_sidecar"] = str(sidecar_path)
        if video_path.is_file():
            results["files"]["orbit_video"] = str(video_path)
        results["scenes"]["orbit"] = sidecar

    results["elapsed_seconds"] = round(time.time() - t0, 2)
    (out_dir / "environment.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results
