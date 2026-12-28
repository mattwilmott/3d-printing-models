"""Shared procedural props and environment helpers for scene modules.

Everything here is built from Blender primitives and procedural materials at
runtime: no external assets are downloaded or required. Conventions follow
Australian norms (240 V GPOs with rocker switches, Colorbond/weatherboard
homes, metric units, right-hand-drive vehicles, Southern Hemisphere sun in the
north, summer Christmas).
"""

from __future__ import annotations

import math
import warnings

import bpy
from mathutils import Euler, Vector

from renders.materials import pbr
from renders.materials.filament import emissive_material, simple_material
from renders.scripts import blender_utils as bu

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

COLORBOND = {
    "monument": "#3B3F42",
    "basalt": "#53565A",
    "shale_grey": "#6E7276",
    "surfmist": "#E3DDD2",
    "dune": "#C9B79E",
    "paperbark": "#D8C9B0",
    "deep_ocean": "#2E5B78",
    "manor_red": "#8C3B32",
    "cottage_green": "#5F6F5A",
    "pale_eucalypt": "#B8BFA8",
    "jasper": "#6E4B3A",
    "night_sky": "#2B3440",
}

TIMBER = {
    "spotted_gum": "#B58B5E",
    "jarrah": "#7A4A31",
    "merbau": "#6B3F2A",
    "pine": "#D9B98A",
    "blackbutt": "#C29A6B",
    "ply": "#C8A97A",
}

AUSSIE_CAR = {
    "white": "#E8E8E4",
    "silver": "#B7BABD",
    "charcoal": "#33373B",
    "blue": "#2D4A6B",
    "red": "#9E2F2A",
}


# ---------------------------------------------------------------------------
# PBR context (final tier)
# ---------------------------------------------------------------------------

_PBR_CONTEXT: dict = {
    "enabled": False,
    "assets_root": None,
    "manifest": None,
    "families": set(),
    "hdri": None,
}
_PBR_WARNED: set = set()


def configure_pbr(enabled: bool, assets_root=None) -> dict:
    """Reset PBR usage tracking and load the manifest once when enabled."""
    requested = bool(enabled)
    _PBR_CONTEXT["enabled"] = False
    _PBR_CONTEXT["assets_root"] = assets_root
    _PBR_CONTEXT["manifest"] = None
    _PBR_CONTEXT["families"] = set()
    _PBR_CONTEXT["hdri"] = None
    _PBR_WARNED.clear()
    if not requested:
        return _PBR_CONTEXT
    try:
        available, problems = pbr.assets_available(assets_root)
    except Exception as exc:
        available, problems = False, [str(exc)]
    if not available:
        detail = "; ".join(str(problem) for problem in (problems or [])) or "assets unavailable"
        _warn_once("assets", f"PBR assets unavailable; using procedural materials ({detail})")
        return _PBR_CONTEXT
    try:
        manifest = pbr.load_pbr_manifest(assets_root)
    except Exception as exc:
        _warn_once("assets", f"PBR manifest could not be loaded; using procedural materials ({exc})")
        return _PBR_CONTEXT
    _PBR_CONTEXT["manifest"] = manifest
    _PBR_CONTEXT["enabled"] = True
    return _PBR_CONTEXT


def pbr_context() -> dict:
    return _PBR_CONTEXT


def pbr_used_families() -> list[str]:
    return sorted(_PBR_CONTEXT.get("families") or ())


def pbr_used_hdri() -> str | None:
    return _PBR_CONTEXT.get("hdri")


def is_pbr_enabled() -> bool:
    return bool(_PBR_CONTEXT.get("enabled"))


def _warn_once(key: str, message: str) -> None:
    if key in _PBR_WARNED:
        return
    _PBR_WARNED.add(key)
    warnings.warn(message, RuntimeWarning, stacklevel=3)


def _resolve_family_key(family: str) -> str:
    manifest = _PBR_CONTEXT.get("manifest")
    if not manifest:
        return family
    try:
        entry = pbr.resolve_family(manifest, family)
    except Exception:
        return family
    if entry is None:
        return family
    families = manifest.get("families") or {}
    for key, candidate in families.items():
        if candidate is entry:
            return str(key)
    for key, candidate in families.items():
        try:
            if candidate == entry:
                return str(key)
        except Exception:
            continue
    return family


def _record_pbr_family(family: str) -> None:
    resolved = _resolve_family_key(family)
    families = _PBR_CONTEXT.get("families")
    if not isinstance(families, set):
        families = set()
        _PBR_CONTEXT["families"] = families
    families.add(resolved)


def _try_pbr_material(name: str, family: str, colour, **kwargs) -> bpy.types.Material | None:
    try:
        mat = pbr.pbr_material(
            name,
            family,
            colour,
            assets_root=_PBR_CONTEXT.get("assets_root"),
            pbr_manifest=_PBR_CONTEXT.get("manifest"),
            **kwargs,
        )
    except Exception as exc:
        _warn_once(f"family:{family}", f"PBR material {family!r} failed for {name!r}; using procedural fallback ({exc})")
        return None
    if mat is None:
        _warn_once(f"family:{family}", f"PBR material {family!r} unavailable for {name!r}; using procedural fallback")
        return None
    _record_pbr_family(family)
    return mat


def _is_transparent_material(colour, kw: dict) -> bool:
    try:
        if float(kw.get("alpha", 1.0)) < 1.0:
            return True
    except (TypeError, ValueError):
        pass
    try:
        if float(kw.get("transmission", 0.0)) > 0.0:
            return True
    except (TypeError, ValueError):
        pass
    if isinstance(colour, (tuple, list)) and len(colour) >= 4:
        try:
            if float(colour[3]) < 1.0:
                return True
        except (TypeError, ValueError):
            pass
    return False


def _infer_family(name, colour, kind: str = "M") -> str | None:
    """Conservative name-based PBR family inference for untagged materials."""
    try:
        text = name if isinstance(name, str) else str(name)
    except Exception:
        return None
    if not text:
        return None
    colour_hex = None
    try:
        if isinstance(colour, str):
            colour_hex = colour.strip().lower()
    except Exception:
        colour_hex = None
    if kind == "bump":
        if text.startswith("Floor_"):
            return "wood"
        if colour_hex is not None and "Floor" in text and colour_hex in {str(v).lower() for v in TIMBER.values()}:
            return "wood"
        if text.startswith("Wall_"):
            return "plaster_paint"
        if text.startswith("Deck_"):
            return "wood"
        if text.startswith("Grass_"):
            return "grass"
        if text.startswith("Paving_"):
            return "concrete"
        if text.startswith("Fence_"):
            return "metal_painted"
        if text.startswith("Weatherboard_"):
            return "metal_painted"
        if text.startswith("Colorbond_"):
            return "metal_painted"
        if any(tag in text for tag in ("Towel", "BathMat", "BedLinen", "BedDuvet", "BedThrow", "BedRug", "Curtain")):
            return "fabric"
        return None
    if "CarGlass" in text or "WindowGlass" in text:
        return None
    if text.startswith("Floor_"):
        return "wood"
    if text.startswith("Wall_"):
        return "plaster_paint"
    if text.startswith("Skirting") or text.startswith("Ceiling"):
        return "plaster_paint"
    if text.startswith("GPO_") or text.startswith("Switch"):
        return "plastic_matte"
    if text.startswith("CarPaint"):
        return "metal_painted"
    if text.startswith("Tyre"):
        return "rubber"
    if text.startswith(("Monitor", "Keyboard", "Mouse")):
        return "plastic_matte"
    if text.startswith("Galvanised") or text.startswith("FencePost"):
        return "metal_brushed"
    if text.startswith("EucalyptLeaf"):
        return "leaves"
    if text.startswith("EucalyptBark"):
        return "bark"
    if text.startswith("Cloth_") or any(tag in text for tag in ("Towel", "UmbrellaCanopy", "UmbrellaStripe")):
        return "fabric"
    return None


def M(name: str, colour, *, family: str | None = None, **kw) -> bpy.types.Material:
    """Cached prop material factory (PBR on final tier, procedural fallback)."""
    if not is_pbr_enabled():
        return simple_material(name, colour, **kw)
    family_used = family if family is not None else _infer_family(name, colour, "M")
    if family_used is not None and colour is not None and not _is_transparent_material(colour, kw):
        mat = _try_pbr_material(
            name,
            family_used,
            colour,
            roughness=kw.get("roughness"),
            metallic=kw.get("metallic", 0.0),
            coat=kw.get("coat", 0.0),
            sheen=kw.get("sheen", 0.0),
            specular=kw.get("specular"),
            transmission=kw.get("transmission", 0.0),
            ior=kw.get("ior"),
            emission=kw.get("emission"),
            emission_strength=kw.get("emission_strength", 0.0),
        )
        if mat is not None:
            return mat
    return simple_material(name, colour, **kw)


def E(name: str, colour: str, strength: float = 4.0) -> bpy.types.Material:
    return emissive_material(name, colour, strength)


def bump_material(
    name: str,
    colour: str,
    *,
    roughness: float = 0.6,
    metallic: float = 0.0,
    scale: float = 40.0,
    direction: str = "Z",
    strength: float = 0.4,
    distortion: float = 0.0,
    wave: bool = True,
    distance: float = 0.005,
    noise_detail: float = 2.0,
    family: str | None = None,
) -> bpy.types.Material:
    """Simple Principled material with a procedural bump (corrugation, grass, timber grain)."""
    if is_pbr_enabled():
        family_used = family if family is not None else _infer_family(name, colour, "bump")
        if family_used is not None:
            mat = _try_pbr_material(
                name,
                family_used,
                colour,
                roughness=roughness,
                metallic=metallic,
                scale=max(0.25, min(6.0, abs(scale) / 40.0)),
                normal_strength=1.0,
                bump_scale=max(0.4, min(1.5, strength / 0.4)),
            )
            if mat is not None:
                return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = _linear(colour)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    coord = nt.nodes.new("ShaderNodeTexCoord")
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    if wave:
        tex = nt.nodes.new("ShaderNodeTexWave")
        tex.wave_type = "BANDS"
        tex.bands_direction = direction
        tex.wave_profile = "SIN"
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Distortion"].default_value = distortion
        tex.inputs["Detail"].default_value = noise_detail
        nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    else:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = noise_detail
        nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _linear(colour):
    from renders.materials.presets import hex_to_linear_rgba

    if isinstance(colour, str):
        return hex_to_linear_rgba(colour)
    t = tuple(float(c) for c in colour)
    return t if len(t) == 4 else (t[0], t[1], t[2], 1.0)


# ---------------------------------------------------------------------------
# Model slot and camera metadata
# ---------------------------------------------------------------------------


def slot(location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), name: str = "MODEL_SLOT") -> bpy.types.Object:
    """Create the MODEL_SLOT empty the renderer parents the imported model to."""
    return bu.new_empty(name, location=location, rotation=rotation, size=0.05)


def camera_cfg(
    *,
    lens: float = 50.0,
    margin: float = 1.25,
    crop: float = 1.0,
    target=None,
    azimuth_offset: float = 0.0,
    elevation_offset: float = 0.0,
    angles: dict | None = None,
    up=None,
    dof: bool = False,
    fstop: float = 2.8,
) -> dict:
    """Camera metadata consumed by render_model.py.

    ``angles`` maps configured angle names to explicit (azimuth_deg,
    elevation_deg) tuples, overriding the generic orbit presets.
    """
    cfg = {
        "lens": float(lens),
        "margin": float(margin),
        "crop": float(crop),
        "azimuth_offset": float(azimuth_offset),
        "elevation_offset": float(elevation_offset),
        "dof": bool(dof),
        "fstop": float(fstop),
    }
    if target is not None:
        cfg["target"] = tuple(float(v) for v in target)
    if up is not None:
        cfg["up"] = tuple(float(v) for v in up)
    if angles:
        cfg["angles"] = {k: (float(v[0]), float(v[1])) for k, v in angles.items()}
    return cfg


# ---------------------------------------------------------------------------
# Lighting / sky
# ---------------------------------------------------------------------------

# Time-of-day presets for the Southern Hemisphere: sun azimuth 0 = due north.
# Positive azimuth rotates clockwise towards east (morning), negative towards
# west (afternoon).
TIME_OF_DAY = {
    "morning": {"elevation": 28.0, "azimuth": 68.0, "energy": 3.2, "colour": "#FFE7CC", "sky": 0.38, "exposure": 0.0},
    "midday": {"elevation": 64.0, "azimuth": 12.0, "energy": 4.2, "colour": "#FFF7EC", "sky": 0.48, "exposure": 0.0},
    "afternoon": {"elevation": 36.0, "azimuth": -58.0, "energy": 3.6, "colour": "#FFE0B8", "sky": 0.42, "exposure": 0.0},
    "golden_hour": {"elevation": 10.0, "azimuth": -66.0, "energy": 3.6, "colour": "#FFC182", "sky": 0.30, "exposure": 0.15},
    "overcast": {"elevation": 42.0, "azimuth": 20.0, "energy": 1.0, "colour": "#EEF2F7", "sky": 0.95, "exposure": 0.0},
    "dusk": {"elevation": 3.0, "azimuth": -55.0, "energy": 0.55, "colour": "#FF9B66", "sky": 0.22, "exposure": 0.35},
}


def sun_and_sky(scene: bpy.types.Scene, tod: str = "midday", *, sun_scale: float = 1.0, sky_scale: float = 1.0) -> dict:
    """Create a sun lamp plus procedural sky world for a time-of-day preset."""
    preset = TIME_OF_DAY.get(tod, TIME_OF_DAY["midday"])
    world = bu.world_with_sky(
        scene,
        sun_elevation_deg=preset["elevation"],
        sun_rotation_deg=preset["azimuth"],
        strength=preset["sky"] * sky_scale,
        sun_disc=False,
    )
    sun = bu.sun_light(
        "Sun",
        elevation_deg=preset["elevation"],
        azimuth_deg=preset["azimuth"],
        energy=preset["energy"] * sun_scale,
        color=_linear(preset["colour"])[:3],
    )
    return {"world": world, "sun": sun, "preset": preset, "exposure": preset["exposure"]}


def scene_world(
    scene: bpy.types.Scene,
    *,
    colour,
    strength: float = 1.0,
    hdri: str | None = None,
    hdri_strength: float = 0.35,
    rotation_deg: float = 0.0,
    keep_background: bool = True,
):
    """Configure the scene world: HDRI fill on final tier, flat colour otherwise."""
    if is_pbr_enabled() and hdri:
        background = None
        if keep_background:
            try:
                channels = tuple(float(c) for c in colour)[:3]
                if len(channels) == 3:
                    background = (
                        channels[0] * strength,
                        channels[1] * strength,
                        channels[2] * strength,
                        1.0,
                    )
            except (TypeError, ValueError):
                background = None
        world = bu.world_with_hdri(
            scene,
            hdri,
            strength=hdri_strength,
            rotation_deg=rotation_deg,
            background=background,
            assets_root=_PBR_CONTEXT.get("assets_root"),
        )
        if world is not None:
            _PBR_CONTEXT["hdri"] = hdri
            return world
    return bu.world_with_colour(scene, colour=colour, strength=strength)


# ---------------------------------------------------------------------------
# Architecture
# ---------------------------------------------------------------------------


def room(
    scene: bpy.types.Scene,
    *,
    width: float = 5.0,
    depth: float = 4.5,
    height: float = 2.5,
    floor_colour: str = TIMBER["spotted_gum"],
    wall_colour: str = COLORBOND["surfmist"],
    floor_reflect: float = 0.3,
    back_wall: bool = True,
    side_walls: bool = True,
    ceiling: bool = False,
    floor_y_offset: float = 0.0,
) -> dict:
    """Room shell: floor at z=0 spanning x ±width/2 and y ±depth/2, back wall at +Y."""
    floor_mat = bump_material(
        f"Floor_{floor_colour}",
        floor_colour,
        roughness=0.38,
        scale=14.0,
        direction="X",
        strength=0.12,
        distortion=1.4,
        noise_detail=3.0,
        distance=0.002,
    )
    wall_mat = bump_material(
        f"Wall_{wall_colour}",
        wall_colour,
        roughness=0.82,
        scale=95.0,
        direction="Z",
        strength=0.06,
        wave=True,
        distance=0.001,
    )
    floor = bu.plane("Floor", (width, depth), location=(0.0, floor_y_offset, 0.0), material=floor_mat)
    walls = {}
    if back_wall:
        walls["back"] = bu.box("BackWall", (width, 0.08, height), location=(0.0, depth / 2.0 + 0.04, height / 2.0), material=wall_mat)
    if side_walls:
        walls["left"] = bu.box("LeftWall", (0.08, depth, height), location=(-width / 2.0 - 0.04, floor_y_offset, height / 2.0), material=wall_mat)
        walls["right"] = bu.box("RightWall", (0.08, depth, height), location=(width / 2.0 + 0.04, floor_y_offset, height / 2.0), material=wall_mat)
    if ceiling:
        walls["ceiling"] = bu.box("Ceiling", (width, depth, 0.06), location=(0.0, floor_y_offset, height + 0.03), material=M("CeilingWhite", "#F2EFEA", roughness=0.9))
    return {"floor": floor, "walls": walls, "floor_mat": floor_mat, "wall_mat": wall_mat, "width": width, "depth": depth, "height": height}


def skirting(scene: bpy.types.Scene, width: float, depth: float, height: float = 0.085) -> bpy.types.Object:
    trim = M("SkirtingWhite", "#F4F1EB", roughness=0.45)
    return bu.box("Skirting", (width, 0.02, height), location=(0.0, depth / 2.0 - 0.012, height / 2.0), material=trim)


def gpo(location=(0.0, 0.0, 0.3), rotation=(0.0, 0.0, 0.0), *, name: str = "GPO", switch_on: bool = True, scale: float = 1.0) -> bpy.types.Object:
    """Australian double 240 V GPO with individual rocker switches.

    Built facing -Y with the wall surface on the plane y=0; ``location`` is the
    point on the wall where the plate is centred. Rotation turns it to other
    walls (e.g. +90°/ -90° about Z for side walls, 90° about X for bench tops).
    """
    plate_mat = M("GPO_Plate", "#F1EFEA", roughness=0.35, coat=0.2)
    dark_mat = M("GPO_Dark", "#26282B", roughness=0.6)
    pin_mat = M("GPO_Pin", "#B9B3A4", roughness=0.3, metallic=0.8)
    rocker_on = M("GPO_Rocker", "#E9E6DF", roughness=0.3)
    led_mat = E("GPO_LED", "#7CFF8A", 3.0) if switch_on else dark_mat

    objs: list[bpy.types.Object] = []
    objs.append(bu.box(f"{name}_Plate", (0.084 * scale, 0.010 * scale, 0.084 * scale), (0.0, -0.005 * scale, 0.0), (0, 0, 0), plate_mat, bevel=0.002 * scale))
    for i, x in enumerate((-0.02 * scale, 0.02 * scale)):
        objs.append(bu.box(f"{name}_Outlet_{i}", (0.030 * scale, 0.002 * scale, 0.030 * scale), (x, -0.0115 * scale, 0.004 * scale), (0, 0, 0), dark_mat, bevel=0.0015 * scale))
        # Angled Australian pins: two at ±30° low, one vertical top.
        for a in (-30, 30):
            rad = math.radians(a)
            objs.append(bu.box(f"{name}_Pin_{i}_{a}", (0.0055 * scale, 0.002 * scale, 0.013 * scale), (x + math.sin(rad) * 0.008 * scale, -0.013 * scale, 0.002 * scale), (0, 0, 0), pin_mat))
        objs.append(bu.box(f"{name}_Earth_{i}", (0.0045 * scale, 0.002 * scale, 0.012 * scale), (x, -0.013 * scale, 0.012 * scale), (0, 0, 0), pin_mat))
        # Rocker switch beneath each outlet, plus status LED.
        objs.append(bu.box(f"{name}_Rocker_{i}", (0.016 * scale, 0.004 * scale, 0.011 * scale), (x, -0.0125 * scale, -0.026 * scale), (math.radians(-8), 0, 0), rocker_on, bevel=0.0012 * scale))
        objs.append(bu.cylinder(f"{name}_LED_{i}", 0.0018 * scale, 0.002 * scale, (x + (0.011 if i == 0 else -0.011) * scale, -0.011 * scale, -0.026 * scale), (math.radians(90), 0, 0), led_mat, segments=12))
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.02)
    for o in objs:
        o.parent = parent
    return parent


def light_switch(location=(0.0, 0.0, 1.15), rotation=(0.0, 0.0, 0.0), name: str = "LightSwitch") -> bpy.types.Object:
    plate_mat = M("SwitchPlate", "#F1EFEA", roughness=0.35)
    objs = [
        bu.box(f"{name}_Plate", (0.084, 0.010, 0.084), (0.0, -0.005, 0.0), material=plate_mat, bevel=0.002),
        bu.box(f"{name}_Rocker", (0.022, 0.006, 0.036), (0.0, -0.012, 0.0), material=M("SwitchRocker", "#E9E6DF", roughness=0.3), bevel=0.0015),
    ]
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.02)
    for o in objs:
        o.parent = parent
    return parent


def window(
    location=(0.0, 0.0, 1.4),
    size=(1.4, 1.1),
    rotation=(0.0, 0.0, 0.0),
    *,
    name: str = "Window",
    frame_colour: str = "#F4F1EB",
    view: str = "garden",
) -> bpy.types.Object:
    """Simple window set into a wall plane (y=0 facing -Y) with bright exterior backing."""
    fw = 0.045
    frame_mat = M(f"WindowFrame_{frame_colour}", frame_colour, roughness=0.4)
    glass_mat = M("WindowGlass", "#CFE4EE", roughness=0.05, transmission=0.7, alpha=0.35)
    backdrop_colour = "#9EC7E4" if view == "sky" else "#A8C99A"
    backdrop_mat = E(f"WindowView_{view}", backdrop_colour, 1.4)
    w, h = size
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.05)
    parts = [
        bu.box(f"{name}_Top", (w, 0.06, fw), (0.0, 0.0, h / 2 - fw / 2), material=frame_mat),
        bu.box(f"{name}_Bottom", (w, 0.09, fw), (0.0, -0.01, -h / 2 + fw / 2), material=frame_mat),
        bu.box(f"{name}_Left", (fw, 0.06, h), (-w / 2 + fw / 2, 0.0, 0.0), material=frame_mat),
        bu.box(f"{name}_Right", (fw, 0.06, h), (w / 2 - fw / 2, 0.0, 0.0), material=frame_mat),
        bu.box(f"{name}_Mullion", (0.03, 0.05, h - 2 * fw), (0.0, 0.0, 0.0), material=frame_mat),
        bu.box(f"{name}_Glass", (w - 2 * fw, 0.004, h - 2 * fw), (0.0, 0.012, 0.0), material=glass_mat),
        bu.plane(f"{name}_View", (w * 2.2, h * 2.2), (0.0, 0.35, 0.0), (math.radians(90), 0, 0), backdrop_mat),
    ]
    for o in parts:
        o.parent = parent
    return parent


def weatherboard_wall(name: str, size, location=(0, 0, 0), colour: str = COLORBOND["surfmist"], material=None) -> bpy.types.Object:
    """Colorbond/weatherboard clad wall panel with horizontal ripple bump."""
    mat = material or bump_material(
        f"Weatherboard_{colour}",
        colour,
        roughness=0.55,
        scale=55.0,
        direction="Z",
        strength=0.55,
        wave=True,
        distance=0.004,
        family="metal_painted",
    )
    return bu.box(name, size, location=location, material=mat)


def corrugated_wall(name: str, size, location=(0, 0, 0), colour: str = COLORBOND["monument"], vertical: bool = True) -> bpy.types.Object:
    mat = bump_material(
        f"Colorbond_{colour}",
        colour,
        roughness=0.42,
        metallic=0.35,
        scale=70.0 if vertical else 55.0,
        direction="X" if vertical else "Z",
        strength=0.75,
        wave=True,
        distance=0.004,
        family="metal_painted",
    )
    return bu.box(name, size, location=location, material=mat)


def colorbond_fence(scene: bpy.types.Scene, *, x0: float = -5.0, x1: float = 5.0, y: float = 2.6, height: float = 1.85, colour: str = COLORBOND["basalt"], name: str = "ColorbondFence", gate: bool = False) -> bpy.types.Object:
    """Corrugated Colorbond boundary fence with capping and posts."""
    width = x1 - x0
    cx = (x0 + x1) / 2.0
    panel_mat = bump_material(
        f"Fence_{colour}",
        colour,
        roughness=0.42,
        metallic=0.3,
        scale=60.0,
        direction="X",
        strength=0.8,
        wave=True,
        distance=0.004,
        family="metal_painted",
    )
    post_mat = M("FencePost", COLORBOND["monument"], roughness=0.45, metallic=0.35)
    cap_mat = M("FenceCap", COLORBOND["monument"], roughness=0.4, metallic=0.35)
    objs = [
        bu.box(f"{name}_Panel", (width, 0.04, height), (cx, y, height / 2), material=panel_mat),
        bu.box(f"{name}_Cap", (width + 0.02, 0.07, 0.035), (cx, y, height + 0.017), material=cap_mat),
        bu.box(f"{name}_RailLow", (width, 0.05, 0.05), (cx, y + 0.045, 0.25), material=post_mat),
    ]
    n_posts = max(2, int(width / 2.4) + 1)
    for i in range(n_posts):
        x = x0 + width * i / (n_posts - 1)
        objs.append(bu.box(f"{name}_Post_{i}", (0.06, 0.06, height + 0.08), (x, y + 0.02, (height + 0.08) / 2), material=post_mat))
    return bu.join(name, objs)


def grass_plane(scene: bpy.types.Scene, size=(12.0, 12.0), location=(0.0, 0.0, 0.0), colour: str = "#6E8C4A", name: str = "Lawn") -> bpy.types.Object:
    mat = bump_material(
        f"Grass_{colour}",
        colour,
        roughness=0.85,
        scale=180.0,
        strength=0.6,
        wave=False,
        noise_detail=4.0,
        distance=0.01,
        family="grass",
    )
    return bu.plane(name, size, location=location, material=mat)


def paving_plane(scene: bpy.types.Scene, size=(6.0, 6.0), location=(0.0, 0.0, 0.0), colour: str = "#B5ADA2", name: str = "Paving", tile: float = 0.5) -> bpy.types.Object:
    if is_pbr_enabled():
        mat = bump_material(
            f"Paving_{colour}",
            colour,
            roughness=0.78,
            metallic=0.0,
            scale=18.0,
            strength=0.25,
            wave=False,
            distance=0.003,
            family="concrete",
        )
        return bu.plane(name, size, location=location, material=mat)
    mat = bpy.data.materials.new(f"Paving_{colour}")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = _linear(colour)
    bsdf.inputs["Roughness"].default_value = 0.78
    coord = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.inputs["Scale"].default_value = 1.0 / tile
    brick.inputs["Mortar Size"].default_value = 0.015
    brick.inputs["Color1"].default_value = _linear(colour)
    brick.inputs["Color2"].default_value = _linear("#A9A196")
    brick.inputs["Mortar"].default_value = _linear("#7A746C")
    nt.links.new(coord.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return bu.plane(name, size, location=location, material=mat)


def timber_deck(scene: bpy.types.Scene, *, size=(3.2, 2.6), location=(0.0, 0.0, 0.0), colour: str = TIMBER["merbau"], plank_width: float = 0.09, gap: float = 0.007, name: str = "TimberDeck", direction: str = "x") -> bpy.types.Object:
    """Decking boards running along ``direction`` with visible gaps."""
    w, d = size
    planks = []
    span, step, count = (w, plank_width + gap, max(1, int(d / (plank_width + gap)))) if direction == "y" else (d, plank_width + gap, max(1, int(w / (plank_width + gap))))
    mat = bump_material(f"Deck_{colour}", colour, roughness=0.55, scale=9.0, direction="X", strength=0.25, distortion=2.2, noise_detail=4.0, distance=0.002, family="wood")
    for i in range(count):
        offset = -span / 2.0 + plank_width / 2.0 + i * step
        if direction == "y":
            loc = (location[0] + i * step + plank_width / 2.0 - w / 2.0, location[1] + d / 2.0, location[2] - 0.02)
            planks.append(bu.box(f"{name}_Plank_{i}", (plank_width, d, 0.04), loc, material=mat, bevel=0.002))
        else:
            loc = (location[0], location[1] + i * step + plank_width / 2.0 - d / 2.0, location[2] - 0.02)
            planks.append(bu.box(f"{name}_Plank_{i}", (w, plank_width, 0.04), loc, material=mat, bevel=0.002))
    return bu.join(name, planks)


# ---------------------------------------------------------------------------
# Props
# ---------------------------------------------------------------------------


def mug(location, rotation=(0.0, 0.0, 0.0), colour: str = "#D9E2E8", name: str = "Mug") -> bpy.types.Object:
    mat = M(f"Mug_{colour}", colour, roughness=0.25, coat=0.4)
    body = bu.cylinder(f"{name}_Body", 0.041, 0.095, location=(0, 0, 0.0475), material=mat, segments=28, bevel=0.004)
    coffee = bu.cylinder(f"{name}_Coffee", 0.036, 0.004, location=(0, 0, 0.086), material=M("Coffee", "#2A160C", roughness=0.15), segments=24)
    handle = bu.torus(f"{name}_Handle", 0.028, 0.007, location=(0.046, 0, 0.05), rotation=(math.radians(90), 0, 0), material=mat, major_segments=20, minor_segments=8)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.02)
    for o in (body, coffee, handle):
        o.parent = parent
    return parent


def plant_pot(location=(0, 0, 0), scale: float = 1.0, pot_colour: str = "#C97B5A", name: str = "PlantPot", seed: int = 1) -> bpy.types.Object:
    r = bu.rng(seed)
    pot_mat = M(f"Pot_{pot_colour}", pot_colour, roughness=0.75)
    leaf_mat = M("LeafGreen", "#4E7A3E", roughness=0.55)
    stem_mat = M("StemBrown", "#5A4630", roughness=0.8)
    parent = bu.new_empty(name, location=location, size=0.1)
    pot = bu.cylinder(f"{name}_Pot", 0.09 * scale, 0.16 * scale, (0, 0, 0.08 * scale), material=pot_mat, segments=24, radius2=0.115 * scale, bevel=0.004)
    soil = bu.cylinder(f"{name}_Soil", 0.1 * scale, 0.01 * scale, (0, 0, 0.155 * scale), material=M("Soil", "#3A2C20", roughness=0.95), segments=20)
    pot.parent = parent
    soil.parent = parent
    for i in range(7):
        ang = r.uniform(0, 2 * math.pi)
        tilt = r.uniform(0.15, 0.55)
        h = r.uniform(0.18, 0.42) * scale
        base = Vector(((r.uniform(-0.03, 0.03)) * scale, r.uniform(-0.03, 0.03) * scale, 0.15 * scale))
        stem = bu.cylinder(f"{name}_Stem_{i}", 0.005 * scale, h, location=base + Vector((math.sin(ang) * h * 0.35 * math.sin(tilt), math.cos(ang) * h * 0.35 * math.sin(tilt), h / 2)), rotation=(tilt * math.cos(ang), tilt * math.sin(ang), 0), material=stem_mat, segments=8)
        leaf = bu.sphere(f"{name}_Leaf_{i}", 0.075 * scale, location=base + Vector((math.sin(ang) * h * 0.5 * math.sin(tilt), math.cos(ang) * h * 0.5 * math.sin(tilt), h)), material=leaf_mat, segments=16, rings=8, scale=(1.4, 0.35, 0.8))
        leaf.rotation_euler = Euler((tilt * r.uniform(0.4, 1.0), 0.4 * r.uniform(-1, 1), ang), "XYZ")
        for o in (stem, leaf):
            o.parent = parent
    return parent


def eucalypt(location, height: float = 6.5, seed: int = 1, name: str = "Eucalypt", spread: float = 2.2) -> bpy.types.Object:
    """Gum tree: pale crooked trunk, sparse branches and olive canopy clumps."""
    r = bu.rng(seed)
    bark = M("EucalyptBark", "#B9AC98", roughness=0.85, family="bark")
    bark_dark = M("EucalyptBarkDark", "#7D6F5E", roughness=0.9, family="bark")
    leaves = [M(f"EucalyptLeaf_{i}", c, roughness=0.6, family="leaves") for i, c in enumerate(("#6E7F52", "#7F8C5E", "#5A6E48", "#8E9770"))]
    objs: list[bpy.types.Object] = []
    parent = bu.new_empty(name, location=location, size=0.5)
    # Trunk in two leaning segments.
    lean = r.uniform(-0.12, 0.12)
    seg1_h = height * 0.55
    seg1 = bu.cylinder(f"{name}_Trunk1", 0.16, seg1_h, (0, 0, seg1_h / 2), rotation=(0, lean, 0), material=bark, segments=14, radius2=0.11)
    top1 = Vector((math.sin(lean) * seg1_h, 0, math.cos(lean) * seg1_h))
    seg2 = bu.cylinder(f"{name}_Trunk2", 0.11, seg1_h * 0.8, top1 + Vector((0, 0, seg1_h * 0.35)), rotation=(lean * 0.5, -lean * 1.2, 0), material=bark, segments=12, radius2=0.05)
    objs += [seg1, seg2]
    canopy_centre = top1 + Vector((0, 0, seg1_h * 0.75))
    for i in range(9):
        ang = r.uniform(0, 2 * math.pi)
        dist = r.uniform(0.2, spread * 0.85)
        z = r.uniform(-height * 0.12, height * 0.32)
        rad = r.uniform(0.55, 1.15) * (spread / 2.2)
        loc = canopy_centre + Vector((math.cos(ang) * dist, math.sin(ang) * dist, z))
        branch_len = dist * 0.9
        br = bu.cylinder(f"{name}_Branch_{i}", 0.045, branch_len, ((canopy_centre.x + loc.x) / 2, (canopy_centre.y + loc.y) / 2, canopy_centre.z + z * 0.4), rotation=(math.radians(r.uniform(65, 105)), 0, ang), material=bark_dark, segments=8, radius2=0.02)
        clump = bu.sphere(f"{name}_Canopy_{i}", rad, location=loc, material=leaves[i % len(leaves)], segments=16, rings=10, scale=(1.25, 1.15, 0.62))
        clump.rotation_euler = Euler((r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3), r.uniform(0, 6.28)), "XYZ")
        objs += [br, clump]
    for o in objs:
        o.parent = parent
    return parent


def hills_hoist(location=(0.0, 0.0, 0.0), name: str = "HillsHoist", scale: float = 1.0, seed: int = 3) -> bpy.types.Object:
    """Rotary clothesline: galvanised post, four arms, wire lines and washing."""
    r = bu.rng(seed)
    galv = M("Galvanised", "#B4B8BA", roughness=0.35, metallic=0.85)
    line_mat = M("ClothesLine", "#D8D4C8", roughness=0.6)
    parent = bu.new_empty(name, location=location, size=0.5)
    objs = [
        bu.cylinder(f"{name}_Post", 0.045, 1.95 + 0.9, (0, 0, (1.95 + 0.9) / 2), material=galv, segments=16),
        bu.cylinder(f"{name}_TopCap", 0.06, 0.05, (0, 0, 1.95 + 0.9), material=galv, segments=16),
    ]
    arm_z = 1.85
    arm_len = 1.35
    for i in range(4):
        a = math.radians(90 * i)
        cx, cy = math.cos(a) * arm_len / 2, math.sin(a) * arm_len / 2
        objs.append(bu.box(f"{name}_Arm_{i}", (arm_len, 0.025, 0.025), (cx, cy, arm_z), (0, 0, a), galv))
        for k, z in enumerate((arm_z, arm_z - 0.22)):
            line_len = arm_len * 1.5
            objs.append(bu.cylinder(f"{name}_Line_{i}_{k}", 0.004, line_len, (0, 0, z), (0, math.radians(90), a), line_mat, segments=6))
    # A few hanging items (summer washing: t-shirts, tea towels).
    cloth_cols = ["#E8E2D4", "#C7DCE8", "#E9C46A", "#D98C7A", "#7FA88C"]
    for i in range(5):
        a = math.radians(r.uniform(0, 360))
        rad = r.uniform(0.35, 1.0) * arm_len
        x, y = math.cos(a) * rad, math.sin(a) * rad
        w, h = r.uniform(0.32, 0.48), r.uniform(0.4, 0.62)
        cloth = bu.box(f"{name}_Cloth_{i}", (w, 0.008, h), (x, y, arm_z - 0.22 - h / 2), (0, r.uniform(-0.08, 0.08), a + math.pi / 2), M(f"Cloth_{i}", cloth_cols[i % len(cloth_cols)], roughness=0.85, sheen=0.4, family="fabric"))
        objs.append(cloth)
    for o in objs:
        o.parent = parent
    return parent


def monitor(location=(0.0, 0.2, 0.95), rotation=(0.0, 0.0, 0.0), width: float = 0.62, name: str = "Monitor", screen_colour: str = "#3E6C8E", screen_strength: float = 1.6, on_stand: bool = True, stand_height: float = 0.14) -> bpy.types.Object:
    """Flat monitor with emissive screen; faces -Y by default."""
    bezel = M("MonitorBezel", "#1B1D20", roughness=0.4)
    h = width * 0.58
    screen_mat = E(f"Screen_{screen_colour}", screen_colour, screen_strength)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.1)
    parts = [
        bu.box(f"{name}_Body", (width, 0.025, h), (0, 0, h / 2 + stand_height), material=bezel, bevel=0.006),
        bu.box(f"{name}_Screen", (width - 0.03, 0.003, h - 0.03), (0, -0.014, h / 2 + stand_height), material=screen_mat),
    ]
    if on_stand:
        parts.append(bu.box(f"{name}_Neck", (0.06, 0.03, stand_height), (0, 0.03, stand_height / 2), material=bezel, bevel=0.006))
        parts.append(bu.box(f"{name}_Foot", (0.24, 0.17, 0.012), (0, 0.02, 0.006), material=bezel, bevel=0.005))
    # A few UI "windows" on screen for depth.
    for i, (w, hh, col) in enumerate(((width * 0.45, h * 0.55, "#2C4E6B"), (width * 0.32, h * 0.3, "#6C8FA8"), (width * 0.28, h * 0.14, "#D9E6F0"))):
        parts.append(bu.box(f"{name}_UI_{i}", (w, 0.002, hh), (-width / 2 + 0.04 + w / 2 + (width * 0.48 if i == 0 else 0.02), -0.016, h / 2 + stand_height + (h * 0.08 if i == 0 else (h * 0.18 if i == 1 else -0.12))), material=E(f"ScreenUI_{col}", col, 2.2)))
    for o in parts:
        o.parent = parent
    return parent


def keyboard(location=(0.0, -0.08, 0.0), rotation=(0.0, 0.0, 0.0), width: float = 0.44, name: str = "Keyboard", colour: str = "#22252A") -> bpy.types.Object:
    body = M(f"KeyboardBody_{colour}", colour, roughness=0.55)
    key_mat = M("KeyCap", "#3A3E44", roughness=0.5)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.05)
    parts = [bu.box(f"{name}_Body", (width, 0.14, 0.016), (0, 0, 0.008), material=body, bevel=0.004)]
    rows, cols = 5, 14
    for rr in range(rows):
        for cc in range(cols):
            parts.append(bu.box(f"{name}_Key_{rr}_{cc}", (width / cols * 0.78, 0.019, 0.006), (-width / 2 + (cc + 0.5) * width / cols, -0.05 + (rr + 0.5) * 0.021, 0.019), material=key_mat, bevel=0.0015))
    for o in parts:
        o.parent = parent
    return parent


def mouse(location=(0.35, -0.05, 0.0), rotation=(0.0, 0.0, 0.0), name: str = "Mouse") -> bpy.types.Object:
    mat = M("MouseShell", "#2A2D31", roughness=0.4)
    obj = bu.sphere(name, 0.032, location=(location[0], location[1], 0.018), material=mat, segments=20, rings=10, scale=(0.9, 1.5, 0.6))
    obj.rotation_euler = Euler(rotation, "XYZ")
    return obj


def filament_spool(location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), colour: str = "#D9782D", name: str = "FilamentSpool", scale: float = 1.0, lying: bool = True) -> bpy.types.Object:
    """200 mm filament spool with flange discs and wound filament."""
    flange_mat = M("SpoolFlange", "#1F2124", roughness=0.5)
    fil_mat = M(f"SpoolFilament_{colour}", colour, roughness=0.42, coat=0.15)
    core_mat = M("SpoolCore", "#B9A98C", roughness=0.7)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.1)
    if lying:
        rot = (0.0, 0.0, 0.0)
        parts = [
            bu.cylinder(f"{name}_FlangeA", 0.1 * scale, 0.006 * scale, (0, 0, 0.003 * scale), material=flange_mat, segments=32, bevel=0.001),
            bu.cylinder(f"{name}_FlangeB", 0.1 * scale, 0.006 * scale, (0, 0, 0.068 * scale), material=flange_mat, segments=32, bevel=0.001),
            bu.cylinder(f"{name}_Filament", 0.088 * scale, 0.056 * scale, (0, 0, 0.036 * scale), material=fil_mat, segments=32),
            bu.cylinder(f"{name}_Core", 0.055 * scale, 0.06 * scale, (0, 0, 0.036 * scale), material=core_mat, segments=24),
            bu.cylinder(f"{name}_HubA", 0.022 * scale, 0.012 * scale, (0, 0, 0.006 * scale), material=flange_mat, segments=16),
            bu.cylinder(f"{name}_HubB", 0.022 * scale, 0.012 * scale, (0, 0, 0.07 * scale), material=flange_mat, segments=16),
        ]
    else:
        parts = [
            bu.cylinder(f"{name}_FlangeA", 0.1 * scale, 0.006 * scale, (0, 0.003 * scale, 0), (math.radians(90), 0, 0), flange_mat, segments=32, bevel=0.001),
            bu.cylinder(f"{name}_FlangeB", 0.1 * scale, 0.006 * scale, (0, 0.068 * scale, 0), (math.radians(90), 0, 0), flange_mat, segments=32, bevel=0.001),
            bu.cylinder(f"{name}_Filament", 0.088 * scale, 0.056 * scale, (0, 0.036 * scale, 0), (math.radians(90), 0, 0), fil_mat, segments=32),
            bu.cylinder(f"{name}_Core", 0.055 * scale, 0.06 * scale, (0, 0.036 * scale, 0), (math.radians(90), 0, 0), core_mat, segments=24),
        ]
    for o in parts:
        o.parent = parent
    return parent


def toolbox(location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), colour: str = "#B94A32", name: str = "Toolbox") -> bpy.types.Object:
    body = M(f"Toolbox_{colour}", colour, roughness=0.45, metallic=0.2)
    trim = M("ToolboxTrim", "#D8D4C8", roughness=0.4, metallic=0.5)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.1)
    parts = [
        bu.box(f"{name}_Body", (0.46, 0.22, 0.24), (0, 0, 0.12), material=body, bevel=0.015),
        bu.box(f"{name}_Lid", (0.47, 0.23, 0.05), (0, 0, 0.255), material=body, bevel=0.012),
        bu.box(f"{name}_LatchL", (0.03, 0.015, 0.07), (-0.13, -0.115, 0.22), material=trim, bevel=0.004),
        bu.box(f"{name}_LatchR", (0.03, 0.015, 0.07), (0.13, -0.115, 0.22), material=trim, bevel=0.004),
        bu.cylinder(f"{name}_Handle", 0.015, 0.2, (0, 0, 0.315), (0, math.radians(90), 0), trim, segments=14),
    ]
    for o in parts:
        o.parent = parent
    return parent


def car_4wd(location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), colour: str = AUSSIE_CAR["white"], name: str = "Car4WD", length: float = 4.9, width: float = 1.9, height: float = 1.85, bullbar: bool = True, tray: str = "wagon") -> bpy.types.Object:
    """Generic Australian 4WD (wagon or ute) silhouette with right-hand-drive cues."""
    paint = M(f"CarPaint_{colour}", colour, roughness=0.22, metallic=0.35, coat=0.8)
    glass = M("CarGlass", "#1E2A32", roughness=0.06, metallic=0.1, coat=1.0)
    trim = M("CarTrim", "#1B1D1F", roughness=0.6)
    rubber = M("Tyre", "#151617", roughness=0.85)
    rim = M("AlloyRim", "#9DA2A6", roughness=0.3, metallic=0.8)
    headlight = E("Headlight", "#FFF3D6", 1.2)
    taillight = E("Taillight", "#E23A2E", 1.5)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.3)
    body_len = length * (0.84 if tray == "ute" else 1.0)
    parts = [
        bu.box(f"{name}_Lower", (body_len, width, height * 0.34), (0, 0, height * 0.42), material=paint, bevel=0.05),
        bu.box(f"{name}_Band", (length, width, 0.06), (0, 0, height * 0.2), material=trim, bevel=0.02),
    ]
    if tray == "ute":
        cab_len = length * 0.48
        parts.append(bu.box(f"{name}_Cab", (cab_len, width * 0.92, height * 0.42), (-length * 0.16, 0, height * 0.74), material=paint, bevel=0.05))
        parts.append(bu.box(f"{name}_SideGlass", (cab_len * 0.72, width * 0.94, height * 0.22), (-length * 0.16, 0, height * 0.79), material=glass, bevel=0.02))
        parts.append(bu.box(f"{name}_Tray", (length * 0.36, width, height * 0.3), (length * 0.29, 0, height * 0.62), material=trim, bevel=0.02))
        parts.append(bu.box(f"{name}_TrayBack", (0.06, width, height * 0.34), (length * 0.46, 0, height * 0.65), material=paint, bevel=0.02))
    else:
        parts.append(bu.box(f"{name}_Cabin", (length * 0.64, width * 0.9, height * 0.42), (-length * 0.08, 0, height * 0.74), material=paint, bevel=0.06))
        parts.append(bu.box(f"{name}_SideGlass", (length * 0.56, width * 0.92, height * 0.24), (-length * 0.08, 0, height * 0.79), material=glass, bevel=0.02))
    # Windscreen / rear glass
    parts.append(bu.box(f"{name}_Windscreen", (0.04, width * 0.84, height * 0.28), (length * 0.24 - length * 0.5, 0, height * 0.74), (0, math.radians(24), 0), glass, bevel=0.01))
    # Wheels
    wheel_r = 0.39
    axle_x = (length * 0.31, -length * 0.31)
    for ax in axle_x:
        for side in (-1, 1):
            parts.append(bu.cylinder(f"{name}_Wheel_{ax:.2f}_{side}", wheel_r, 0.26, (ax, side * (width / 2 - 0.09), wheel_r), (math.radians(90), 0, 0), rubber, segments=28, bevel=0.04))
            parts.append(bu.cylinder(f"{name}_Rim_{ax:.2f}_{side}", wheel_r * 0.58, 0.27, (ax, side * (width / 2 - 0.085), wheel_r), (math.radians(90), 0, 0), rim, segments=24, bevel=0.02))
            parts.append(bu.box(f"{name}_Arch_{ax:.2f}_{side}", (wheel_r * 2.5, 0.08, 0.09), (ax, side * (width / 2 - 0.02), wheel_r + wheel_r * 0.85), material=trim, bevel=0.02))
    # Lights
    for side in (-1, 1):
        parts.append(bu.box(f"{name}_Headlight_{side}", (0.02, 0.28, 0.16), (length * 0.5 - 0.02 if tray == "wagon" else body_len / 2, side * width * 0.34, height * 0.48), material=headlight, bevel=0.01))
        parts.append(bu.box(f"{name}_Taillight_{side}", (0.02, 0.16, 0.32), (-length * 0.5 + 0.01, side * width * 0.4, height * 0.52), material=taillight, bevel=0.01))
    if bullbar:
        parts.append(bu.box(f"{name}_Bullbar", (0.12, width * 0.82, 0.34), (length * 0.5 + 0.04, 0, height * 0.38), material=trim, bevel=0.03))
        parts.append(bu.box(f"{name}_BullbarRail", (0.06, width * 0.6, 0.3), (length * 0.5 + 0.08, 0, height * 0.58), material=trim, bevel=0.02))
    # Snorkel and roof rack for the 4WD look
    parts.append(bu.box(f"{name}_Snorkel", (0.07, 0.07, height * 0.62), (length * 0.13, width * 0.46, height * 0.76), (0, 0, 0), trim, bevel=0.02))
    parts.append(bu.box(f"{name}_RoofRack", (length * 0.5, width * 0.72, 0.045), (-length * 0.06, 0, height * 0.97), material=trim, bevel=0.01))
    for o in parts:
        o.parent = parent
    return parent


def bbq(location=(0, 0, 0), rotation=(0.0, 0.0, 0.0), name: str = "BBQ") -> bpy.types.Object:
    """Australian hooded gas BBQ on a cabinet trolley."""
    steel = M("BBQSteel", "#9EA3A7", roughness=0.28, metallic=0.9)
    black = M("BBQBlack", "#1D1F22", roughness=0.45, metallic=0.3)
    knob = M("BBQKnob", "#D8D4CC", roughness=0.4)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.2)
    parts = [
        bu.box(f"{name}_Cabinet", (1.35, 0.56, 0.72), (0, 0, 0.42), material=black, bevel=0.02),
        bu.box(f"{name}_Lid", (1.25, 0.52, 0.26), (0, 0, 0.97), material=steel, bevel=0.08),
        bu.box(f"{name}_LidHandle", (0.9, 0.03, 0.03), (0, -0.28, 1.03), material=steel, bevel=0.01),
        bu.box(f"{name}_Hotplate", (1.2, 0.46, 0.03), (0, -0.03, 0.86), material=black, bevel=0.01),
        bu.cylinder(f"{name}_SideBurner", 0.16, 0.04, (0.82, 0, 0.8), material=steel, segments=24),
    ]
    for i in range(4):
        parts.append(bu.cylinder(f"{name}_Knob_{i}", 0.028, 0.03, (-0.4 + i * 0.27, -0.29, 0.66), (math.radians(90), 0, 0), knob, segments=16))
    for sx in (-0.55, 0.55):
        for sy in (-0.22, 0.22):
            parts.append(bu.cylinder(f"{name}_Leg_{sx}_{sy}", 0.03, 0.06, (sx, sy, 0.03), material=black, segments=12))
            parts.append(bu.cylinder(f"{name}_Wheel_{sx}_{sy}", 0.055, 0.04, (sx, sy, 0.055), (math.radians(90), 0, 0), M("Tyre", "#151617", roughness=0.85), segments=18))
    for o in parts:
        o.parent = parent
    return parent


def esky(location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), colour: str = "#2F7DB5", name: str = "Esky") -> bpy.types.Object:
    """Australian 'esky' cooler box."""
    body = M(f"Esky_{colour}", colour, roughness=0.4)
    trim = M("EskyTrim", "#EDEBE4", roughness=0.45)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.1)
    parts = [
        bu.box(f"{name}_Body", (0.62, 0.38, 0.34), (0, 0, 0.19), material=body, bevel=0.04),
        bu.box(f"{name}_Lid", (0.64, 0.40, 0.08), (0, 0, 0.40), material=trim, bevel=0.03),
        bu.box(f"{name}_Handle", (0.36, 0.04, 0.04), (0, 0, 0.47), material=trim, bevel=0.015),
        bu.box(f"{name}_Latch", (0.08, 0.03, 0.1), (0, -0.195, 0.32), material=trim, bevel=0.01),
    ]
    for o in parts:
        o.parent = parent
    return parent


def beach_towel(location=(0, 0, 0), rotation=(0.0, 0.0, 0.0), colour_a: str = "#2A9D8F", colour_b: str = "#F2E8CF", name: str = "Towel") -> bpy.types.Object:
    mat_a = M(f"TowelA_{colour_a}", colour_a, roughness=0.9, sheen=0.4)
    mat_b = M(f"TowelB_{colour_b}", colour_b, roughness=0.9, sheen=0.4)
    objs = []
    for i in range(8):
        objs.append(bu.box(f"{name}_Stripe_{i}", (0.78, 0.13, 0.016), (0, 0, 0.008 + i * 0.002), material=mat_a if i % 2 == 0 else mat_b, bevel=0.008))
    towel = bu.join(name, objs)
    towel.location = location
    towel.rotation_euler = Euler(rotation, "XYZ")
    return towel


def beach_umbrella(location=(0, 0, 0), rotation=(0.0, 0.0, 0.0), name: str = "Umbrella", colour: str = "#E76F51") -> bpy.types.Object:
    pole_mat = M("UmbrellaPole", "#D8D8D4", roughness=0.35, metallic=0.6)
    canopy_mat = M(f"UmbrellaCanopy_{colour}", colour, roughness=0.8, sheen=0.3)
    stripe_mat = M("UmbrellaStripe", "#F4F1EA", roughness=0.8, sheen=0.3)
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.3)
    parts = [
        bu.cylinder(f"{name}_Pole", 0.022, 2.2, (0, 0, 1.1), material=pole_mat, segments=14),
        bu.cylinder(f"{name}_Canopy", 1.3, 0.42, (0, 0, 2.15), material=canopy_mat, segments=16, radius2=0.05),
    ]
    for i in range(8):
        a = math.radians(45 * i)
        parts.append(bu.box(f"{name}_Rib_{i}", (1.2, 0.03, 0.02), (math.cos(a) * 0.58, math.sin(a) * 0.58, 2.06), (0, math.radians(-8), a), stripe_mat))
    for o in parts:
        o.parent = parent
    return parent


def pool_water(scene: bpy.types.Scene, *, size=(4.0, 7.0), location=(0.0, 0.0, 0.0), name: str = "PoolWater") -> bpy.types.Object:
    """Swimming pool water surface with ripple bump."""
    mat = bump_material(
        "PoolWater",
        "#2FA4C7",
        roughness=0.08,
        metallic=0.0,
        scale=18.0,
        strength=0.15,
        wave=False,
        noise_detail=3.0,
        distance=0.02,
    )
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Transmission Weight"].default_value = 0.35
    bsdf.inputs["IOR"].default_value = 1.33
    return bu.plane(name, size, location=location, material=mat)


def bench_light(scene: bpy.types.Scene, location=(0.0, 0.2, 2.3), energy: float = 180.0, size: float = 0.8, colour=(1.0, 0.94, 0.85)) -> bpy.types.Object:
    return bu.area_light("KeySoftbox", location=location, target=(0.0, 0.0, 0.9), energy=energy, size=size, color=colour)


def fill_softbox(scene: bpy.types.Scene, location=(-2.2, -1.4, 1.6), energy: float = 60.0, size: float = 1.5, colour=(0.82, 0.9, 1.0)) -> bpy.types.Object:
    return bu.area_light("FillSoftbox", location=location, target=(0.0, 0.0, 0.8), energy=energy, size=size, color=colour)


def rim_light(scene: bpy.types.Scene, location=(1.6, 2.0, 1.8), energy: float = 120.0, size: float = 0.6, colour=(1.0, 0.96, 0.9)) -> bpy.types.Object:
    return bu.area_light("RimLight", location=location, target=(0.0, 0.0, 0.9), energy=energy, size=size, color=colour)


def warm_lamp(scene: bpy.types.Scene, location=(0.0, 0.0, 0.0), energy: float = 25.0, colour=(1.0, 0.72, 0.42), radius: float = 0.06, name: str = "WarmLamp") -> bpy.types.Object:
    return bu.point_light(name, location=location, energy=energy, color=colour, radius=radius)


# ---------------------------------------------------------------------------
# Scene metadata helper
# ---------------------------------------------------------------------------


def scene_meta(
    *,
    slot=(0.0, 0.0, 0.0),
    rotation=(0.0, 0.0, 0.0),
    placement: str = "floor",
    wall=None,
    camera: dict | None = None,
    exposure: float = 0.0,
    description: str = "",
    **extra,
) -> dict:
    """Build the metadata dict scene modules return from ``build()``.

    placement:
      "floor"  - model bottom rests on slot z, centred on slot x/y
      "centre" - model is centred on the slot (floating)
      "wall"   - model back face rests on slot y wall plane (auto-selected for
                 parts whose manifest entry declares ``mount: wall``)
    wall: optional (x, y, z) anchor used instead of ``slot`` when the part is
          wall-mounted.
    """
    meta = {
        "slot_location": tuple(float(v) for v in slot),
        "slot_rotation": tuple(float(v) for v in rotation),
        "placement": placement,
        "camera": dict(camera) if camera else camera_cfg(),
        "exposure": float(exposure),
        "description": description,
    }
    if wall is not None:
        meta["wall_location"] = tuple(float(v) for v in wall)
    meta.update(extra)
    return meta
