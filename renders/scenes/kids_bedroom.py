"""Australian kid's bedroom with summer-holiday toys and 240V GPOs."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _toy_blocks(name: str, location, seed: int = 1):
    r = bu.rng(seed)
    cols = ["#D94F3D", "#3F7FB5", "#E4B93F", "#4E9F6B"]
    for i in range(6):
        s = 0.08 + r.random() * 0.02
        bu.box(f"{name}_{i}", (s, s, s), (location[0] + (i % 3 - 1) * 0.1 + r.random() * 0.03, location[1] + (i // 3 - 0.5) * 0.1, location[2] + s / 2 + (i // 4) * s), rotation=(0, 0, r.random() * 0.8), material=P.M(f"ToyBlock_{cols[i % 4]}", cols[i % 4], roughness=0.45, family="plastic_matte"), bevel=0.008)


def _soccer_ball(location, radius: float = 0.11):
    # Generic patterned ball: white sphere with dark pentagon-ish patches (avoid licensed team branding).
    white = P.M("BallWhite", "#F1EFE9", roughness=0.55)
    dark = P.M("BallDark", "#1F2124", roughness=0.5)
    bu.sphere("Ball", radius, location, material=white)
    for i in range(6):
        a = i * math.pi / 3
        bu.sphere(f"BallPatch_{i}", radius * 0.36, (location[0] + math.cos(a) * radius * 0.78, location[1] + math.sin(a) * radius * 0.78, location[2] + 0.01), material=dark, scale=(1, 1, 0.45))
    bu.sphere("BallPatchTop", radius * 0.34, (location[0], location[1], location[2] + radius * 0.86), material=dark, scale=(1, 1, 0.45))


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 4.0, 3.8, 2.6
    P.room(scene, width=width, depth=depth, height=height, floor_colour="#C9A97A", wall_colour="#DCE8EE", floor_reflect=0.2)
    P.skirting(scene, width, depth)

    back_y = depth / 2.0 - 0.01
    # Window with sunny garden view.
    P.window(location=(0.95, back_y, 1.5), size=(1.1, 1.1), name="KidsWindow", view="garden")
    # Summer-school-holiday bunting strung across the room (fabric triangles, no snow/Christmas tree).
    bunting_cols = ["#E4B93F", "#3F7FB5", "#D94F3D", "#4E9F6B", "#E28A3C"]
    for i in range(9):
        x = -1.9 + i * 0.48
        z = 2.05 + math.sin(i * 0.5) * 0.06
        bu.box(f"Bunting_{i}", (0.13, 0.006, 0.16), (x, back_y - 0.03, z), rotation=(0, 0, math.radians(45)), material=P.M(f"Bunting_{bunting_cols[i % 5]}", bunting_cols[i % 5], roughness=0.85, family="fabric"))
        bu.box(f"BuntingString_{i}", (0.5, 0.004, 0.004), (x + 0.24, back_y - 0.03, z + 0.06), rotation=(0, math.radians(-7), 0), material=P.M("BuntingString", "#E7E4DD", roughness=0.6))

    # Single bed with bright striped doona along the left wall.
    timber = P.bump_material("KidsBedFrame", "#C9A97A", roughness=0.45, scale=8.0, direction="X", strength=0.15, distortion=2.0, noise_detail=4.0, distance=0.002, family="wood")
    sheet = P.bump_material("KidsSheet", "#E8F1F4", roughness=0.92, scale=60.0, strength=0.22, distance=0.004, family="fabric")
    doona = P.bump_material("KidsDoona", "#3F7FB5", roughness=0.94, scale=50.0, strength=0.25, distance=0.004, family="fabric")
    bed_c = (-1.1, 0.75)
    bu.box("KidsBedBase", (1.05, 2.0, 0.26), (bed_c[0], bed_c[1], 0.18), material=timber, bevel=0.02)
    bu.box("KidsBedHead", (1.1, 0.08, 0.95), (bed_c[0], bed_c[1] + 0.98, 0.6), material=timber, bevel=0.02)
    bu.box("KidsMattress", (1.0, 1.92, 0.2), (bed_c[0], bed_c[1], 0.42), material=sheet, bevel=0.05)
    bu.box("KidsDoona", (1.06, 1.3, 0.1), (bed_c[0], bed_c[1] - 0.28, 0.55), material=doona, bevel=0.055)
    for i in range(3):
        bu.box(f"DoonaStripe_{i}", (1.07, 0.1, 0.104), (bed_c[0], bed_c[1] - 0.72 + i * 0.36, 0.553), material=P.M("DoonaStripe", "#E4B93F", roughness=0.9, sheen=0.2, family="fabric"), bevel=0.05)
    bu.box("KidsPillow", (0.6, 0.38, 0.14), (bed_c[0], bed_c[1] + 0.7, 0.57), rotation=(math.radians(-10), 0, 0), material=P.M("KidsPillow", "#E8F1F4", roughness=0.9, sheen=0.2, family="fabric"), bevel=0.06)

    # Bedside shelf / small desk with lamp, books, alarm clock, GPO above.
    top_z = 0.62
    bu.box("KidsDesk", (1.0, 0.5, 0.04), (0.5, back_y - 0.28, top_z - 0.02), material=timber, bevel=0.012)
    for x in (0.06, 0.94):
        bu.box(f"KidsDeskLeg_{x}", (0.05, 0.44, top_z - 0.04), (x, back_y - 0.28, (top_z - 0.04) / 2), material=P.M("DeskLegWhite", "#F1EFE9", roughness=0.4), bevel=0.008)
    # Desk lamp (dinosaur/rocket-ish shape generic).
    bu.cylinder("KidsLampBase", 0.07, 0.02, (0.18, back_y - 0.32, top_z + 0.01), material=P.M("KidsLamp", "#4E9F6B", roughness=0.35), segments=20)
    bu.cylinder("KidsLampArm", 0.01, 0.3, (0.18, back_y - 0.32, top_z + 0.16), rotation=(0.3, 0.2, 0), material=P.M("KidsLamp", "#4E9F6B", roughness=0.35), segments=10)
    bu.cylinder("KidsLampShade", 0.085, 0.11, (0.23, back_y - 0.27, top_z + 0.33), rotation=(0.5, 0.2, 0), material=P.M("KidsLampShade", "#E4B93F", roughness=0.4), segments=18, radius2=0.04)
    bu.point_light("KidsLampGlow", location=(0.24, back_y - 0.26, top_z + 0.28), energy=11.0, color=(1.0, 0.8, 0.55), radius=0.04)
    # Stack of books, pencil cup, alarm clock, and a LEGO-style generic brick build (avoid brand marks).
    for i in range(3):
        bu.box(f"KidsBook_{i}", (0.17, 0.23, 0.03), (0.78, back_y - 0.34, top_z + 0.015 + i * 0.032), rotation=(0, 0, 0.1 * i - 0.1), material=P.M(f"KidsBook_{i}", ["#D94F3D", "#3F7FB5", "#E4B93F"][i], roughness=0.55))
    bu.cylinder("PencilCup", 0.035, 0.09, (0.44, back_y - 0.38, top_z + 0.045), material=P.M("PencilCup", "#3F7FB5", roughness=0.4), segments=18)
    for i in range(3):
        bu.cylinder(f"Pencil_{i}", 0.004, 0.16, (0.43 + i * 0.012, back_y - 0.385 + i * 0.008, top_z + 0.11), rotation=(0.12 * i, 0.1, 0), material=P.M(f"Pencil_{i}", ["#E4B93F", "#D94F3D", "#4E9F6B"][i], roughness=0.5), segments=8)
    bu.cylinder("AlarmClockBody", 0.055, 0.03, (0.5, back_y - 0.24, top_z + 0.06), rotation=(math.radians(75), 0, 0), material=P.M("ClockBody", "#3F7FB5", roughness=0.35), segments=22)
    bu.cylinder("AlarmClockFace", 0.046, 0.004, (0.5, back_y - 0.222, top_z + 0.06), rotation=(math.radians(75), 0, 0), material=P.M("ClockFace", "#F1EFE9", roughness=0.4), segments=22)
    P.gpo(location=(0.72, back_y, 1.05), name="GPO_Kids")
    P.gpo(location=(0.28, back_y, 1.05), name="GPO_Kids2")
    P.light_switch(location=(1.62, back_y, 1.15), name="LightSwitch_Kids")

    # Toy shelf on the back wall with storage bins, books and soft toy (kangaroo-inspired, generic).
    bu.box("ToyShelf", (0.95, 0.3, 0.05), (-1.0, back_y - 0.16, 1.58), material=timber, bevel=0.01)
    bu.box("ToyShelfBracket1", (0.04, 0.26, 0.14), (-1.35, back_y - 0.14, 1.49), material=P.M("BracketWhite", "#F1EFE9", roughness=0.45))
    bu.box("ToyShelfBracket2", (0.04, 0.26, 0.14), (-0.65, back_y - 0.14, 1.49), material=P.M("BracketWhite", "#F1EFE9", roughness=0.45))
    for i, col in enumerate(["#D94F3D", "#4E9F6B", "#E4B93F"]):
        bu.box(f"ToyBin_{i}", (0.26, 0.24, 0.22), (-1.32 + i * 0.32, back_y - 0.17, 1.72), material=P.M(f"ToyBin_{col}", col, roughness=0.5, family="plastic_matte"), bevel=0.02)
    # Generic kangaroo plush (soft toy, no licensed character).
    plush = P.M("PlushKangaroo", "#B58B5E", roughness=0.95, sheen=0.4, family="fabric")
    bu.sphere("PlushBody", 0.11, (0.62, 0.4, 0.13), material=plush, scale=(0.9, 1.2, 1.1))
    bu.sphere("PlushHead", 0.07, (0.62, 0.54, 0.24), material=plush, scale=(0.9, 1.1, 1.0))
    bu.sphere("PlushSnout", 0.035, (0.62, 0.61, 0.22), material=plush, scale=(0.7, 1.1, 0.7))
    bu.box("PlushEarL", (0.025, 0.05, 0.11), (0.59, 0.54, 0.32), rotation=(0.2, 0.25, 0), material=plush, bevel=0.012)
    bu.box("PlushEarR", (0.025, 0.05, 0.11), (0.65, 0.54, 0.32), rotation=(0.2, -0.25, 0), material=plush, bevel=0.012)
    bu.box("PlushTail", (0.07, 0.22, 0.07), (0.62, 0.25, 0.07), rotation=(0.15, 0, 0), material=plush, bevel=0.03)
    # Toys on floor: blocks, ball, pull-along wooden caterpillar-ish train.
    _toy_blocks("ToyBlock", (-0.2, -0.4, 0.0), seed=31)
    _soccer_ball((-0.65, -0.75, 0.11))
    # Generic wooden train
    for i in range(3):
        bu.box(f"TrainCar_{i}", (0.14, 0.2, 0.1), (0.2 + i * 0.22, 0.4 + i * 0.06, 0.09), rotation=(0, 0, 0.25), material=P.M(f"TrainCar_{i}", ["#D94F3D", "#4E9F6B", "#E4B93F"][i], roughness=0.5), bevel=0.02)
        for wx in (-0.05, 0.05):
            bu.cylinder(f"TrainWheel_{i}_{wx}", 0.032, 0.03, (0.2 + i * 0.22 + wx, 0.4 + i * 0.06, 0.032), rotation=(math.radians(90), 0, 0.25), material=P.M("TrainWheel", "#2B2D30", roughness=0.6), segments=16)

    # Rug (sunny yellow) and bean bag.
    ru = P.bump_material("KidsRug", "#E4C76A", roughness=0.95, scale=45.0, strength=0.3, distance=0.004, family="carpet")
    bu.cylinder("KidsRug", 0.65, 0.012, (0.1, -0.35, 0.006), material=ru, segments=40)
    bean = P.M("BeanBag", "#D94F3D", roughness=0.9, sheen=0.3, family="fabric")
    bu.sphere("BeanBag", 0.34, (1.25, 0.1, 0.3), material=bean, scale=(1.0, 0.95, 0.85))
    bu.sphere("BeanBagBack", 0.28, (1.25, 0.32, 0.48), material=bean, scale=(0.95, 0.7, 0.9))

    P.scene_world(scene, colour=(0.045, 0.05, 0.06, 1.0), strength=0.68, hdri="interior", hdri_strength=0.28)
    bu.area_light("KidsWindowFill", location=(0.95, 1.15, 1.6), target=(0.1, 1.1, 0.8), energy=185.0, size=1.2, color=(0.95, 0.97, 1.0), temperature=5600)
    bu.area_light("KidsKey", location=(-0.4, 0.1, 2.4), target=(0.2, 1.2, 0.8), energy=125.0, size=1.4, color=(1.0, 0.94, 0.85), temperature=4200)
    bu.area_light("KidsRim", location=(0.5, 2.0, 2.0), target=(0.2, 1.5, 0.9), energy=80.0, size=0.9, color=(1.0, 0.92, 0.84))

    return scene_meta(
        slot=(0.5, back_y - 0.3, top_z + 0.001),
        placement="floor",
        wall=(0.5, back_y, 1.05),
        camera=P.camera_cfg(lens=38.0, margin=1.4, elevation_offset=4.0),
        exposure=-0.05,
        description="Australian kid's bedroom with summer holiday bunting, single bed, toys and GPOs",
    )
