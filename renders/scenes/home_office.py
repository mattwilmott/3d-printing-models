"""Lifelike home office desk scene."""

from __future__ import annotations

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    P.room(scene, width=4.8, depth=3.8, height=2.6, floor_colour=P.TIMBER["spotted_gum"], wall_colour="#E4E0D8", floor_reflect=0.28)
    P.skirting(scene, 4.8, 3.8)

    # Window with garden view on back wall (Australian double-hung with blinds rail).
    P.window(location=(-1.35, 1.86, 1.55), size=(1.3, 1.25), name="OfficeWindow", view="garden")
    # Sheer blind partially lowered.
    bu.box("Blind", (1.28, 0.004, 0.42), (-1.35, 1.80, 1.92), material=P.M("Blind", "#F1EDE4", roughness=0.8, alpha=0.65, family="fabric"))

    # Desk: warm timber top with black hairpin legs.
    top_z = 0.74
    desk_top = P.bump_material("OfficeDeskTop", "#B58B5E", roughness=0.42, scale=8.0, direction="X", strength=0.18, distortion=2.4, noise_detail=4.0, distance=0.002, family="wood")
    legs = P.M("DeskLegs", "#24262A", roughness=0.35, metallic=0.7, family="metal_painted")
    bu.box("DeskTop", (1.8, 0.8, 0.04), (0.0, 1.38, top_z - 0.02), material=desk_top, bevel=0.012)
    for sx in (-0.82, 0.82):
        for sy in (1.05, 1.7):
            bu.cylinder(f"DeskLeg_{sx}_{sy}", 0.016, top_z - 0.04, (sx, sy, (top_z - 0.04) / 2), material=legs, segments=12)
        bu.box(f"DeskCross_{sx}", (0.03, 0.62, 0.03), (sx, 1.38, 0.68), material=legs)

    # Monitor, keyboard, mouse, notebook, mug, plant, desk lamp.
    P.monitor(location=(0.05, 1.62, top_z), width=0.66, screen_colour="#2E5A78", screen_strength=1.4)
    P.keyboard(location=(0.05, 1.18, top_z), width=0.44)
    P.mouse(location=(0.42, 1.2, top_z))
    P.mug(location=(-0.48, 1.22, top_z), colour="#E9E2D0")
    bu.box("Notebook", (0.22, 0.3, 0.015), (-0.72, 1.42, top_z + 0.008), rotation=(0, 0, 0.18), material=P.M("NotebookCover", "#3F5C6E", roughness=0.7), bevel=0.004)
    bu.box("Pen", (0.01, 0.15, 0.01), (-0.7, 1.32, top_z + 0.02), rotation=(0, 0, 0.5), material=P.M("PenBlue", "#2B4C7E", roughness=0.35))
    P.plant_pot(location=(0.78, 1.56, top_z), scale=0.75, pot_colour="#D9C9B4", name="DeskPlant", seed=12)

    # Desk lamp with warm pool of light.
    lamp_base = P.M("LampBase", "#2B2D31", roughness=0.4, metallic=0.5)
    bu.cylinder("LampBase", 0.09, 0.02, (-0.76, 1.62, top_z + 0.01), material=lamp_base, segments=28)
    bu.cylinder("LampArm", 0.012, 0.42, (-0.76, 1.62, top_z + 0.22), rotation=(0.25, 0.15, 0), material=lamp_base, segments=12)
    bu.cylinder("LampShade", 0.09, 0.13, (-0.7, 1.55, top_z + 0.43), rotation=(0.5, 0.15, 0), material=P.M("LampShade", "#E5B15C", roughness=0.4), segments=20, radius2=0.04)
    bu.point_light("LampBulb", location=(-0.68, 1.52, top_z + 0.37), energy=18.0, color=(1.0, 0.78, 0.5), radius=0.04)

    # Australian GPOs and light switch on the back wall; power board under desk.
    P.gpo(location=(0.95, 1.86, 1.0), name="GPO_Desk")
    P.gpo(location=(-0.35, 1.86, 1.0), name="GPO_Desk2")
    P.light_switch(location=(1.25, 1.86, 1.15), name="LightSwitch_Office")

    # Office chair silhouette (behind camera side, adds context for side views).
    chair_mat = P.M("ChairFabric", "#3B4046", roughness=0.8, family="fabric")
    bu.box("ChairSeat", (0.46, 0.44, 0.08), (0.0, 0.62, 0.48), material=chair_mat, bevel=0.03)
    bu.box("ChairBack", (0.44, 0.07, 0.55), (0.0, 0.42, 0.82), material=chair_mat, bevel=0.03)
    bu.cylinder("ChairPost", 0.03, 0.36, (0.0, 0.62, 0.28), material=P.M("ChairMetal", "#8A8E92", roughness=0.35, metallic=0.8, family="metal_brushed"), segments=16)

    P.scene_world(scene, colour=(0.09, 0.11, 0.14, 1.0), strength=1.8, hdri="interior", hdri_strength=0.3)
    bu.area_light("WindowFill", location=(-1.35, 1.5, 1.6), target=(0.0, 1.3, 0.85), energy=420.0, size=1.4, color=(0.92, 0.96, 1.0), temperature=5800)
    bu.area_light("RoomKey", location=(1.4, 0.7, 2.2), target=(0.0, 1.3, 0.85), energy=380.0, size=1.6, color=(1.0, 0.94, 0.86), temperature=4500)
    bu.area_light("DeskRim", location=(0.3, 2.2, 1.9), target=(0.0, 1.35, 0.8), energy=180.0, size=0.8, color=(1.0, 0.9, 0.8))
    bu.area_light("FrontFill", location=(0.0, 0.1, 1.9), target=(0.0, 1.35, 0.85), energy=160.0, size=1.2, color=(1.0, 0.97, 0.93))

    return scene_meta(
        slot=(0.0, 1.42, top_z + 0.001),
        placement="floor",
        camera=P.camera_cfg(lens=50.0, margin=1.35, elevation_offset=4.0),
        exposure=0.5,
        description="Home office desk with monitor, window, warm lamp and Australian GPOs",
    )
