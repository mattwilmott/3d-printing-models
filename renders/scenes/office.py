"""Lifelike commercial office desk scene (Australian open-plan office)."""

from __future__ import annotations

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    P.room(scene, width=5.2, depth=4.0, height=2.7, floor_colour="#6F7377", wall_colour="#E8E6E0", floor_reflect=0.18)
    P.skirting(scene, 5.2, 4.0)

    # Glazed partition wall on the left with frosted stripe and aluminium frame.
    alu = P.M("AluFrame", "#9DA1A5", roughness=0.35, metallic=0.75, family="metal_brushed")
    glass = P.M("PartitionGlass", "#D4E4EC", roughness=0.05, transmission=0.75, alpha=0.3)
    bu.box("PartitionGlass", (0.03, 3.2, 2.2), (-2.55, 0.8, 1.1), material=glass)
    for y in (-0.6, 0.6, 1.8, 2.7):
        bu.box(f"PartitionMullion_{y}", (0.06, 0.06, 2.25), (-2.55, y, 1.13), material=alu)
    bu.box("PartitionHeader", (0.07, 3.3, 0.07), (-2.55, 0.8, 2.25), material=alu)
    bu.box("PartitionFrost", (0.035, 3.2, 0.35), (-2.55, 0.8, 1.45), material=P.M("Frost", "#EDF2F4", roughness=0.6, alpha=0.8))

    # Carpet tile floor hint: dark grey carpet plane over room floor.
    bu.plane("Carpet", (5.1, 3.9), location=(0.0, 0.0, 0.005), material=P.bump_material("Carpet", "#4F555C", roughness=0.95, scale=120.0, strength=0.35, distance=0.004, family="carpet"))

    # Bench desk with privacy screen, cable tray and monitor arm.
    top_z = 0.73
    desk_mat = P.M("OfficeDesk", "#D8D4CB", roughness=0.45, coat=0.2, family="plastic_matte")
    metal = P.M("OfficeDeskFrame", "#B8BCC0", roughness=0.3, metallic=0.75, family="plastic_matte")
    bu.box("DeskTop", (2.2, 0.8, 0.035), (0.0, 1.42, top_z - 0.0175), material=desk_mat, bevel=0.01)
    for sx in (-1.0, 1.0):
        bu.box(f"DeskLeg_{sx}", (0.07, 0.68, top_z - 0.035), (sx, 1.42, (top_z - 0.035) / 2), material=metal, bevel=0.008)
    bu.box("DeskScreen", (2.0, 0.03, 0.42), (0.0, 1.76, top_z + 0.33), material=P.M("DeskScreenFabric", "#6D8FA8", roughness=0.85, sheen=0.3, family="fabric"), bevel=0.01)
    bu.box("CableTray", (1.8, 0.3, 0.06), (0.0, 1.5, top_z - 0.12), material=metal)

    # Monitor on arm, keyboard, mouse, notebook, takeaway coffee cup, desk phone.
    P.monitor(location=(0.0, 1.62, top_z), width=0.68, screen_colour="#345E7D", screen_strength=1.4)
    P.keyboard(location=(0.0, 1.2, top_z), width=0.44)
    P.mouse(location=(0.38, 1.22, top_z))
    bu.cylinder("CoffeeCup", 0.035, 0.13, (0.7, 1.3, top_z + 0.065), material=P.M("CupCard", "#E7DFD2", roughness=0.8), segments=20, radius2=0.042)
    bu.cylinder("CoffeeLid", 0.044, 0.012, (0.7, 1.3, top_z + 0.136), material=P.M("CupLid", "#2A2C2F", roughness=0.5), segments=20)
    bu.box("Notebook", (0.2, 0.28, 0.012), (-0.6, 1.35, top_z + 0.006), rotation=(0, 0, -0.15), material=P.M("Notebook", "#E9C46A", roughness=0.7), bevel=0.004)
    # Desk phone with handset and small LCD.
    phone = P.M("PhoneBody", "#2B2E32", roughness=0.45)
    bu.box("PhoneBase", (0.22, 0.2, 0.045), (-0.82, 1.56, top_z + 0.0225), rotation=(0, 0, 0.2), material=phone, bevel=0.01)
    bu.box("PhoneHandset", (0.07, 0.22, 0.035), (-0.9, 1.56, top_z + 0.065), rotation=(0, 0, 0.2), material=P.M("PhoneHandset", "#1F2124", roughness=0.5), bevel=0.012)
    bu.box("PhoneLCD", (0.11, 0.004, 0.04), (-0.8, 1.46, top_z + 0.04), rotation=(0, 0, 0.2), material=P.emissive_material("PhoneLCD", "#9FD4E8", 1.6))

    # Filing cabinet under desk, potted plant, wall clock, GPOs and switches.
    bu.box("FilingCabinet", (0.45, 0.62, 0.66), (0.95, 1.45, 0.33), material=P.M("Cabinet", "#BFC2C4", roughness=0.45, metallic=0.35), bevel=0.01)
    for i in range(3):
        bu.box(f"CabinetDrawer_{i}", (0.4, 0.02, 0.18), (0.95, 1.13, 0.12 + i * 0.21), material=P.M("Drawer", "#A9ACAF", roughness=0.45, metallic=0.35), bevel=0.006)
        bu.box(f"CabinetHandle_{i}", (0.16, 0.02, 0.015), (0.95, 1.115, 0.17 + i * 0.21), material=metal, bevel=0.004)
    P.plant_pot(location=(1.35, 1.75, 0.0), scale=2.2, pot_colour="#2F3438", name="OfficePlant", seed=22)
    P.gpo(location=(1.0, 1.99, 0.95), name="GPO_Office")
    P.gpo(location=(-0.4, 1.99, 0.95), name="GPO_Office2")
    P.light_switch(location=(1.55, 1.99, 1.1), name="LightSwitch_Office")

    # Ceiling LED panels + cool daylight through glazing.
    P.scene_world(scene, colour=(0.35, 0.4, 0.45, 1.0), strength=0.45, hdri="interior", hdri_strength=0.35)
    bu.area_light("CeilingPanelA", location=(-0.8, 1.0, 2.55), target=(0.0, 1.4, 0.8), energy=240.0, size=1.2, size_y=0.6, color=(0.96, 0.98, 1.0), temperature=5000)
    bu.area_light("CeilingPanelB", location=(0.9, 1.2, 2.55), target=(0.0, 1.4, 0.8), energy=180.0, size=1.2, size_y=0.6, color=(0.96, 0.98, 1.0), temperature=5000)
    bu.area_light("WindowCool", location=(-2.2, 0.8, 1.5), target=(0.0, 1.4, 0.85), energy=220.0, size=2.0, size_y=1.4, color=(0.86, 0.93, 1.0), temperature=6500)

    return scene_meta(
        slot=(0.0, 1.44, top_z + 0.001),
        placement="floor",
        camera=P.camera_cfg(lens=50.0, margin=1.35, elevation_offset=4.0),
        exposure=-0.2,
        description="Commercial office desk with partition glazing, phone and cool ceiling lighting",
    )
