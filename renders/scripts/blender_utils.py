"""Blender-side helpers: scene setup, primitive builders, lighting and materials.

Imported only inside Blender (requires bpy/bmesh/mathutils).
"""

from __future__ import annotations

import math
import random
from typing import Iterable, Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Scene lifecycle
# ---------------------------------------------------------------------------


def reset_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    if scene is None:
        scene = bpy.data.scenes[0]
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def collection(scene: bpy.types.Scene, name: str) -> bpy.types.Collection:
    for coll in scene.collection.children:
        if coll.name == name:
            return coll
    coll = bpy.data.collections.new(name)
    scene.collection.children.link(coll)
    return coll


def link(obj: bpy.types.Object, coll: bpy.types.Collection | None = None) -> bpy.types.Object:
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def new_empty(name: str, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), parent=None, size: float = 0.05) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = size
    obj.location = location
    obj.rotation_euler = Euler(rotation, "XYZ")
    if parent is not None:
        obj.parent = parent
    link(obj)
    return obj


# ---------------------------------------------------------------------------
# Mesh / primitive builders
# ---------------------------------------------------------------------------


def _mesh_object(name: str, bm: bmesh.types.BMesh, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, smooth: bool = False, coll=None) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = Euler(rotation, "XYZ")
    if material is not None:
        if isinstance(material, (list, tuple)):
            for mat in material:
                mesh.materials.append(mat)
        else:
            mesh.materials.append(material)
    link(obj, coll)
    return obj


def box(name: str, size: Sequence[float], location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, bevel: float = 0.0, bevel_segments: int = 2, coll=None) -> bpy.types.Object:
    """Axis-aligned box centred on its origin; ``size`` is full extents (x, y, z)."""
    sx, sy, sz = (float(v) for v in size)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(sx, sy, sz) * 0.45), segments=bevel_segments, affect="EDGES")
    return _mesh_object(name, bm, location, rotation, material, smooth=bevel > 0.0, coll=coll)


def plane(name: str, size: Sequence[float], location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, subdiv: int = 1, coll=None) -> bpy.types.Object:
    sx, sy = (float(v) for v in size)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=subdiv, y_segments=subdiv, size=0.5)
    bmesh.ops.scale(bm, vec=(sx, sy, 1.0), verts=bm.verts)
    return _mesh_object(name, bm, location, rotation, material, smooth=False, coll=coll)


def cylinder(name: str, radius: float, depth: float, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, segments: int = 32, radius2: float | None = None, cap_ends: bool = True, bevel: float = 0.0, coll=None) -> bpy.types.Object:
    """Cylinder/cone aligned to local Z, centred on origin."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=float(radius),
        radius2=float(radius if radius2 is None else radius2),
        depth=float(depth),
    )
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    return _mesh_object(name, bm, location, rotation, material, smooth=True, coll=coll)


def sphere(name: str, radius: float, location=(0.0, 0.0, 0.0), material=None, segments: int = 24, rings: int = 12, scale=(1.0, 1.0, 1.0), coll=None) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=float(radius))
    if tuple(scale) != (1.0, 1.0, 1.0):
        bmesh.ops.scale(bm, vec=tuple(scale), verts=bm.verts)
    return _mesh_object(name, bm, location, material=material, smooth=True, coll=coll)


def torus(name: str, major_radius: float, minor_radius: float, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, major_segments: int = 32, minor_segments: int = 12, coll=None) -> bpy.types.Object:
    bm = bmesh.new()
    for i in range(major_segments):
        a0 = 2 * math.pi * i / major_segments
        a1 = 2 * math.pi * (i + 1) / major_segments
        for j in range(minor_segments):
            b0 = 2 * math.pi * j / minor_segments
            b1 = 2 * math.pi * (j + 1) / minor_segments

            def pt(a, b):
                rr = major_radius + minor_radius * math.cos(b)
                return (rr * math.cos(a), rr * math.sin(a), minor_radius * math.sin(b))

            vs = [bm.verts.new(pt(a, b)) for a in (a0, a1) for b in (b0, b1)]
            try:
                bm.faces.new((vs[0], vs[1], vs[3], vs[2]))
            except ValueError:
                pass
    bm.normal_update()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return _mesh_object(name, bm, location, rotation, material, smooth=True, coll=coll)


def extrude_profile(name: str, points: Sequence[tuple[float, float]], depth: float, axis: str = "y", location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, coll=None) -> bpy.types.Object:
    """Extrude a closed 2D profile (points in the plane perpendicular to ``axis``)."""
    bm = bmesh.new()
    half = depth / 2.0
    if axis == "y":
        verts = [bm.verts.new((p[0], -half, p[1])) for p in points]
        verts2 = [bm.verts.new((p[0], half, p[1])) for p in points]
    elif axis == "x":
        verts = [bm.verts.new((-half, p[0], p[1])) for p in points]
        verts2 = [bm.verts.new((half, p[0], p[1])) for p in points]
    else:
        verts = [bm.verts.new((p[0], p[1], -half)) for p in points]
        verts2 = [bm.verts.new((p[0], p[1], half)) for p in points]
    n = len(points)
    try:
        bm.faces.new(verts)
        bm.faces.new(list(reversed(verts2)))
    except ValueError:
        pass
    for i in range(n):
        j = (i + 1) % n
        try:
            bm.faces.new((verts[i], verts[j], verts2[j], verts2[i]))
        except ValueError:
            pass
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _mesh_object(name, bm, location, rotation, material, smooth=False, coll=coll)


def join(name: str, objects: Iterable[bpy.types.Object], parent: bpy.types.Object | None = None) -> bpy.types.Object:
    """Join mesh objects into one (keeps per-material slots)."""
    objs = [o for o in objects if o is not None]
    if not objs:
        raise ValueError("join() requires at least one object")
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    result = bpy.context.view_layer.objects.active
    result.name = name
    if parent is not None:
        result.parent = parent
    return result


def set_origin_bottom_center(obj: bpy.types.Object) -> None:
    """Move the object origin to the bottom-centre of its bounding box."""
    bpy.context.view_layer.update()
    mat = obj.matrix_world
    coords = [mat @ Vector(c) for c in obj.bound_box]
    lo_x = min(c.x for c in coords)
    hi_x = max(c.x for c in coords)
    lo_y = min(c.y for c in coords)
    hi_y = max(c.y for c in coords)
    lo_z = min(c.z for c in coords)
    center = Vector(((lo_x + hi_x) / 2.0, (lo_y + hi_y) / 2.0, lo_z))
    delta = center - obj.location
    obj.data.transform(Matrix.Translation(obj.matrix_world.inverted() @ -delta))
    obj.location = center


# ---------------------------------------------------------------------------
# World, lights, cameras
# ---------------------------------------------------------------------------


def world_with_sky(scene: bpy.types.Scene, sun_elevation_deg: float, sun_rotation_deg: float, strength: float = 1.0, sun_intensity: float = 0.25, air_density: float = 1.0, aerosol_density: float = 1.0, ozone_density: float = 1.0, sea_level: bool = True, sun_disc: bool = False) -> bpy.types.World:
    """Procedural sky world. Southern Hemisphere convention: sun in the north."""
    world = bpy.data.worlds.new("SkyWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation = math.radians(sun_elevation_deg)
    sky.sun_rotation = math.radians(sun_rotation_deg)
    sky.altitude = 0.05 if sea_level else 0.3
    sky.air_density = air_density
    sky.aerosol_density = aerosol_density
    sky.ozone_density = ozone_density
    sky.sun_disc = sun_disc
    sky.sun_size = math.radians(0.545)
    sky.sun_intensity = sun_intensity
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


def world_with_colour(scene: bpy.types.Scene, colour=(0.05, 0.05, 0.06, 1.0), strength: float = 1.0) -> bpy.types.World:
    world = bpy.data.worlds.new("ColourWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = colour
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


def world_with_gradient(scene: bpy.types.Scene, top=(0.02, 0.03, 0.05, 1.0), bottom=(0.3, 0.32, 0.35, 1.0), strength: float = 1.0) -> bpy.types.World:
    world = bpy.data.worlds.new("GradientWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = bottom
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = top
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


def world_with_hdri(
    scene: bpy.types.Scene,
    name: str = "studio_softbox",
    *,
    strength: float = 1.0,
    rotation_deg: float = 0.0,
    background: tuple | None = None,
    assets_root=None,
):
    """HDRI environment world (final tier).

    ``name`` is a key from ``renders/assets/hdri/manifest.yaml`` (or a direct
    path to an .hdr/.exr). Returns the World, or ``None`` when the HDRI asset
    is unavailable so callers can keep their existing procedural world.
    """
    from pathlib import Path as _Path

    from renders.materials import pbr as _pbr

    if name is None:
        return None
    candidate = _Path(str(name))
    path = None
    if candidate.suffix.lower() in (".hdr", ".exr") and candidate.is_file():
        path = candidate
        resolved_name = candidate.stem
    else:
        try:
            manifest = _pbr.load_hdri_manifest(assets_root)
        except Exception:
            return None
        entry = (manifest.get("hdris") or {}).get(str(name))
        if not entry or not entry.get("exists"):
            return None
        if not _Path(entry["path"]).is_file():
            return None
        path = _Path(entry["path"])
        resolved_name = str(name)

    try:
        image = bpy.data.images.load(str(path), check_existing=True)
    except Exception:
        return None
    try:
        image.colorspace_settings.name = "Linear Rec.709"
    except TypeError:
        try:
            image.colorspace_settings.name = "Linear"
        except TypeError:
            pass

    world = bpy.data.worlds.new(f"HDRIWorld_{resolved_name}")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(strength)
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = image
    env.projection = "EQUIRECTANGULAR"
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(rotation_deg)))
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    if background is not None:
        # Light the scene with the HDRI but keep a flat backdrop for camera rays
        # (e.g. seamless studio sweep / lifelike interior backdrop).
        cam_bg = nt.nodes.new("ShaderNodeBackground")
        cam_bg.inputs["Color"].default_value = tuple(float(c) for c in background)
        cam_bg.inputs["Strength"].default_value = 1.0
        path = nt.nodes.new("ShaderNodeLightPath")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
        nt.links.new(bg.outputs["Background"], mix.inputs[1])
        nt.links.new(cam_bg.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    world["renders_hdri"] = resolved_name
    world["renders_hdri_path"] = str(path)
    return world


def area_light(name: str, location, target=None, energy: float = 100.0, size: float = 2.0, size_y: float | None = None, color=(1.0, 1.0, 1.0), temperature: float | None = None, spread: float | None = None, rotation=None) -> bpy.types.Object:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    if size_y is not None:
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = size_y
    else:
        data.shape = "SQUARE"
        data.size = size
    if temperature is not None and hasattr(data, "use_temperature"):
        data.use_temperature = True
        data.temperature = temperature
    if spread is not None and hasattr(data, "spread"):
        data.spread = spread
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    if target is not None:
        _aim(obj, target)
    elif rotation is not None:
        obj.rotation_euler = Euler(rotation, "XYZ")
    link(obj)
    return obj


def point_light(name: str, location, energy: float = 50.0, color=(1.0, 1.0, 1.0), radius: float = 0.05, temperature: float | None = None) -> bpy.types.Object:
    data = bpy.data.lights.new(name, "POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    if temperature is not None and hasattr(data, "use_temperature"):
        data.use_temperature = True
        data.temperature = temperature
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    link(obj)
    return obj


def spot_light(name: str, location, target=None, energy: float = 100.0, angle_deg: float = 45.0, blend: float = 0.3, color=(1.0, 1.0, 1.0), radius: float = 0.05) -> bpy.types.Object:
    data = bpy.data.lights.new(name, "SPOT")
    data.energy = energy
    data.color = color
    data.spot_size = math.radians(angle_deg)
    data.spot_blend = blend
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    if target is not None:
        _aim(obj, target)
    link(obj)
    return obj


def sun_light(name: str, elevation_deg: float, azimuth_deg: float, energy: float = 3.0, color=(1.0, 0.96, 0.88), angle_deg: float = 1.0) -> bpy.types.Object:
    """Sun lamp; azimuth measured from world north (-Y) clockwise towards +X."""
    data = bpy.data.lights.new(name, "SUN")
    data.energy = energy
    data.color = color
    data.angle = math.radians(angle_deg)
    obj = bpy.data.objects.new(name, data)
    obj.location = (0.0, 0.0, 10.0)
    direction = Vector((
        math.sin(math.radians(azimuth_deg)) * math.cos(math.radians(elevation_deg)),
        -math.cos(math.radians(azimuth_deg)) * math.cos(math.radians(elevation_deg)),
        -math.sin(math.radians(elevation_deg)),
    ))
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link(obj)
    return obj


def _aim(obj: bpy.types.Object, target) -> None:
    direction = Vector(target) - Vector(obj.location)
    if direction.length < 1e-9:
        return
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def camera(name: str = "RenderCamera", lens: float = 50.0, location=(0.0, -1.0, 0.5), target=(0.0, 0.0, 0.0), sensor_width: float = 36.0, ortho: bool = False, ortho_scale: float = 1.0, dof_distance: float | None = None, fstop: float = 2.8) -> bpy.types.Object:
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_width = sensor_width
    data.sensor_fit = "HORIZONTAL"
    data.clip_start = 0.01
    data.clip_end = 500.0
    if ortho:
        data.type = "ORTHO"
        data.ortho_scale = ortho_scale
    if dof_distance is not None:
        data.dof.use_dof = True
        data.dof.focus_distance = dof_distance
        data.dof.aperture_fstop = fstop
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    _aim(obj, target)
    link(obj)
    bpy.context.scene.camera = obj
    return obj


def look_at(obj: bpy.types.Object, target) -> None:
    _aim(obj, target)


def shadow_catcher(obj: bpy.types.Object) -> bpy.types.Object:
    obj.is_shadow_catcher = True
    return obj


# ---------------------------------------------------------------------------
# Render settings
# ---------------------------------------------------------------------------


def configure_render(scene: bpy.types.Scene, width: int, height: int, samples: int, seed: int, transparent: bool = False, view_transform: str = "AgX", look: str = "AgX - Medium High Contrast", exposure: float = 0.0, denoise: bool = True, max_bounces: int = 6, transparent_bounces: int = 8) -> dict:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = bool(denoise)
    if denoise:
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass
    scene.cycles.seed = int(seed) % 2_000_000_000
    scene.cycles.max_bounces = max_bounces
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = transparent_bounces
    scene.cycles.volume_bounces = 0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = bool(transparent)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 30
    scene.render.threads_mode = "AUTO"
    scene.render.use_persistent_data = False

    # Colour management: enable AgX when the patched OCIO config is loaded.
    try:
        scene.view_settings.view_transform = view_transform
    except Exception:
        pass
    if look:
        for candidate in (look, look.replace("AgX - ", ""), "None"):
            try:
                scene.view_settings.look = candidate
                break
            except Exception:
                continue
    scene.view_settings.exposure = float(exposure)
    scene.view_settings.gamma = 1.0

    return {
        "engine": "CYCLES",
        "device": "CPU",
        "resolution": [int(width), int(height)],
        "samples": int(samples),
        "denoise": bool(denoise),
        "seed": scene.cycles.seed,
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
        "exposure": float(exposure),
        "transparent": bool(transparent),
    }


def render_to(scene: bpy.types.Scene, filepath: str) -> None:
    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Random helper (seeded, deterministic)
# ---------------------------------------------------------------------------


def rng(seed: int) -> random.Random:
    return random.Random(seed)


# ---------------------------------------------------------------------------
# Scene-building conveniences shared by the procedural scene modules
# ---------------------------------------------------------------------------


def mesh_bounds(objects: Iterable[bpy.types.Object]) -> tuple[Vector, Vector]:
    """World-space (min, max) corners of the combined bounding boxes."""
    bpy.context.view_layer.update()
    lo = Vector((float("inf"), float("inf"), float("inf")))
    hi = Vector((float("-inf"), float("-inf"), float("-inf")))
    for obj in objects:
        if obj.type != "MESH" or obj.name.startswith("MODEL_SLOT"):
            continue
        mat = obj.matrix_world
        for corner in obj.bound_box:
            p = mat @ Vector(corner)
            lo.x = min(lo.x, p.x)
            lo.y = min(lo.y, p.y)
            lo.z = min(lo.z, p.z)
            hi.x = max(hi.x, p.x)
            hi.y = max(hi.y, p.y)
            hi.z = max(hi.z, p.z)
    return lo, hi


def shade_smooth(obj: bpy.types.Object, angle_deg: float = 35.0) -> bpy.types.Object:
    mesh = obj.data
    if mesh is None:
        return obj
    try:
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.set_sharp_from_angle(angle=math.radians(angle_deg))
    except Exception:
        pass
    return obj


def text_object(name: str, body: str, size: float = 0.05, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), material=None, extrude: float = 0.001) -> bpy.types.Object:
    """3D text label for signage and instrument panels."""
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.size = size
    curve.extrude = extrude
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new(name, curve)
    obj.location = location
    obj.rotation_euler = Euler(rotation, "XYZ")
    if material is not None:
        curve.materials.append(material)
    link(obj)
    return obj


def array_duplicate(obj: bpy.types.Object, count: int, offset, name: str | None = None) -> list[bpy.types.Object]:
    """Duplicate an object ``count`` times, stepping by ``offset`` each time."""
    result = [obj]
    for i in range(1, count):
        dup = obj.copy()
        if obj.data is not None:
            dup.data = obj.data.copy()
        dup.location = Vector(obj.location) + Vector(offset) * i
        dup.name = f"{name or obj.name}_{i}"
        link(dup)
        result.append(dup)
    return result


def pei_plate(scene: bpy.types.Scene, name: str, centre_xy=(0.0, 0.0), size=(0.256, 0.256), material=None) -> bpy.types.Object:
    """A textured PEI print bed plate lying on Z=0, centred on ``centre_xy``."""
    return box(name, (size[0], size[1], 0.002), location=(centre_xy[0], centre_xy[1], -0.001), material=material, bevel=0.0012)
