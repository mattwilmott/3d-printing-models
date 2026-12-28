#!/usr/bin/env python3
"""Headless Blender render entry point for the procedural render pipeline.

    blender -b --factory-startup -P renders/scripts/render_model.py -- \
        --model <id|folder|stl-stem|comma-list|all> [--part ...] \
        [--style ...] [--scene ...] [--angles ...] \
        [--tier preview|final] [--samples N] [--resolution W|WxH] \
        [--out DIR] [--skip-existing] [--seed N] [--dry-run]

Re-executes Blender with a patched OpenColorIO config when the bundled config
is newer than Blender's linked OCIO library (see ``_ensure_ocio``).
Set ``RENDERS_DISABLE_OCIO_FIX=1`` to opt out.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scripts.camera import (  # noqa: E402
    ANGLE_PRESETS,
    angle_orbit,
    deterministic_seed,
    framing_distance,
    look_at_euler,
    orbit_position,
    parse_resolution,
)
from renders.materials import pbr as pbr_lib  # noqa: E402
from renders.scripts.manifest import Manifest, ManifestError, load_manifest  # noqa: E402
from renders.scenes.registry import SCENES, STYLES, get_scene_spec  # noqa: E402

SCENE_STYLES = STYLES

SCHEMA_VERSION = 1
DEFAULT_MANIFEST = REPO_ROOT / "renders" / "config.yaml"


def _split(values: list[str] | None) -> list[str]:
    tokens: list[str] = []
    for item in values or []:
        tokens.extend(t.strip() for t in str(item).split(",") if t.strip())
    return tokens


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="render_model.py",
        description="Render configured models through procedural Blender scenes.",
    )
    p.add_argument("--model", action="append", required=True, help="model id, folder, STL selector, comma list or 'all'")
    p.add_argument("--part", action="append", help="part id/STL selector, comma list or 'all' (default: primary part)")
    p.add_argument("--style", action="append", help="clean|printer|lifelike|household|outdoor, comma list or 'all'")
    p.add_argument("--scene", action="append", help="scene name, comma list or 'all'")
    p.add_argument("--angles", action="append", help="angle name, comma list or 'all'")
    p.add_argument("--tier", choices=["preview", "final"], help="quality tier (default from manifest)")
    p.add_argument("--samples", type=int, help="override Cycles samples")
    p.add_argument("--resolution", help="WIDTH (keeps tier aspect) or WIDTHxHEIGHT")
    p.add_argument("--out", help="output root (default: <repo>/renders/out)")
    pbr_group = p.add_mutually_exclusive_group()
    pbr_group.add_argument("--pbr", dest="pbr_override", action="store_true", default=None,
                           help="force PBR/HDRI assets on (default: per-tier manifest setting)")
    pbr_group.add_argument("--no-pbr", dest="pbr_override", action="store_false",
                           help="force procedural materials/worlds (disable PBR assets)")
    p.add_argument("--assets-root", help="override PBR/HDRI assets root (default: manifest assets.root)")
    p.add_argument("--scene-plan", help="recommendation/scene_plan JSON or YAML (from generate_scene.py --recommend)")
    p.add_argument("--skip-existing", action="store_true", help="skip renders whose PNG already exists")
    p.add_argument("--seed", type=int, help="override base seed from manifest")
    p.add_argument("--dry-run", action="store_true", help="print planned jobs as JSON lines and exit")
    p.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help=argparse.SUPPRESS)
    return p


@dataclass
class Job:
    model_id: str
    model_name: str
    part_id: str
    part_name: str
    stl: Path
    scene: str
    style: str
    angle: str
    tier: str
    resolution: tuple[int, int]
    samples: int
    seed: int
    output: Path
    material: str
    colour: str
    scene_params: dict[str, Any] = field(default_factory=dict)
    pbr_enabled: bool = False
    assets_root: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model_id,
            "model_name": self.model_name,
            "part": self.part_id,
            "part_name": self.part_name,
            "stl": str(self.stl),
            "scene": self.scene,
            "style": self.style,
            "angle": self.angle,
            "tier": self.tier,
            "resolution": list(self.resolution),
            "samples": self.samples,
            "seed": self.seed,
            "material": self.material,
            "colour": self.colour,
            "pbr_enabled": self.pbr_enabled,
            "assets_root": self.assets_root,
            "output": str(self.output),
            "sidecar": str(self.output.with_suffix(".json")),
        }


def resolve_resolution(arg: str | None, tier_res: list[int]) -> tuple[int, int]:
    if not arg:
        return parse_resolution(tier_res)
    text = str(arg).lower().strip()
    if "x" in text:
        return parse_resolution(text)
    width = int(text)
    if width <= 0:
        raise ValueError("resolution width must be positive")
    aspect = tier_res[0] / float(tier_res[1])
    return width, max(1, int(round(width / aspect)))


def resolve_jobs(args: argparse.Namespace, manifest: Manifest) -> list[Job]:
    defaults = manifest.defaults
    tier = args.tier or str(defaults.get("tier", "preview"))
    if tier not in manifest.tiers:
        raise ManifestError(f"Unknown tier {tier!r}. Known: {', '.join(manifest.tiers)}")
    tier_cfg = manifest.tiers[tier]
    resolution = resolve_resolution(args.resolution, tier_cfg["resolution"])
    samples = int(args.samples) if args.samples is not None else int(tier_cfg["samples"])
    if samples <= 0:
        raise ManifestError("--samples must be positive")
    base_seed = int(args.seed) if args.seed is not None else int(defaults.get("seed", 0))
    out_root = Path(args.out).resolve() if args.out else manifest.output_root
    assets_root = Path(args.assets_root).resolve() if getattr(args, "assets_root", None) else manifest.assets_root
    pbr_override = getattr(args, "pbr_override", None)
    if pbr_override is None:
        pbr_enabled = pbr_lib.pbr_enabled_for_tier(tier, manifest)
    else:
        pbr_enabled = bool(pbr_override)

    model_tokens = _split(args.model)
    if not model_tokens:
        raise ManifestError("--model is required")
    want_all_models = any(t.lower() == "all" for t in model_tokens)
    preferred_parts: dict[str, str] = {}
    selected_models = []
    if want_all_models:
        selected_models = list(manifest.models)
    else:
        for token in model_tokens:
            try:
                m = manifest.model(token)
            except KeyError as exc:
                raise ManifestError(str(exc)) from exc
            if m not in selected_models:
                selected_models.append(m)
            key = token.strip().strip("/")
            for part in m.parts:
                if key in (part.id, part.file, part.stem, f"{m.id}/{part.id}", f"{m.id}/{part.file}"):
                    preferred_parts[m.id] = part.id

    style_tokens = _split(args.style)
    scene_tokens = _split(args.scene)
    angle_tokens = _split(args.angles)
    part_tokens = _split(args.part)

    if scene_tokens:
        for tok in scene_tokens:
            if tok.lower() != "all" and tok not in SCENES:
                raise ManifestError(f"Unknown scene {tok!r}. Known: {', '.join(SCENES)}")
    styles = [s.lower() for s in style_tokens if s.lower() != "all"]
    for style in styles:
        if style not in SCENE_STYLES:
            raise ManifestError(f"Unknown style {style!r}. Known: {', '.join(SCENE_STYLES)}")
    scenes_filter = [s for s in scene_tokens if s.lower() != "all"]
    angles_filter = [a for a in angle_tokens if a.lower() != "all"]
    for angle in angles_filter:
        if angle not in ANGLE_PRESETS:
            raise ManifestError(f"Unknown angle {angle!r}. Valid: {', '.join(ANGLE_PRESETS)}")

    scene_plan_path = getattr(args, "scene_plan", None)
    plan_map: dict[str, list[dict[str, Any]]] | None = None
    if scene_plan_path:
        import yaml

        from renders.llm.generate import load_scene_plan, load_scene_plan_from_rec
        from renders.llm.schema import SchemaError

        try:
            plan_file = Path(scene_plan_path)
            text = plan_file.read_text(encoding="utf-8")
            raw_plan = json.loads(text) if plan_file.suffix.lower() == ".json" or text.lstrip().startswith(("{", "[")) else yaml.safe_load(text)
            plan_map = {}
            if isinstance(raw_plan, dict) and isinstance(raw_plan.get("scenes"), list):
                owner = raw_plan.get("model")
                if owner:
                    plan_map[str(owner)] = load_scene_plan_from_rec(raw_plan)
                elif len(selected_models) == 1:
                    plan_map[selected_models[0].id] = load_scene_plan_from_rec(raw_plan)
                else:
                    raise ManifestError(f"scene plan {scene_plan_path} is for a single model; select one model or pass a multi-model index")
            elif isinstance(raw_plan, dict) and isinstance(raw_plan.get("models"), dict):
                for m in selected_models:
                    rec = raw_plan["models"].get(m.id)
                    if isinstance(rec, dict):
                        plan_map[m.id] = load_scene_plan_from_rec(rec)
            elif isinstance(raw_plan, dict) and isinstance(raw_plan.get("scene_plans"), dict):
                for m in selected_models:
                    if m.id in raw_plan["scene_plans"]:
                        plan_map[m.id] = list(raw_plan["scene_plans"][m.id])
            elif isinstance(raw_plan, list):
                for m in selected_models:
                    plan_map[m.id] = list(raw_plan)
            else:
                plan_map = {m.id: load_scene_plan(plan_file, model=m.id) for m in selected_models}
        except ManifestError:
            raise
        except (SchemaError, KeyError, ValueError, OSError) as exc:
            raise ManifestError(f"invalid --scene-plan {scene_plan_path}: {exc}") from exc

    jobs: list[Job] = []
    for model in selected_models:
        part_all = bool(part_tokens and any(t.lower() == "all" for t in part_tokens))
        if part_tokens and not part_all:
            parts = []
            for tok in part_tokens:
                try:
                    p = model.part(tok.split("/")[-1])
                except KeyError:
                    continue
                if p not in parts:
                    parts.append(p)
            if not parts:
                raise ManifestError(f"No part of model {model.id!r} matches --part {part_tokens}")
        elif preferred_parts.get(model.id) and not part_all:
            parts = [model.part(preferred_parts[model.id])]
        elif part_all:
            parts = list(model.parts)
        else:
            parts = [model.primary_part()]

        plan_angles: dict[str, list[str]] | None = None
        if plan_map is not None and model.id in plan_map:
            plan_angles = {}
            for entry in plan_map[model.id]:
                if not isinstance(entry, dict):
                    continue
                sname = entry.get("scene")
                if not sname:
                    continue
                if sname not in SCENES:
                    raise ManifestError(f"scene plan for {model.id!r} references unknown scene {sname!r}")
                entry_angles = [str(a) for a in (entry.get("angles") or []) if str(a) in ANGLE_PRESETS]
                plan_angles[sname] = entry_angles
        elif scene_plan_path:
            raise ManifestError(f"scene plan {scene_plan_path} has no entry for model {model.id!r}")

        scenes: list[str] = []
        if plan_angles is not None:
            scene_source = list(plan_angles.keys())
            if scenes_filter:
                scene_source = [n for n in scene_source if n in scenes_filter]
        else:
            scene_source = list(model.scenes)
            if scenes_filter:
                scene_source = [n for n in scene_source if n in scenes_filter]
            if not plan_angles and any(t.lower() == "all" for t in scene_tokens):
                scene_source = list(SCENES)
        for name in scene_source:
            try:
                spec = get_scene_spec(name)
            except KeyError:
                continue
            if styles and spec.style not in styles:
                continue
            scenes.append(name)

        for part in parts:
            stl_path = model.resolve_path(part, manifest.models_root)
            for scene_name in scenes:
                spec = get_scene_spec(scene_name)
                angles = angles_filter or (plan_angles.get(scene_name) if plan_angles else None) or list(model.angles)
                for angle in angles:
                    material = part.material or model.material
                    colour = part.colour or model.colour
                    seed = deterministic_seed(base_seed, model.id, part.id, scene_name, angle)
                    output = out_root / model.id / part.id / scene_name / f"{angle}.png"
                    jobs.append(
                        Job(
                            model_id=model.id,
                            model_name=model.name,
                            part_id=part.id,
                            part_name=part.name,
                            stl=stl_path,
                            scene=scene_name,
                            style=spec.style,
                            angle=angle,
                            tier=tier,
                            resolution=resolution,
                            samples=samples,
                            seed=seed,
                            output=output,
                            material=material,
                            colour=colour,
                            scene_params=dict(spec.params),
                            pbr_enabled=pbr_enabled,
                            assets_root=str(assets_root),
                        )
                    )
    return jobs


# ---------------------------------------------------------------------------
# OpenColorIO bootstrap (AgX support on distro Blender builds)
# ---------------------------------------------------------------------------


def _prepare_ocio_config(build_root: Path) -> Path | None:
    """Copy Blender's bundled OCIO config and downgrade the profile version.

    Some distro Blender packages ship a config.ocio newer than the linked
    OpenColorIO library; Blender then falls back to minimal colour management
    (Standard view only). Patching the profile version to 2.4 restores AgX.
    """
    try:
        import bpy  # type: ignore

        datafiles = Path(bpy.utils.system_resource("DATAFILES"))  # type: ignore[attr-defined]
    except Exception:
        return None
    src = datafiles / "colormanagement"
    cfg = src / "config.ocio"
    if not cfg.is_file():
        return None
    target = build_root / "ocio"
    target.mkdir(parents=True, exist_ok=True)
    text = cfg.read_text(errors="replace")
    patched = text.replace("ocio_profile_version: 2.5", "ocio_profile_version: 2.4")
    if patched == text and "ocio_profile_version: 2.4" not in text:
        return None
    out_cfg = target / "config.ocio"
    if not out_cfg.is_file() or out_cfg.read_text(errors="replace") != patched:
        out_cfg.write_text(patched)
    for entry in src.iterdir():
        if entry.name == "config.ocio":
            continue
        link = target / entry.name
        if link.exists() or link.is_symlink():
            continue
        try:
            link.symlink_to(entry)
        except OSError:
            try:
                shutil.copytree(entry, link, symlinks=True, ignore_dangling_symlinks=True)
            except Exception:
                pass
    return out_cfg


def _ensure_ocio(argv: list[str]) -> None:
    """Re-exec Blender with a patched OCIO config if needed (idempotent)."""
    if os.environ.get("RENDERS_OCIO_ACTIVE") == "1" or os.environ.get("RENDERS_DISABLE_OCIO_FIX") == "1":
        return
    if os.environ.get("OCIO"):
        return
    try:
        import bpy  # type: ignore
    except Exception:
        return
    build_root = REPO_ROOT / "renders" / "build"
    try:
        cfg = _prepare_ocio_config(build_root)
    except Exception:
        cfg = None
    if cfg is None:
        return
    env = dict(os.environ)
    env["OCIO"] = str(cfg)
    env["RENDERS_OCIO_ACTIVE"] = "1"
    binary = bpy.app.binary_path  # type: ignore[attr-defined]
    cmd = [binary, "-b", "--factory-startup", "-P", str(Path(__file__).resolve()), "--"] + argv
    try:
        os.execvpe(cmd[0], cmd, env)
    except Exception:
        return


# ---------------------------------------------------------------------------
# Rendering (inside Blender)
# ---------------------------------------------------------------------------


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=5, check=False
        )
        sha = out.stdout.strip()
        if out.returncode == 0 and sha:
            return sha
    except Exception:
        pass
    return "unknown"


def _import_model(job: Job, part):
    """Import an STL, convert mm->m and bake the manifest rotation into mesh data."""
    import bpy  # type: ignore
    from mathutils import Matrix, Vector

    before = set(bpy.data.objects)
    try:
        bpy.ops.wm.stl_import(filepath=str(job.stl))
    except Exception:
        bpy.ops.import_mesh.stl(filepath=str(job.stl))
    imported = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not imported:
        raise RuntimeError(f"STL import produced no mesh: {job.stl}")
    if len(imported) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in imported:
            o.select_set(True)
        bpy.context.view_layer.objects.active = imported[0]
        bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
    else:
        obj = imported[0]
    for o in bpy.data.objects:
        o.select_set(False)

    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    rot_x, rot_y, rot_z = (math.radians(v) for v in part.rotation_deg)
    mat = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    obj.data.transform(Matrix.Scale(0.001, 4))
    obj.data.transform(mat)
    off = part.location_offset
    if any(off):
        obj.data.transform(Matrix.Translation((off[0] * 0.001, off[1] * 0.001, off[2] * 0.001)))
    obj.data.update()

    coords = [v.co for v in obj.data.vertices]
    if not coords:
        raise RuntimeError(f"STL mesh has no vertices: {job.stl}")
    lo = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
    hi = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
    size = (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    return obj, lo, hi, size


def _mount_model(obj, part, meta: dict):
    """Move the mesh so it sits on the scene slot (or wall plane)."""
    from mathutils import Matrix, Vector

    coords = [v.co for v in obj.data.vertices]
    lo = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
    hi = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
    cx, cy = (lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0
    placement = meta.get("placement", "floor")

    if part.mount == "wall" and "wall_location" in meta:
        wx, wy, wz = meta["wall_location"]
        offset = Vector((cx, hi.y, lo.z))
        obj.data.transform(Matrix.Translation(-offset))
        obj.data.update()
        obj.location = (float(wx), float(wy), float(wz))
        return (float(wx), float(wy), float(wz)), "wall"

    sx, sy, sz = (float(v) for v in meta.get("slot_location", (0.0, 0.0, 0.0)))
    if placement == "centre" or part.mount == "centre":
        offset = Vector((cx, cy, (lo.z + hi.z) / 2.0))
    else:
        offset = Vector((cx, cy, lo.z))
    obj.data.transform(Matrix.Translation(-offset))
    obj.data.update()
    obj.location = (sx, sy, sz)
    return (sx, sy, sz), placement


def _world_bounds(objs):
    import bpy  # type: ignore
    from mathutils import Vector

    bpy.context.view_layer.update()
    lo = Vector((float("inf"),) * 3)
    hi = Vector((float("-inf"),) * 3)
    for obj in objs:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            p = obj.matrix_world @ Vector(corner)
            lo.x, lo.y, lo.z = min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z)
            hi.x, hi.y, hi.z = max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)
    return (lo.x, lo.y, lo.z), (hi.x, hi.y, hi.z)


def _assign_material(obj, job: Job):
    from renders.materials.filament import make_filament_material

    mat_name = f"Model_{job.material}_{job.colour}"
    mat = make_filament_material(mat_name, job.material, job.colour, final=job.tier == "final")
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    try:
        for poly in obj.data.polygons:
            poly.use_smooth = True
        obj.data.set_sharp_from_angle(angle=math.radians(32.0))
    except Exception:
        pass
    return mat


def _add_camera(scene, job: Job, meta: dict, bsize: tuple[float, float, float], placement: str):

    from renders.scripts import blender_utils as bu

    cam_cfg = meta.get("camera") or {}
    lens = float(cam_cfg.get("lens", 50.0))
    margin = float(cam_cfg.get("margin", 1.25))
    crop = float(cam_cfg.get("crop", 1.0))
    if job.angle == "detail":
        crop *= 0.78

    wlo, whi = _world_bounds([o for o in scene.objects if o.name.startswith("Model") or o.name == "ModelPart"])
    if meta.get("target") is not None:
        target = tuple(float(v) for v in meta["target"])
    elif "target" in cam_cfg:
        target = tuple(float(v) for v in cam_cfg["target"])
    else:
        target = tuple((wlo[i] + whi[i]) / 2.0 for i in range(3))

    angles_override = cam_cfg.get("angles") or {}
    if job.angle in angles_override:
        az, el = angles_override[job.angle]
    else:
        az, el = angle_orbit(job.angle)
    az += float(cam_cfg.get("azimuth_offset", 0.0))
    el += float(cam_cfg.get("elevation_offset", 0.0))

    if placement == "wall":
        while az > 180.0:
            az -= 360.0
        while az < -180.0:
            az += 360.0
        az = max(-80.0, min(80.0, az))
        el = max(-20.0, min(el, 72.0))

    aspect = job.resolution[0] / float(job.resolution[1])
    distance = framing_distance(bsize, lens, aspect=aspect, margin=margin) * crop
    cam_loc = orbit_position(target, distance, az, el)
    up = tuple(cam_cfg.get("up", (0.0, 0.0, 1.0)))
    cam = bu.camera(
        name="RenderCamera",
        lens=lens,
        location=cam_loc,
        target=target,
        ortho=False,
        dof_distance=distance if cam_cfg.get("dof") else None,
        fstop=float(cam_cfg.get("fstop", 2.8)),
    )
    cam.data.clip_start = max(0.001, min(0.02, distance * 0.02))
    cam.data.clip_end = max(100.0, distance * 100.0)
    euler = look_at_euler(cam_loc, target, up=up)
    cam.rotation_euler = euler
    return cam, cam_loc, target, euler, lens, az, el, distance, crop, margin


def render_job(job: Job, manifest: Manifest, commit: str) -> dict:
    import bpy  # type: ignore

    from renders.materials import filament
    from renders.scenes import _props as P
    from renders.scripts import blender_utils as bu

    model = manifest.model(job.model_id)
    part = model.part(job.part_id)
    t0 = time.time()
    scene = bu.reset_scene()
    filament._clear_cache()
    pbr_lib.clear_pbr_cache()
    P.configure_pbr(job.pbr_enabled, job.assets_root or None)

    obj, _lo, _hi, size = _import_model(job, part)
    mat = _assign_material(obj, job)

    scene_module = importlib.import_module(get_scene_spec(job.scene).module)
    params = dict(job.scene_params)
    params.update(
        {
            "model_id": job.model_id,
            "part_id": job.part_id,
            "material": job.material,
            "colour": job.colour,
            "model_size": size,
            "seed": job.seed,
        }
    )
    build = getattr(scene_module, "build", None)
    if build is None:
        raise RuntimeError(f"Scene module {scene_module.__name__} has no build() function")
    meta = build(scene, params) or {}

    slot_loc, placement = _mount_model(obj, part, meta)
    slot_empty = bu.new_empty("MODEL_SLOT", location=slot_loc, size=0.05)
    obj.parent = slot_empty
    obj.name = "ModelPart"
    bpy.context.view_layer.update()

    bsize = tuple(max(v, 1e-3) for v in size)
    cam, cam_loc, target, euler, lens, az, el, distance, crop, margin = _add_camera(scene, job, meta, bsize, placement)

    exposure = float(meta.get("exposure", 0.0))
    settings = bu.configure_render(
        scene,
        width=job.resolution[0],
        height=job.resolution[1],
        samples=job.samples,
        seed=job.seed,
        exposure=exposure,
    )

    if scene.camera is None:
        scene.camera = cam

    job.output.parent.mkdir(parents=True, exist_ok=True)
    bu.render_to(scene, str(job.output))
    elapsed = time.time() - t0
    if not job.output.is_file() or job.output.stat().st_size == 0:
        raise RuntimeError(f"Render produced no file: {job.output}")

    sidecar = {
        "schema_version": SCHEMA_VERSION,
        "model": job.model_id,
        "model_name": job.model_name,
        "part": job.part_id,
        "part_name": job.part_name,
        "stl": part.file,
        "style": job.style,
        "scene": job.scene,
        "angle": job.angle,
        "tier": job.tier,
        "commit": commit,
        "resolution": [job.resolution[0], job.resolution[1]],
        "samples": job.samples,
        "seed": job.seed,
        "engine": "CYCLES",
        "camera": {
            "location": [round(v, 5) for v in cam_loc],
            "target": [round(v, 5) for v in target],
            "euler": [round(v, 5) for v in euler],
            "lens": lens,
            "azimuth": round(az, 3),
            "elevation": round(el, 3),
            "distance": round(distance, 5),
            "size": [round(v, 5) for v in bsize],
            "crop": crop,
            "margin": margin,
        },
        "material": {
            "preset": job.material,
            "colour": job.colour,
            "name": mat.name,
            "final": job.tier == "final",
            "pbr": bool(P.is_pbr_enabled() and (P.pbr_used_families() or P.pbr_used_hdri())),
            "families": P.pbr_used_families(),
            "hdri": P.pbr_used_hdri(),
        },
        "pbr": {
            "requested": bool(job.pbr_enabled),
            "enabled": P.is_pbr_enabled(),
            "families": P.pbr_used_families(),
            "hdri": P.pbr_used_hdri(),
        },
        "scene_params": job.scene_params,
        "settings": settings,
        "placement": placement,
        "slot": [round(float(v), 5) for v in slot_loc],
        "render_seconds": round(elapsed, 2),
        "blender_version": bpy.app.version_string,
    }
    job.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    return sidecar


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    if "--" in sys.argv:
        raw_args = list(sys.argv[sys.argv.index("--") + 1:])
    elif argv is not None:
        raw_args = list(argv)
    else:
        raw_args = list(sys.argv[1:])

    parser = build_parser()
    try:
        args = parser.parse_args(raw_args)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    try:
        manifest = load_manifest(args.manifest, repo_root=REPO_ROOT)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        jobs = resolve_jobs(args, manifest)
    except (ManifestError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not jobs:
        print("error: no jobs matched the selection", file=sys.stderr)
        return 2

    if args.dry_run:
        for job in jobs:
            print(json.dumps(job.as_dict()))
        return 0

    try:
        import bpy  # type: ignore  # noqa: F401
    except Exception:
        print(
            "error: render_model.py must be run inside Blender: "
            "blender -b --factory-startup -P renders/scripts/render_model.py -- ...",
            file=sys.stderr,
        )
        return 2

    _ensure_ocio(raw_args)

    failures: list[str] = []
    commit = _git_commit()
    total = len(jobs)
    for index, job in enumerate(jobs, 1):
        if args.skip_existing and job.output.is_file() and job.output.stat().st_size > 0:
            print(f"[{index}/{total}] skip {job.output}", flush=True)
            continue
        print(
            f"[{index}/{total}] render {job.model_id}/{job.part_id}/{job.scene}/{job.angle} "
            f"({job.resolution[0]}x{job.resolution[1]}, {job.samples} samples, seed {job.seed})",
            flush=True,
        )
        try:
            sidecar = render_job(job, manifest, commit)
            print(
                f"[{index}/{total}] ok {job.output} ({sidecar['render_seconds']}s, "
                f"view={sidecar['settings']['view_transform']}, look={sidecar['settings']['look']})",
                flush=True,
            )
        except Exception as exc:
            failures.append(f"{job.model_id}/{job.part_id}/{job.scene}/{job.angle}: {exc}")
            print(
                f"[{index}/{total}] FAILED {job.model_id}/{job.part_id}/{job.scene}/{job.angle}: {exc}",
                file=sys.stderr,
                flush=True,
            )
            traceback.print_exc()

    if failures:
        print(f"\n{len(failures)} of {total} jobs failed:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    print(f"\nRendered {total} job(s).", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
