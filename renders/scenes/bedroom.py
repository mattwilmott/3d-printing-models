"""Australian bedroom with bedside table, summer bedding and 240V GPOs."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 4.4, 4.0, 2.6
    P.room(scene, width=width, depth=depth, height=height, floor_colour=P.TIMBER["spotted_gum"], wall_colour="#E7E3DB", floor_reflect=0.22)
    P.skirting(scene, width, depth)

    back_y = depth / 2.0 - 0.01
    # Window with garden view and sheer curtain.
    P.window(location=(-1.1, back_y, 1.55), size=(1.3, 1.25), name="BedroomWindow", view="garden")
    curtain = P.M("Curtain", "#F1EDE4", roughness=0.9, alpha=0.6, family="fabric")
    for i in range(3):
        bu.box(f"CurtainFold_{i}", (0.14, 0.03, 1.5), (-1.78 + i * 0.12, back_y - 0.08, 1.5), material=curtain)
        bu.box(f"CurtainFoldR_{i}", (0.14, 0.03, 1.5), (-0.42 - i * 0.12, back_y - 0.08, 1.5), material=curtain)

    # Queen bed with linen duvet (summer weight), pillows, timber frame, facing camera.
    linen = P.bump_material("BedLinen", "#E8E2D6", roughness=0.92, scale=65.0, strength=0.22, distance=0.004, family="fabric")
    duvet = P.bump_material("BedDuvet", "#A9B8AE", roughness=0.94, scale=55.0, strength=0.25, distance=0.004, family="fabric")
    throw = P.bump_material("BedThrow", "#C97B4A", roughness=0.95, scale=70.0, strength=0.3, distance=0.004, family="fabric")
    timber = P.bump_material("BedFrame", P.TIMBER["spotted_gum"], roughness=0.45, scale=8.0, direction="X", strength=0.18, distortion=2.2, noise_detail=4.0, distance=0.002, family="wood")

    bed_c = (-0.55, 0.65)
    bu.box("BedBase", (1.6, 2.05, 0.28), (bed_c[0], bed_c[1], 0.2), material=timber, bevel=0.02)
    bu.box("BedHead", (1.72, 0.1, 1.15), (bed_c[0], bed_c[1] + 1.0, 0.7), material=timber, bevel=0.02)
    bu.box("Mattress", (1.55, 1.98, 0.24), (bed_c[0], bed_c[1], 0.46), material=linen, bevel=0.05)
    bu.box("Duvet", (1.62, 1.5, 0.12), (bed_c[0], bed_c[1] - 0.2, 0.6), material=duvet, bevel=0.06)
    bu.box("DuvetFold", (1.62, 0.35, 0.09), (bed_c[0], bed_c[1] + 0.46, 0.61), material=linen, bevel=0.04)
    bu.box("BedThrow", (1.64, 0.42, 0.035), (bed_c[0], bed_c[1] - 0.78, 0.68), material=throw, bevel=0.015)
    # Pillows with cases and one accent cushion.
    for i, x in enumerate((-0.95, -0.15)):
        bu.box(f"Pillow_{i}", (0.66, 0.42, 0.16), (x, bed_c[1] + 0.72, 0.66), rotation=(math.radians(-12), 0, 0), material=linen, bevel=0.07)
        bu.box(f"PillowCase_{i}", (0.68, 0.43, 0.17), (x, bed_c[1] + 0.71, 0.66), rotation=(math.radians(-12), 0, 0), material=P.M("PillowCase", "#F4F1EA", roughness=0.9, sheen=0.2, family="fabric"), bevel=0.075)
    bu.box("AccentCushion", (0.42, 0.12, 0.42), (bed_c[0], bed_c[1] + 0.5, 0.72), rotation=(math.radians(-15), 0, 0.08), material=P.M("AccentCushion", "#C97B4A", roughness=0.9, sheen=0.3, family="fabric"), bevel=0.08)

    # Bedside tables either side of the bed with lamps, books, phone charging cable, and GPOs above them.
    bedside_top_z = 0.56
    for i, x in enumerate((-1.78, 0.68)):
        bu.box(f"Bedside_{i}", (0.46, 0.42, bedside_top_z), (x, back_y - 0.3, bedside_top_z / 2), material=timber, bevel=0.015)
        bu.box(f"BedsideDrawer_{i}", (0.4, 0.02, 0.17), (x, back_y - 0.52, bedside_top_z - 0.13), material=P.M("BedsideDrawer", "#B58B5E", roughness=0.45, family="wood"), bevel=0.008)
        bu.cylinder(f"BedsideKnob_{i}", 0.012, 0.03, (x, back_y - 0.54, bedside_top_z - 0.13), rotation=(math.radians(90), 0, 0), material=P.M("Brass", "#B08A4A", roughness=0.3, metallic=0.8), segments=12)
        # Table lamp
        bu.cylinder(f"BedLampBase_{i}", 0.06, 0.22, (x + 0.1, back_y - 0.32, bedside_top_z + 0.11), material=P.M("BedLampBase", "#3B4A44", roughness=0.35), segments=20, radius2=0.035)
        bu.cylinder(f"BedLampShade_{i}", 0.13, 0.18, (x + 0.1, back_y - 0.32, bedside_top_z + 0.32), material=P.M("BedLampShade", "#EADFC8", roughness=0.85, alpha=0.92), segments=24, radius2=0.1)
        bu.point_light(f"BedLampGlow_{i}", location=(x + 0.1, back_y - 0.32, bedside_top_z + 0.28), energy=14.0, color=(1.0, 0.78, 0.52), radius=0.04)
        # Stack of books / phone
        if i == 0:
            bu.box("Book1", (0.16, 0.22, 0.03), (x - 0.1, back_y - 0.32, bedside_top_z + 0.015), rotation=(0, 0, 0.2), material=P.M("BookCover1", "#3F5C6E", roughness=0.6))
            bu.box("Book2", (0.15, 0.21, 0.025), (x - 0.1, back_y - 0.32, bedside_top_z + 0.043), rotation=(0, 0, 0.12), material=P.M("BookCover2", "#C9A57A", roughness=0.6))
        else:
            bu.box("Phone", (0.075, 0.15, 0.008), (x - 0.08, back_y - 0.3, bedside_top_z + 0.004), rotation=(0, 0, 0.3), material=P.M("PhoneGlass", "#14181C", roughness=0.08, coat=0.6))
        # GPO above each bedside table
        P.gpo(location=(x, back_y, 1.02), name=f"GPO_Bedside_{i}")
    P.light_switch(location=(1.55, back_y, 1.15), name="LightSwitch_Bedroom")

    # Wardrobe on the right with sliding mirrored doors.
    wardrobe = P.M("WardrobeDoor", "#EFECE5", roughness=0.42, coat=0.15)
    bu.box("Wardrobe", (1.0, 0.6, 2.2), (1.72, 1.25, 1.1), material=wardrobe, bevel=0.015)
    bu.box("WardrobeMirror", (0.42, 0.004, 1.95), (1.5, 0.945, 1.1), material=P.M("WardrobeMirror", "#C8D7DD", roughness=0.04, metallic=0.92, coat=0.7))
    bu.box("WardrobeGap", (0.02, 0.62, 2.2), (1.72, 1.25, 1.1), material=P.M("WardrobeGap", "#B8B3AA", roughness=0.7))

    # Floating shelf with native botanical print and a small fan (summer).
    bu.box("Shelf", (1.1, 0.24, 0.04), (-0.55, back_y - 0.12, 1.78), material=timber, bevel=0.008)
    bu.box("ShelfPrintFrame", (0.34, 0.025, 0.44), (-0.9, back_y - 0.03, 2.05), material=P.M("ShelfFrame", "#3B2E25", roughness=0.55, family="wood"))
    bu.box("ShelfPrint", (0.28, 0.004, 0.38), (-0.9, back_y - 0.046, 2.05), material=P.M("ShelfPrintPaper", "#F1EDE2", roughness=0.8))
    P.plant_pot(location=(-0.2, back_y - 0.13, 1.8), scale=0.55, pot_colour="#D9C9B4", name="ShelfPlant", seed=9)
    # Pedestal fan in the corner (Aussie summer bedroom).
    fan_mat = P.M("FanBody", "#E7E4DE", roughness=0.35, coat=0.2)
    bu.cylinder("FanBase", 0.16, 0.03, (1.35, 0.4, 0.015), material=fan_mat, segments=28)
    bu.cylinder("FanPole", 0.02, 1.0, (1.35, 0.4, 0.53), material=fan_mat, segments=16)
    bu.torus("FanCage", 0.18, 0.03, (1.35, 0.4, 1.15), rotation=(math.radians(70), 0, 0), material=fan_mat, major_segments=32, minor_segments=8)
    bu.cylinder("FanHub", 0.04, 0.08, (1.35, 0.4, 1.15), rotation=(math.radians(70), 0, 0), material=P.M("FanHub", "#B9BEC2", roughness=0.3, metallic=0.5), segments=16)

    # Rug runner beside the bed.
    ru = P.bump_material("BedRug", "#D9CFC0", roughness=0.95, scale=40.0, strength=0.3, distance=0.004, family="fabric")
    bu.box("BedRug", (0.9, 1.5, 0.012), (0.55, 0.6, 0.007), material=ru)

    P.scene_world(scene, colour=(0.045, 0.05, 0.06, 1.0), strength=0.65, hdri="interior", hdri_strength=0.28)
    bu.area_light("BedWindowFill", location=(-1.1, 1.2, 1.65), target=(0.0, 1.2, 0.85), energy=190.0, size=1.3, color=(0.95, 0.97, 1.0), temperature=5600)
    bu.area_light("BedKey", location=(0.9, 0.2, 2.4), target=(-0.2, 1.1, 0.75), energy=120.0, size=1.4, color=(1.0, 0.92, 0.82), temperature=3600)
    bu.area_light("BedRim", location=(-0.5, 2.1, 2.0), target=(-0.5, 1.5, 0.9), energy=70.0, size=0.9, color=(1.0, 0.9, 0.8))

    return scene_meta(
        slot=(0.68, back_y - 0.32, bedside_top_z + 0.001),
        placement="floor",
        wall=(0.68, back_y, 1.02),
        camera=P.camera_cfg(lens=42.0, margin=1.4, elevation_offset=4.0),
        exposure=-0.05,
        description="Australian bedroom with queen bed, summer-weight duvet, bedside tables, lamps and GPOs",
    )
