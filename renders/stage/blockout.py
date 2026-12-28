"""Blockout stage: turn a ``BlockoutSpec`` into a graybox scene plan and Blender scene.

Pure-Python planning lives in :func:`plan_blockout` (groups of primitives,
palette, camera framing and light plan) so it can be unit-tested without
Blender. :func:`build_blockout` creates the geometry in headless Blender using
the same primitives as the render pipeline.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from renders.llm.schema import BlockoutObject, BlockoutSpec
from renders.scripts.camera import framing_distance, look_at_euler, orbit_position

GREY = "#808080"
BLOCKOUT_OBJECT_PREFIX = "Blockout_"


@dataclass
class PlannedObject:
    id: str
    group: str
    kind: str
    size: tuple[float, float, float]
    location: tuple[float, float, float]
    rotation: tuple[float, float, float]
    colour: str
    material_family: str | None = None
    asset: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "group": self.group,
            "kind": self.kind,
            "size": list(self.size),
            "location": list(self.location),
            "rotation": list(self.rotation),
            "colour": self.colour,
            "material_family": self.material_family,
            "asset": self.asset,
        }


@dataclass
class PlannedLight:
    name: str
    type: str
    energy: float
    colour: tuple[float, float, float] = (1.0, 0.96, 0.9)
    elevation_deg: float | None = None
    azimuth_deg: float | None = None
    location: tuple[float, float, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "energy": self.energy,
            "colour": list(self.colour),
        }
        if self.type == "sun":
            data["elevation_deg"] = self.elevation_deg
            data["azimuth_deg"] = self.azimuth_deg
        else:
            data["location"] = list(self.location or (2.0, -2.0, 3.0))
        return data


@dataclass
class BlockoutPlan:
    title: str
    density: str
    seed: int
    groups: list[dict[str, Any]] = field(default_factory=list)
    objects: list[PlannedObject] = field(default_factory=list)
    palette: dict[str, str] = field(default_factory=dict)
    bounds_min: tuple[float, float, float] = (-1.0, -1.0, 0.0)
    bounds_max: tuple[float, float, float] = (1.0, 1.0, 2.0)
    camera: dict[str, Any] = field(default_factory=dict)
    camera_enabled: bool = True
    lights: list[PlannedLight] = field(default_factory=list)
    lights_enabled: bool = True
    placements: list[dict[str, Any]] = field(default_factory=list)
    source: str = "template"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "title": self.title,
            "density": self.density,
            "seed": self.seed,
            "source": self.source,
            "groups": self.groups,
            "objects": [o.to_dict() for o in self.objects],
            "palette": dict(self.palette),
            "bounds": {"min": list(self.bounds_min), "max": list(self.bounds_max)},
            "camera": dict(self.camera),
            "camera_enabled": self.camera_enabled,
            "lights": [light.to_dict() for light in self.lights],
            "lights_enabled": self.lights_enabled,
            "placements": list(self.placements),
        }


def _object_bounds(obj: BlockoutObject) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    # For rotated objects use a conservative sphere radius so the box still fits.
    rot = obj.rotation
    sx, sy, sz = (abs(float(v)) for v in obj.size)
    if any(abs(a) > 1e-6 for a in rot):
        radius = 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)
        sx = sy = sz = radius * 2.0
    cx, cy, cz = (float(v) for v in obj.location)
    return (cx - sx / 2.0, cy - sy / 2.0, cz - sz / 2.0), (cx + sx / 2.0, cy + sy / 2.0, cz + sz / 2.0)


def _subject_radius(spec: BlockoutSpec) -> float:
    subject_objects = [obj for group in spec.groups if group.category == "subject" for obj in group.objects]
    if not subject_objects:
        return 0.5
    radius = max(0.5 * math.sqrt(sum(float(v) ** 2 for v in obj.size)) for obj in subject_objects)
    return max(0.35, radius)


def _plan_prop_placements(
    spec: BlockoutSpec,
    *,
    subject_radius: float,
    camera_azimuth_deg: float,
) -> list[dict[str, Any]]:
    """Select and place library props suited to the spec's environment/style.

    Explicit placements from the brief always win; when the spec names no
    environment/style only explicit placements are returned. Returns ``[]``
    when the props manifest or catalogue is unavailable.
    """
    from renders.stage import placement as placement_mod

    try:
        catalogue = placement_mod.load_asset_catalogue()
    except Exception:
        catalogue = []
    scene_name = spec.environment or spec.style
    if catalogue and scene_name:
        return placement_mod.placement_for_scene(
            scene_name,
            style=spec.style,
            catalogue=catalogue,
            subject_radius=subject_radius,
            camera_azimuth_deg=camera_azimuth_deg,
            seed=spec.seed,
            explicit_placements=spec.placements,
        )
    if spec.placements and catalogue:
        by_id = {p["id"]: p for p in catalogue}
        chosen = [by_id[p["asset"]] for p in spec.placements if p.get("asset") in by_id]
        return placement_mod.plan_placements(
            chosen,
            subject_radius=subject_radius,
            camera_azimuth_deg=camera_azimuth_deg,
            seed=spec.seed,
            explicit_placements=spec.placements,
        )
    if not catalogue:
        return [dict(p, source=p.get("source", "explicit")) for p in spec.placements if isinstance(p, dict)]
    return []


def _prop_bounds(
    placements: Sequence[dict[str, Any]],
    catalogue: Sequence[dict[str, Any]],
) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    by_id = {p["id"]: p for p in catalogue}
    boxes: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    for item in placements:
        prop = by_id.get(str(item.get("asset") or ""))
        if prop is None:
            continue
        size = prop.get("bounds", {}).get("size_m") or [0.4, 0.4, 0.4]
        scale = float(item.get("scale", 1.0) or 1.0)
        sx, sy, sz = (float(v) * scale for v in size)
        loc = item.get("location") or (0.0, 0.0, 0.0)
        lx, ly, lz = (float(v) for v in loc)
        rot = item.get("rotation") or (0.0, 0.0, 0.0)
        if abs(float(rot[2])) > 1e-6:
            radius = 0.5 * math.hypot(sx, sy)
            sx = sy = radius * 2.0
        if item.get("wall_mount"):
            # Wall-mounted props sit against the wall with their body towards -Y.
            boxes.append(((lx - sx / 2.0, ly - sy, lz), (lx + sx / 2.0, ly, lz + sz)))
        else:
            # Props use a bottom-centre origin, so they extend upwards from their
            # placement height (which already includes any platform height).
            boxes.append(((lx - sx / 2.0, ly - sy / 2.0, lz), (lx + sx / 2.0, ly + sy / 2.0, lz + sz)))
    return boxes


def plan_blockout(
    spec: BlockoutSpec,
    *,
    colours: bool | None = None,
    camera_enabled: bool | None = None,
    lights_enabled: bool | None = None,
    props: bool | None = None,
    aspect: float = 4.0 / 3.0,
) -> BlockoutPlan:
    """Plan geometry, colours, camera framing and lights from a validated spec."""
    use_colours = spec.colour if colours is None else bool(colours)
    use_camera = spec.camera_enabled if camera_enabled is None else bool(camera_enabled)
    use_lights = spec.lights_enabled if lights_enabled is None else bool(lights_enabled)

    groups_out: list[dict[str, Any]] = []
    objects: list[PlannedObject] = []
    palette: dict[str, str] = {}
    for group in spec.groups:
        group_colour = group.colour
        palette[group.id] = group_colour
        group_objects: list[dict[str, Any]] = []
        for obj in group.objects:
            colour = obj.colour or group_colour
            colour = colour if use_colours else GREY
            planned = PlannedObject(
                id=obj.id,
                group=group.id,
                kind=obj.kind,
                size=(float(obj.size[0]), float(obj.size[1]), float(obj.size[2])),
                location=(float(obj.location[0]), float(obj.location[1]), float(obj.location[2])),
                rotation=(float(obj.rotation[0]), float(obj.rotation[1]), float(obj.rotation[2])),
                colour=colour.upper(),
                material_family=obj.material_family,
                asset=obj.asset,
            )
            objects.append(planned)
            group_objects.append(planned.to_dict())
        groups_out.append(
            {
                "id": group.id,
                "label": group.label,
                "category": group.category,
                "colour": group_colour if use_colours else GREY,
                "objects": group_objects,
            }
        )

    # Library prop placements suited to the spec's environment/style.
    cam_cfg = dict(spec.camera or {})
    azimuth = float(cam_cfg.get("azimuth_deg", 38.0))
    use_props = True if props is None else bool(props)
    placements: list[dict[str, Any]] = []
    prop_boxes: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    if use_props:
        placements = _plan_prop_placements(spec, subject_radius=_subject_radius(spec), camera_azimuth_deg=azimuth)
        if placements:
            from renders.stage import placement as placement_mod

            try:
                catalogue = placement_mod.load_asset_catalogue()
            except Exception:
                catalogue = []
            prop_boxes = _prop_bounds(placements, catalogue)

    # Bounds across all planned geometry and placed props.
    if objects:
        lo = [float("inf")] * 3
        hi = [float("-inf")] * 3
        for obj in objects:
            bmin, bmax = _object_bounds(
                BlockoutObject(
                    id=obj.id,
                    kind=obj.kind,
                    size=obj.size,
                    location=obj.location,
                    rotation=obj.rotation,
                    colour=obj.colour,
                )
            )
            for axis in range(3):
                lo[axis] = min(lo[axis], bmin[axis])
                hi[axis] = max(hi[axis], bmax[axis])
        for bmin, bmax in prop_boxes:
            for axis in range(3):
                lo[axis] = min(lo[axis], bmin[axis])
                hi[axis] = max(hi[axis], bmax[axis])
        bounds_min = (lo[0], lo[1], lo[2])
        bounds_max = (hi[0], hi[1], hi[2])
    else:
        bounds_min, bounds_max = spec.bounds()
    size = tuple(max(bounds_max[i] - bounds_min[i], 0.05) for i in range(3))
    centre = tuple((bounds_min[i] + bounds_max[i]) / 2.0 for i in range(3))

    lens_mm = float(cam_cfg.get("lens_mm", 50.0))
    elevation = float(cam_cfg.get("elevation_deg", 24.0))
    margin = float(cam_cfg.get("margin", 1.2))
    target = cam_cfg.get("target")
    if not target or not all(math.isfinite(float(v)) for v in target):
        target = centre
    # Frame the whole blockout: use the larger of the spec target and bounds centre,
    # and make sure every object fits by pushing the camera out if needed.
    distance = framing_distance(size, lens_mm, aspect=aspect, margin=margin)
    location = orbit_position(target, distance, azimuth, elevation)
    fit_boxes = [
        _object_bounds(BlockoutObject(id=obj.id, kind=obj.kind, size=obj.size, location=obj.location, rotation=obj.rotation))
        for obj in objects
    ]
    fit_boxes.extend(prop_boxes)
    for _ in range(8):
        fits = True
        for bmin, bmax in fit_boxes:
            for x in (bmin[0], bmax[0]):
                for y in (bmin[1], bmax[1]):
                    for z in (bmin[2], bmax[2]):
                        if not _point_in_view(location, look_at_euler(location, target), (x, y, z), lens_mm, aspect, margin=1.0):
                            fits = False
                            break
                    if not fits:
                        break
                if not fits:
                    break
            if not fits:
                break
        if fits:
            break
        distance *= 1.15
        location = orbit_position(target, distance, azimuth, elevation)
    camera_plan = {
        "location": [round(v, 4) for v in location],
        "target": [round(float(v), 4) for v in target],
        "rotation": [round(v, 5) for v in look_at_euler(location, target)],
        "lens_mm": lens_mm,
        "sensor_width_mm": 36.0,
        "azimuth_deg": azimuth,
        "elevation_deg": elevation,
        "distance": round(distance, 4),
        "framing_size": [round(size[0], 4), round(size[1], 4), round(size[2], 4)],
        "margin": margin,
    }

    lights: list[PlannedLight] = []
    if use_lights:
        raw_lights = spec.lights or [
            {
                "type": "sun",
                "name": "BlockoutSun",
                "energy": 3.2,
                "colour": [1.0, 0.96, 0.9],
                "elevation_deg": 46.0,
                "azimuth_deg": 140.0,
            }
        ]
        for light in raw_lights:
            ltype = str(light.get("type", "sun")).lower()
            colour = tuple(float(v) for v in (light.get("colour") or (1.0, 0.96, 0.9)))
            if len(colour) != 3:
                colour = (1.0, 0.96, 0.9)
            lights.append(
                PlannedLight(
                    name=str(light.get("name") or f"BlockoutLight{len(lights) + 1}"),
                    type=ltype,
                    energy=float(light.get("energy", 3.0 if ltype == "sun" else 100.0)),
                    colour=colour,  # type: ignore[arg-type]
                    elevation_deg=float(light.get("elevation_deg", 45.0)) if ltype == "sun" else None,
                    azimuth_deg=float(light.get("azimuth_deg", 140.0)) if ltype == "sun" else None,
                    location=tuple(float(v) for v in (light.get("location") or (2.0, -2.0, 3.0))) if ltype != "sun" else None,  # type: ignore[arg-type]
                )
            )
    return BlockoutPlan(
        title=spec.title,
        density=spec.density,
        seed=spec.seed,
        groups=groups_out,
        objects=objects,
        palette=palette,
        bounds_min=bounds_min,
        bounds_max=bounds_max,
        camera=camera_plan,
        camera_enabled=use_camera,
        lights=lights,
        lights_enabled=use_lights,
        placements=placements,
        source=spec.source,
    )


def _point_in_view(
    location: Sequence[float],
    rotation: Sequence[float],
    point: Sequence[float],
    lens_mm: float,
    aspect: float,
    *,
    margin: float = 1.0,
) -> bool:
    """Check whether ``point`` projects inside the camera frame (pure python)."""
    # Build camera basis from the Blender XYZ euler rotation.
    cx, cy, cz = math.cos(rotation[0]), math.cos(rotation[1]), math.cos(rotation[2])
    sx, sy, sz = math.sin(rotation[0]), math.sin(rotation[1]), math.sin(rotation[2])
    # Rotation matrix R = Rz @ Ry @ Rx; camera looks down -Z.
    r00 = cz * cy
    r01 = cz * sy * sx - sz * cx
    r02 = cz * sy * cx + sz * sx
    r10 = sz * cy
    r11 = sz * sy * sx + cz * cx
    r12 = sz * sy * cx - cz * sx
    r20 = -sy
    r21 = cy * sx
    r22 = cy * cx
    dx, dy, dz = (point[i] - location[i] for i in range(3))
    # World -> camera = R^T @ d
    px = r00 * dx + r10 * dy + r20 * dz
    py = r01 * dx + r11 * dy + r21 * dz
    pz = r02 * dx + r12 * dy + r22 * dz
    depth = -pz
    if depth <= 1e-4:
        return False
    sensor_width = 36.0
    half_w = (sensor_width / 2.0) / lens_mm
    half_h = ((sensor_width / aspect) / 2.0) / lens_mm
    limit = 1.0 / margin
    if abs(px / depth) > half_w * limit:
        return False
    if abs(py / depth) > half_h * limit:
        return False
    return True


# ---------------------------------------------------------------------------
# Blender build (lazy bpy)
# ---------------------------------------------------------------------------


def _slug(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value).strip("-")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned or "blockout"


def build_blockout(
    spec: BlockoutSpec | BlockoutPlan,
    out_dir: str | Path | None = None,
    *,
    colours: bool | None = None,
    camera: bool | None = None,
    lights: bool | None = None,
    props: bool | None = None,
    props_root: str | Path | None = None,
    save_blend: bool = False,
    render: bool = False,
    resolution: tuple[int, int] | str = (640, 480),
    samples: int = 12,
    seed: int | None = None,
    name: str | None = None,
    extra_settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the graybox scene in the current Blender scene and export artefacts."""
    import bpy  # noqa: F401  (lazy)

    from renders.materials import filament
    from renders.materials.filament import simple_material
    from renders.scripts import blender_utils as bu
    from renders.scripts.camera import parse_resolution

    plan = (
        spec
        if isinstance(spec, BlockoutPlan)
        else plan_blockout(spec, colours=colours, camera_enabled=camera, lights_enabled=lights, props=props)
    )
    bu.reset_scene()
    filament._clear_cache()
    scene = bpy.context.scene

    materials: dict[str, Any] = {}

    def _mat(colour: str):
        key = colour.upper()
        if key not in materials:
            materials[key] = simple_material(f"Blockout_{key.lstrip('#')}", key, roughness=0.78, specular=0.25)
        return materials[key]

    created: list[Any] = []
    for obj in plan.objects:
        mat = _mat(obj.colour or GREY)
        rot = obj.rotation
        name_obj = f"{BLOCKOUT_OBJECT_PREFIX}{obj.group}_{obj.id}".replace("-", "_")
        kind = obj.kind
        loc = obj.location
        if kind == "box":
            item = bu.box(name_obj, obj.size, location=loc, rotation=rot, material=mat)
        elif kind == "plane":
            item = bu.plane(name_obj, (obj.size[0], obj.size[1]), location=loc, rotation=rot, material=mat)
        elif kind == "cylinder":
            radius = max(obj.size[0], obj.size[1]) / 2.0
            item = bu.cylinder(name_obj, radius, obj.size[2], location=loc, rotation=rot, material=mat)
        elif kind == "cone":
            radius = max(obj.size[0], obj.size[1]) / 2.0
            item = bu.cylinder(name_obj, radius, obj.size[2], location=loc, rotation=rot, material=mat, radius2=0.0)
        elif kind == "sphere":
            item = bu.sphere(name_obj, max(obj.size) / 2.0, location=loc, material=mat, scale=(obj.size[0] / max(obj.size), obj.size[1] / max(obj.size), obj.size[2] / max(obj.size)))
        elif kind == "torus":
            major = max(obj.size[0], obj.size[1]) / 2.0
            minor = max(obj.size[2] / 2.0, 0.01)
            item = bu.torus(name_obj, major, minor, location=loc, rotation=rot, material=mat)
        else:
            item = bu.box(name_obj, obj.size, location=loc, rotation=rot, material=mat)
        created.append(item)

    prop_objs: list[Any] = []
    prop_error: str | None = None
    if plan.placements and props is not False:
        from renders.stage import placement as placement_mod

        try:
            prop_objs = placement_mod.apply_placements(plan.placements, props_root=props_root)
        except Exception as exc:  # pragma: no cover - defensive, props are optional
            prop_error = str(exc)

    cam_obj = None
    if plan.camera_enabled:
        cam = plan.camera
        cam_obj = bu.camera(
            "BlockoutCamera",
            lens=float(cam.get("lens_mm", 50.0)),
            location=tuple(cam["location"]),
            target=tuple(cam["target"]),
        )
        scene.camera = cam_obj

    light_objs: list[Any] = []
    if plan.lights_enabled:
        for light in plan.lights:
            if light.type == "sun":
                light_objs.append(
                    bu.sun_light(
                        light.name,
                        light.elevation_deg if light.elevation_deg is not None else 45.0,
                        light.azimuth_deg if light.azimuth_deg is not None else 140.0,
                        energy=light.energy,
                        color=light.colour,
                    )
                )
            elif light.type == "area":
                light_objs.append(bu.area_light(light.name, location=light.location or (2.0, -2.0, 3.0), target=plan.camera.get("target"), energy=light.energy, color=light.colour))
            else:
                light_objs.append(bu.point_light(light.name, location=light.location or (2.0, -2.0, 3.0), energy=light.energy, color=light.colour))

    # Neutral blockout world: dim grey when lights are off, soft sky-ish fill when on.
    world = bpy.data.worlds.new("BlockoutWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (0.05, 0.055, 0.065, 1.0) if plan.lights_enabled else (0.02, 0.02, 0.02, 1.0)
        bg.inputs["Strength"].default_value = 1.0

    width, height = parse_resolution(resolution)
    effective_seed = int(seed if seed is not None else plan.seed)
    bu.configure_render(scene, width, height, samples, effective_seed, denoise=True)

    base_dir: Path | None = Path(out_dir) if out_dir else None
    if base_dir is not None:
        base_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(name or plan.title)
    artefacts: dict[str, Any] = {
        "title": plan.title,
        "slug": slug,
        "objects": len(plan.objects),
        "groups": len(plan.groups),
        "camera": plan.camera_enabled,
        "lights": len(plan.lights) if plan.lights_enabled else 0,
        "props": len(prop_objs),
        "colours": plan.objects[0].colour != GREY if plan.objects else False,
        "resolution": [width, height],
        "samples": int(samples),
        "files": {},
    }
    if base_dir is not None:
        blend_path = base_dir / f"{slug}.blend"
        spec_path = base_dir / f"{slug}.json"
        payload = plan.to_dict()
        payload["blender"] = {
            "objects": len(created),
            "camera": cam_obj.name if cam_obj is not None else None,
            "lights": [o.name for o in light_objs],
            "props": sorted(o.name for o in prop_objs),
            "prop_error": prop_error,
            "colours": bool(colours if colours is not None else getattr(spec, "colour", True)),
            "resolution": [width, height],
            "samples": int(samples),
        }
        if extra_settings:
            payload["settings"] = dict(extra_settings)
        spec_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        artefacts["files"]["spec"] = str(spec_path)
        if save_blend:
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
            artefacts["files"]["blend"] = str(blend_path)
        if render and cam_obj is not None:
            image_path = base_dir / f"{slug}-render.png"
            bu.render_to(scene, str(image_path))
            artefacts["files"]["render"] = str(image_path)
    return artefacts


def lane_one_liner() -> str:
    """Small helper used in docs/tests: the canonical CLI invocation."""
    return "blender -b --factory-startup -P renders/scripts/blockout.py -- --brief renders/scenes/briefs/studio_hero.yaml"
