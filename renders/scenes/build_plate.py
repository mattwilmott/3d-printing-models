"""Printer-style render on a textured PEI build plate with purge line and skirt."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _pei_material():
    from renders.materials.filament import make_filament_material

    mat = bpy.data.materials.new("PEI_Plate")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = P._linear("#3A3428")
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Metallic"].default_value = 0.25
    coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 420.0
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.7
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = P._linear("#2C271D")
    ramp.color_ramp.elements[1].position = 0.68
    ramp.color_ramp.elements[1].color = P._linear("#6B6046")
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.0006
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    bu.world_with_gradient(scene, top=(0.015, 0.017, 0.02, 1.0), bottom=(0.09, 0.1, 0.11, 1.0), strength=1.0)

    # Heavy build plate (Bambu-style 256 mm textured PEI with ears and markings).
    plate_mat = _pei_material()
    plate = bu.box("BuildPlate", (0.256, 0.256, 0.004), location=(0.0, 0.0, -0.002), material=plate_mat, bevel=0.002)
    ear_mat = P.M("PlateEar", "#2A251C", roughness=0.6, metallic=0.25)
    for sx in (-1, 1):
        bu.box(f"PlateEar_{sx}", (0.02, 0.09, 0.004), location=(sx * 0.128, 0.0, -0.002), material=ear_mat, bevel=0.002)
    # Printed calibration marks on the front edge.
    mark_mat = P.M("PlateMark", "#D8D2C2", roughness=0.6)
    for i in range(6):
        bu.box(f"PlateMark_{i}", (0.012, 0.004, 0.0006), location=(-0.075 + i * 0.03, -0.124, 0.0004), material=mark_mat)
    bu.text_object("PlateLabel", "PEI  TEXTURED  PLATE", size=0.008, location=(0.0, 0.122, 0.0006), rotation=(0, 0, 0), material=mark_mat, extrude=0.0002)

    # Under-plate printer bed frame so the plate does not float in a void.
    frame_mat = P.M("BedFrame", "#1C1E21", roughness=0.5, metallic=0.35)
    bu.box("BedFrame", (0.30, 0.30, 0.03), location=(0.0, 0.0, -0.02), material=frame_mat, bevel=0.006)

    # Purge line: filament extruded along the front-left edge of the plate.
    filament_colour = params.get("colour", "#D9D4C7")
    from renders.materials.filament import make_filament_material

    purge_mat = make_filament_material("PurgeFilament", params.get("material", "petg"), filament_colour, bump_scale=0.5)
    purge_pts = []
    x, y = -0.112, -0.108
    while x < 0.02:
        purge_pts.append((x, y))
        x += 0.004
        y += 0.0012 if int((x + 0.112) / 0.004) % 2 == 0 else -0.0012
    for i in range(len(purge_pts) - 1):
        (x0, y0), (x1, y1) = purge_pts[i], purge_pts[i + 1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        length = math.hypot(x1 - x0, y1 - y0)
        ang = math.atan2(y1 - y0, x1 - x0)
        bu.cylinder(f"PurgeLine_{i}", 0.0009, length, location=(mx, my, 0.00085), rotation=(0, math.radians(90), ang), material=purge_mat, segments=8)

    # Skirt around the model (square-ish loop offset from the centre).
    skirt_r = 0.058
    corners = [(-skirt_r, -skirt_r), (skirt_r, -skirt_r), (skirt_r, skirt_r), (-skirt_r, skirt_r)]
    for i in range(4):
        (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        length = math.hypot(x1 - x0, y1 - y0)
        ang = math.atan2(y1 - y0, x1 - x0)
        for k in range(2):
            bu.cylinder(f"Skirt_{i}_{k}", 0.0006, length, location=(mx, my, 0.0006), rotation=(0, math.radians(90), ang), material=purge_mat, segments=8)
        # Corner cylinders to join the loop.
        bu.cylinder(f"SkirtCorner_{i}", 0.0010, 0.0012, location=(x0, y0, 0.0006), material=purge_mat, segments=10)

    # Lighting: printer LED strip from above-front, cool ambient.
    bu.area_light("PlateLight", location=(0.0, -0.18, 0.42), target=(0.0, 0.0, 0.0), energy=22.0, size=0.42, size_y=0.1, color=(0.93, 0.97, 1.0))
    bu.area_light("PlateFill", location=(-0.35, 0.18, 0.22), target=(0.0, 0.0, 0.02), energy=7.0, size=0.3, color=(0.9, 0.94, 1.0))
    bu.area_light("PlateRim", location=(0.3, 0.32, 0.14), target=(0.0, 0.0, 0.03), energy=6.0, size=0.2, color=(1.0, 0.9, 0.8))

    return scene_meta(
        slot=(0.0, 0.0, 0.0005),
        placement="floor",
        camera=P.camera_cfg(lens=68.0, margin=1.35, angles={"top": (24.0, 64.0), "three_quarter": (36.0, 28.0)}),
        exposure=-0.2,
        description="Model on a textured PEI build plate with purge line and skirt",
    )
