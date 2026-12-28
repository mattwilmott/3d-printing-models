"""Printer interiors: model on the build plate inside an enclosed FDM printer.

Presets (registry params ``printer``):
  * bambulab_p2s           - enclosed core-XY style printer with AMS/feed tube
  * elegoo_centauri_carbon - enclosed core-XY style printer with side spool
"""

from __future__ import annotations

import math

import bpy

from renders.materials.filament import make_filament_material
from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _pei_material():
    from renders.scenes.build_plate import _pei_material as pei

    return pei()


def _filament(params: dict):
    return make_filament_material("PurgeFilament", params.get("material", "petg"), params.get("colour", "#D9D4C7"), bump_scale=0.5)


def _frame(prefix: str, width: float, depth: float, height: float, shell_colour: str, inner_colour: str):
    """Printer cabinet: outer shell, inner lining, glass top/front view."""

    def mat(name, colour, rough=0.45, metal=0.0, coat=0.0):
        return P.M(name, colour, roughness=rough, metallic=metal, coat=coat)

    outer = mat(f"{prefix}_Outer", shell_colour, rough=0.35, coat=0.25)
    inner = mat(f"{prefix}_Inner", inner_colour, rough=0.55)
    dark = mat(f"{prefix}_DarkTrim", "#181A1C", rough=0.5)

    t = 0.022
    objs = [
        # Back, left, right, top, bottom walls
        bu.box(f"{prefix}_Back", (width, t, height), (0, depth / 2 + t / 2, height / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_Left", (t, depth, height), (-width / 2 - t / 2, 0, height / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_Right", (t, depth, height), (width / 2 + t / 2, 0, height / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_Top", (width + 2 * t, depth + 2 * t, t), (0, 0, height + t / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_Bottom", (width + 2 * t, depth + 2 * t, t), (0, 0, -t / 2), material=outer, bevel=0.004),
        # Inner lining panels
        bu.box(f"{prefix}_BackLiner", (width - 0.004, 0.004, height - 0.02), (0, depth / 2 - 0.004, height / 2), material=inner),
        bu.box(f"{prefix}_LeftLiner", (0.004, depth - 0.01, height - 0.02), (-width / 2 + 0.004, 0, height / 2), material=inner),
        bu.box(f"{prefix}_RightLiner", (0.004, depth - 0.01, height - 0.02), (width / 2 - 0.004, 0, height / 2), material=inner),
        bu.box(f"{prefix}_TopLiner", (width - 0.01, depth - 0.01, 0.004), (0, 0, height - 0.01), material=inner),
    ]
    # Open front frame with side uprights, top header and bottom sill.
    objs += [
        bu.box(f"{prefix}_FrontLeft", (0.045, 0.03, height), (-width / 2 + 0.02, -depth / 2 - 0.01, height / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_FrontRight", (0.045, 0.03, height), (width / 2 - 0.02, -depth / 2 - 0.01, height / 2), material=outer, bevel=0.004),
        bu.box(f"{prefix}_FrontHeader", (width, 0.03, 0.07), (0, -depth / 2 - 0.01, height - 0.035), material=outer, bevel=0.004),
        bu.box(f"{prefix}_FrontSill", (width, 0.035, 0.05), (0, -depth / 2 - 0.01, 0.025), material=outer, bevel=0.004),
        # Glass door hinged open, swung to the left of the chamber.
        bu.box(f"{prefix}_DoorHinge", (0.03, 0.03, height - 0.1), (-width / 2 - 0.04, -depth / 2 - 0.03, height / 2), material=dark, bevel=0.004),
    ]
    return objs, outer, inner, dark


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = dict(params or {})
    printer = params.get("printer", "bambulab_p2s")
    width, depth, height = 0.40, 0.42, 0.44
    if printer == "elegoo_centauri_carbon":
        shell_colour, inner_colour = "#2A2D31", "#33373C"
        accent = "#D8D4CC"
    else:
        shell_colour, inner_colour = "#3D4146", "#4A4F55"
        accent = "#E6E3DD"

    bu.world_with_colour(scene, colour=(0.008, 0.009, 0.011, 1.0), strength=1.0)

    shadow = bu.plane("RoomFloor", (6.0, 6.0), location=(0.0, 0.0, -0.08), material=P.M("RoomFloorMat", "#15171A", roughness=0.85))

    objs, outer, inner, dark = _frame("Printer", width, depth, height, shell_colour, inner_colour)
    bu.join("PrinterShell", objs)

    # Rear Z-axis lead screws and linear rails.
    steel = P.M("Steel", "#A7ACB1", roughness=0.3, metallic=0.9)
    for sx in (-1, 1):
        bu.cylinder(f"LeadScrew_{sx}", 0.011, height - 0.07, location=(sx * 0.155, depth / 2 - 0.045, height / 2 + 0.01), material=steel, segments=18)
        bu.box(f"ZRail_{sx}", (0.02, 0.02, height - 0.08), location=(sx * 0.155, depth / 2 - 0.075, height / 2 + 0.01), material=dark, bevel=0.003)

    # Build plate + bed assembly.
    plate_mat = _pei_material()
    plate_top_z = 0.03
    bu.box("BedPlate", (0.256, 0.256, 0.005), location=(0.0, 0.0, plate_top_z - 0.0025), material=plate_mat, bevel=0.002)
    bu.box("BedCarrier", (0.30, 0.30, 0.018), location=(0.0, 0.0, plate_top_z - 0.014), material=P.M("BedCarrier", "#1D2024", roughness=0.45, metallic=0.3), bevel=0.004)
    for sx in (-1, 1):
        bu.cylinder(f"BedRod_{sx}", 0.006, depth - 0.11, location=(sx * 0.13, 0.0, plate_top_z - 0.03), rotation=(math.radians(90), 0, 0), material=steel, segments=12)
    bu.text_object("PlateLogo", "PEI  TEXTURED  PLATE", size=0.008, location=(0.0, 0.122, plate_top_z + 0.0004), material=P.M("PlateMark", "#D8D2C2", roughness=0.6), extrude=0.0002)

    # Gantry beam and print head parked above the model.
    model_top = params.get("model_size", (0.12, 0.12, 0.12))[2]
    head_z = min(height - 0.12, max(plate_top_z + model_top + 0.09, 0.2))
    gantry_mat = P.M("Gantry", "#25282C", roughness=0.4, metallic=0.4)
    bu.box("GantryBeam", (width - 0.03, 0.04, 0.035), location=(0.0, 0.09, head_z + 0.02), material=gantry_mat, bevel=0.004)
    bu.box("Toolhead", (0.075, 0.065, 0.085), location=(0.03, 0.09, head_z - 0.03), material=P.M("Toolhead", "#1E2125", roughness=0.42), bevel=0.01)
    bu.box("ToolheadCover", (0.062, 0.05, 0.045), location=(0.03, 0.06, head_z - 0.025), material=P.M("ToolheadCover", accent, roughness=0.4), bevel=0.008)
    bu.cylinder("Nozzle", 0.006, 0.014, location=(0.03, 0.02, head_z - 0.075), material=P.M("Nozzle", "#C8A24A", roughness=0.3, metallic=0.9), segments=14)
    bu.cylinder("HotendSock", 0.013, 0.03, location=(0.03, 0.04, head_z - 0.062), material=dark, segments=16)

    if printer == "bambulab_p2s":
        # Filament feed tube into the AMS mounted on top, plus the AMS unit itself.
        tube_mat = P.M("PTFE", "#E8E6E0", roughness=0.45)
        pts = [(0.03, 0.09, head_z + 0.04), (0.05, 0.12, head_z + 0.10), (0.09, 0.16, height - 0.02), (0.1, 0.17, height + 0.06)]
        for i in range(len(pts) - 1):
            (x0, y0, z0), (x1, y1, z1) = pts[i], pts[i + 1]
            mid = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
            vec = (x1 - x0, y1 - y0, z1 - z0)
            length = math.sqrt(sum(v * v for v in vec))
            tube = bu.cylinder(f"FeedTube_{i}", 0.0035, length, location=mid, material=tube_mat, segments=8)
            from mathutils import Vector

            tube.rotation_euler = Vector(vec).to_track_quat("Z", "Y").to_euler()
        ams = P.M("AMSBody", "#E2E0DA", roughness=0.4)
        bu.box("AMSUnit", (0.30, 0.23, 0.09), location=(0.0, 0.04, height + 0.07), material=ams, bevel=0.012)
        bu.box("AMSGlass", (0.27, 0.2, 0.005), location=(0.0, 0.04, height + 0.117), material=P.M("AMSGlass", "#2E343A", roughness=0.08, coat=0.8), bevel=0.004)
        for i, col in enumerate(("#D9782D", "#2F7DB5", "#E8E4DA", "#4E7A3E")):
            bu.cylinder(f"AMSSpool_{i}", 0.035, 0.03, location=(-0.105 + i * 0.07, 0.04, height + 0.13), rotation=(math.radians(90), 0, 0), material=make_filament_material(f"AMSFilament_{i}", "pla", col, bump_scale=0.3), segments=18)
        bu.text_object("AMSLogo", "AMS  lite", size=0.022, location=(0.0, -0.08, height + 0.07), rotation=(math.radians(90), 0, 0), material=P.M("AMSText", "#40454A", roughness=0.5), extrude=0.0008)
        # Chamber LED bar under the top front.
        bu.box("ChamberLED", (0.26, 0.012, 0.006), location=(0.0, -0.04, height - 0.018), material=P.E("ChamberLEDMat", "#DCEBFF", 6.0))
    else:
        # Elegoo: side-mounted spool holder and a bowden feed tube.
        spool = P.filament_spool(location=(-width / 2 - 0.085, 0.06, height * 0.62), rotation=(0, 0, 0), colour=params.get("colour", "#D9D4C7"), name="SideSpool", scale=0.85, lying=False)
        spool.rotation_euler = (math.radians(90), 0, math.radians(90))
        bu.box("SpoolBracket", (0.06, 0.03, 0.03), location=(-width / 2 - 0.03, 0.06, height * 0.62), material=dark, bevel=0.004)
        tube_mat = P.M("PTFE", "#E8E6E0", roughness=0.45)
        pts = [(-width / 2 - 0.02, 0.06, height * 0.62), (-0.16, 0.02, height * 0.72), (-0.06, 0.08, height - 0.06), (0.03, 0.09, head_z + 0.05)]
        from mathutils import Vector

        for i in range(len(pts) - 1):
            (x0, y0, z0), (x1, y1, z1) = pts[i], pts[i + 1]
            vec = (x1 - x0, y1 - y0, z1 - z0)
            length = math.sqrt(sum(v * v for v in vec))
            tube = bu.cylinder(f"FeedTube_{i}", 0.0035, length, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), material=tube_mat, segments=8)
            tube.rotation_euler = Vector(vec).to_track_quat("Z", "Y").to_euler()
        bu.box("ChamberLED", (0.24, 0.012, 0.006), location=(0.0, -0.06, height - 0.018), material=P.E("ChamberLEDMat", "#DCEBFF", 5.0))

    # Front display strip (touchscreen) on the header.
    screen_mat = P.M("ScreenBezel", "#111315", roughness=0.3)
    bu.box("FrontScreen", (0.13, 0.006, 0.045), location=(-width / 2 + 0.11, -depth / 2 - 0.026, height - 0.035), material=screen_mat, bevel=0.005)
    bu.box("FrontScreenUI", (0.115, 0.002, 0.034), location=(-width / 2 + 0.11, -depth / 2 - 0.029, height - 0.035), material=P.E("FrontScreenMat", "#3F7FB0", 1.8))
    if printer == "bambulab_p2s":
        bu.text_object("FrontBrand", "BAMBU LAB", size=0.014, location=(0.06, -depth / 2 - 0.026, height - 0.036), rotation=(math.radians(90), 0, 0), material=P.M("BrandText", accent, roughness=0.5), extrude=0.0005)
    else:
        bu.text_object("FrontBrand", "ELEGOO", size=0.016, location=(0.06, -depth / 2 - 0.026, height - 0.036), rotation=(math.radians(90), 0, 0), material=P.M("BrandText", accent, roughness=0.5), extrude=0.0005)

    # Chamber lighting: LED bar strip (area light) overhead + subtle warm bounce from below.
    bu.area_light("ChamberKey", location=(0.0, -0.02, height - 0.03), target=(0.0, 0.0, plate_top_z + 0.05), energy=18.0, size=0.3, size_y=0.05, color=(0.92, 0.97, 1.0))
    bu.area_light("ChamberRim", location=(0.12, 0.16, height - 0.07), target=(0.0, 0.0, plate_top_z + 0.05), energy=8.0, size=0.14, color=(0.86, 0.92, 1.0))
    bu.area_light("ChamberFront", location=(-0.1, -0.3, 0.28), target=(0.0, 0.0, plate_top_z + 0.05), energy=7.0, size=0.28, color=(1.0, 0.97, 0.92))

    exposure = -0.55 if printer == "bambulab_p2s" else -0.35
    return scene_meta(
        slot=(0.0, 0.0, plate_top_z + 0.001),
        placement="floor",
        camera=P.camera_cfg(
            lens=52.0,
            margin=1.3,
            angles={
                "three_quarter": (16.0, 22.0),
                "front": (0.0, 12.0),
                "side": (74.0, 14.0),
                "rear": (150.0, 20.0),
                "top": (14.0, 44.0),
                "detail": (-22.0, 18.0),
            },
            elevation_offset=0.0,
        ),
        exposure=exposure,
        printer=printer,
        description=f"Model on the build plate inside the {printer} enclosure",
    )
