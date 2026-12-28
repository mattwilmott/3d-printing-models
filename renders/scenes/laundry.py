"""Australian laundry with trough, front-loader washing machine and GPO."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 3.2, 3.0, 2.55
    P.room(scene, width=width, depth=depth, height=height, floor_colour="#B4ADA1", wall_colour="#E4E6E1", floor_reflect=0.25)
    back_y = depth / 2.0 - 0.01

    # Floor tiles (practical Australian laundry vinyl/tile).
    tile = P.M("LaundryTile", "#C9C3B6", roughness=0.32, family="tile")
    for i in range(6):
        for j in range(5):
            bu.box(f"FloorTile_{i}_{j}", (0.52, 0.58, 0.004), (-1.3 + i * 0.54, -1.2 + j * 0.6, 0.004), material=tile)

    # Laundry trough cabinet on the left: laminate top, stainless trough with gooseneck tap.
    top_z = 0.9
    cabinet = P.bump_material("LaundryCabinet", "#C9B892", roughness=0.5, scale=18.0, strength=0.06, distance=0.001, family="wood")
    bu.box("TroughCabinet", (1.1, 0.58, 0.84), (-0.9, back_y - 0.31, 0.42), material=cabinet, bevel=0.012)
    bu.box("TroughTop", (1.14, 0.62, 0.04), (-0.9, back_y - 0.31, top_z - 0.02), material=P.M("TroughTop", "#D8D2C4", roughness=0.4, family="concrete"), bevel=0.012)
    # Stainless steel trough inset (classic Australian laundry "tub").
    stainless = P.M("Stainless", "#B9BEC2", roughness=0.22, metallic=0.9, family="metal_brushed")
    bu.box("TroughBasin", (0.5, 0.42, 0.06), (-0.78, back_y - 0.35, top_z + 0.02), material=stainless, bevel=0.02)
    bu.box("TroughBasinInset", (0.44, 0.36, 0.005), (-0.78, back_y - 0.35, top_z + 0.051), material=P.M("TroughInset", "#8E969B", roughness=0.25, metallic=0.85, family="metal_brushed"))
    chrome = P.M("Chrome", "#C9CFD3", roughness=0.12, metallic=0.95, family="metal_brushed")
    bu.cylinder("TroughTapBase", 0.022, 0.05, (-0.78, back_y - 0.12, top_z + 0.025), material=chrome, segments=18)
    bu.cylinder("TroughTapNeck", 0.016, 0.24, (-0.78, back_y - 0.12, top_z + 0.15), material=chrome, segments=18)
    bu.cylinder("TroughTapSpout", 0.016, 0.16, (-0.78, back_y - 0.17, top_z + 0.26), rotation=(math.radians(100), 0, 0), material=chrome, segments=18)
    bu.cylinder("TroughTapLever", 0.01, 0.09, (-0.71, back_y - 0.12, top_z + 0.1), rotation=(0, math.radians(90), 0), material=chrome, segments=12)

    # Front-loader washing machine beside the trough, on a rubber mat with a hose to the GPO.
    bu.box("WasherMat", (0.68, 0.68, 0.02), (0.15, back_y - 0.42, 0.012), material=P.M("WasherMat", "#3F4448", roughness=0.9, family="rubber"))
    washer_body = P.M("WasherBody", "#EDEBE6", roughness=0.28, coat=0.3)
    bu.box("WasherBody", (0.6, 0.62, 0.86), (0.15, back_y - 0.44, 0.45), material=washer_body, bevel=0.02)
    bu.box("WasherPanel", (0.6, 0.02, 0.16), (0.15, back_y - 0.76, 0.8), material=P.M("WasherPanel", "#D9D6D0", roughness=0.3), bevel=0.01)
    bu.cylinder("WasherDial", 0.04, 0.03, (0.02, back_y - 0.775, 0.82), rotation=(math.radians(90), 0, 0), material=P.M("WasherDial", "#2B2D30", roughness=0.35), segments=24)
    bu.box("WasherDisplay", (0.16, 0.004, 0.05), (0.24, back_y - 0.775, 0.82), material=P.E("WasherDisplay", "#3A8F8A", 1.4))
    bu.torus("WasherDoorRing", 0.2, 0.035, (0.15, back_y - 0.77, 0.44), rotation=(math.radians(90), 0, 0), material=P.M("WasherRing", "#C7CCD0", roughness=0.25, metallic=0.6), major_segments=36, minor_segments=10)
    bu.cylinder("WasherDoorGlass", 0.18, 0.02, (0.15, back_y - 0.77, 0.44), rotation=(math.radians(90), 0, 0), material=P.M("WasherGlass", "#26343A", roughness=0.05, coat=0.7), segments=36)
    # Laundry sink hose and washing machine hose to GPO tap.
    bu.cylinder("WasherHose", 0.012, 0.45, (0.42, back_y - 0.16, 0.7), rotation=(math.radians(18), math.radians(24), 0), material=P.M("Hose", "#33383C", roughness=0.6), segments=10)

    # Wall cabinet above the trough and a peg rail with high-vis and shopping bags.
    bu.box("WallCabinet", (1.0, 0.35, 0.62), (-0.9, back_y - 0.185, 1.85), material=P.M("WallCabinet", "#EFEDE8", roughness=0.45, family="wood"), bevel=0.012)
    bu.box("WallCabinetDoor1", (0.47, 0.02, 0.56), (-1.16, back_y - 0.37, 1.85), material=P.M("WallCabinetDoor", "#E3E0D9", roughness=0.4, family="wood"), bevel=0.008)
    bu.box("WallCabinetDoor2", (0.47, 0.02, 0.56), (-0.64, back_y - 0.37, 1.85), material=P.M("WallCabinetDoor", "#E3E0D9", roughness=0.4, family="wood"), bevel=0.008)
    bu.cylinder("CabinetHandle1", 0.008, 0.1, (-0.94, back_y - 0.39, 1.72), material=chrome, segments=10)
    bu.cylinder("CabinetHandle2", 0.008, 0.1, (-0.86, back_y - 0.39, 1.72), material=chrome, segments=10)

    # Peg rail with high-vis vest, cap and tote bag (Aussie laundry staple).
    bu.box("PegRail", (0.9, 0.03, 0.08), (0.85, back_y - 0.02, 1.55), material=P.M("PegRail", "#B58B5E", roughness=0.5, family="wood"))
    for i in range(4):
        bu.cylinder(f"Peg_{i}", 0.012, 0.05, (0.55 + i * 0.2, back_y - 0.055, 1.55), rotation=(math.radians(90), 0, 0), material=P.M("Peg", "#8C6A45", roughness=0.5, family="wood"), segments=10)
    hivis = P.M("HiVis", "#E4E84A", roughness=0.65, sheen=0.2, family="fabric")
    bu.box("HiVisVest", (0.34, 0.05, 0.46), (0.55, back_y - 0.09, 1.27), material=hivis, bevel=0.02)
    bu.box("HiVisStripe1", (0.34, 0.055, 0.03), (0.55, back_y - 0.095, 1.34), material=P.M("Reflective", "#D9DEDE", roughness=0.3, metallic=0.4))
    bu.box("HiVisStripe2", (0.34, 0.055, 0.03), (0.55, back_y - 0.095, 1.2), material=P.M("Reflective", "#D9DEDE", roughness=0.3, metallic=0.4))
    bu.box("ToteBag", (0.32, 0.08, 0.36), (1.1, back_y - 0.1, 1.28), material=P.M("ToteBag", "#7E9B8F", roughness=0.85, family="fabric"), bevel=0.03)

    # Australian GPOs with switches on the wall above the trough and behind the washer.
    P.gpo(location=(-0.72, back_y, 1.35), name="GPO_Laundry")
    P.gpo(location=(0.15, back_y, 1.35), name="GPO_LaundryWasher")
    P.light_switch(location=(1.25, back_y, 1.35), name="LightSwitch_Laundry")

    # Door to the backyard with a pet flap on the right wall, and a bucket/mop in the corner.
    bu.box("BackDoor", (0.85, 0.04, 2.05), (1.2, back_y - 0.03, 1.025), material=P.M("BackDoor", "#EFEDE8", roughness=0.45), bevel=0.01)
    bu.box("BackDoorGlass", (0.5, 0.05, 0.7), (1.2, back_y - 0.055, 1.55), material=P.M("BackDoorGlass", "#BFD6DE", roughness=0.05, alpha=0.45))
    bu.cylinder("DoorHandle", 0.02, 0.05, (0.86, back_y - 0.08, 1.0), rotation=(math.radians(90), 0, 0), material=chrome, segments=14)
    bu.cylinder("Bucket", 0.14, 0.3, (1.32, back_y - 0.5, 0.15), material=P.M("Bucket", "#3F7FB5", roughness=0.45), segments=24, radius2=0.11)
    bu.cylinder("MopHandle", 0.012, 1.3, (1.38, back_y - 0.32, 0.68), rotation=(0, math.radians(-8), 0), material=P.M("MopHandle", "#B58B5E", roughness=0.6), segments=10)
    P.plant_pot(location=(-1.42, 0.9, 0.0), scale=0.9, pot_colour="#C9B892", name="LaundryPlant", seed=21)

    P.scene_world(scene, colour=(0.05, 0.06, 0.07, 1.0), strength=0.7, hdri="interior", hdri_strength=0.28)
    bu.area_light("LaundryKey", location=(-0.2, 0.4, 2.4), target=(-0.2, 1.2, 0.85), energy=170.0, size=1.5, color=(0.98, 0.98, 1.0), temperature=5600)
    bu.area_light("LaundryWindowFill", location=(1.2, 1.1, 1.9), target=(0.3, 1.2, 0.95), energy=105.0, size=0.8, color=(0.94, 0.97, 1.0))
    bu.area_light("LaundryRim", location=(-0.6, 2.0, 2.0), target=(-0.2, 1.3, 0.95), energy=70.0, size=0.9, color=(1.0, 0.95, 0.88))

    return scene_meta(
        slot=(-0.4, back_y - 0.35, top_z + 0.001),
        placement="floor",
        wall=(-0.72, back_y, 1.22),
        camera=P.camera_cfg(lens=38.0, margin=1.4, elevation_offset=4.0),
        exposure=-0.1,
        description="Australian laundry with stainless trough, front-loader and wall GPOs with switches",
    )
