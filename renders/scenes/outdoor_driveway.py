"""Australian suburban driveway: brick-veneer home facade, concrete drive and a 4WD."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _house_facade(scene: bpy.types.Scene):
    """Brick veneer facade with a Colorbond roof, garage door and front entry."""
    wall_col = P.COLORBOND["surfmist"]
    brick = P.bump_material("DrivewayBrick", "#A1604B", roughness=0.85, scale=26.0, strength=0.4, distance=0.004, noise_detail=5.0, family="brick")
    render = P.M("DrivewayRender", "#DCD6C8", roughness=0.85, family="plaster_paint")
    P.weatherboard_wall("HouseUpper", (9.4, 0.14, 2.6), (0.0, 3.1, 2.75), colour=wall_col)
    # Brick veneer lower storey with rendered garage.
    bu.box("HouseBrickWallLeft", (2.7, 0.16, 2.15), (-3.35, 3.08, 1.05), material=brick, bevel=0.01)
    bu.box("HouseBrickWallCentre", (2.16, 0.16, 2.15), (0.15, 3.08, 1.05), material=brick, bevel=0.01)
    bu.box("HouseBrickWallRight", (0.56, 0.16, 2.15), (4.42, 3.08, 1.05), material=brick, bevel=0.01)
    bu.box("HouseRenderBand", (2.16, 0.18, 0.55), (0.15, 3.07, 1.72), material=render, bevel=0.012)
    # Window with aluminium frame and Colorbond awning on the left.
    P.window(location=(-3.35, 3.0, 1.32), size=(1.7, 1.25), name="HouseWindow", view="suburban", frame_colour="#D7D9DB")
    bu.box("HouseAwning", (2.0, 0.62, 0.04), (-3.35, 2.76, 2.06), (math.radians(14), 0, 0), P.M("HouseAwning", P.COLORBOND["manor_red"], roughness=0.5, metallic=0.3, family="metal_painted"), bevel=0.01)
    # Panel-lift Colorbond garage door with glazed top panel.
    garage_col = P.COLORBOND["surfmist"]
    bu.box("GarageDoor", (2.62, 0.1, 2.12), (-1.52, 2.96, 1.06), material=P.M("GarageDoor", garage_col, roughness=0.45, metallic=0.2, family="metal_painted"), bevel=0.015)
    for i in range(4):
        bu.box(f"GaragePanel_{i}", (2.44, 0.025, 0.44), (-1.52, 2.9, 0.3 + i * 0.52), material=P.M(f"GaragePanel_{i}", "#E9E4D9", roughness=0.5, metallic=0.15), bevel=0.01)
    bu.box("GarageWindow", (1.55, 0.02, 0.26), (-1.52, 2.885, 1.72), material=P.M("GarageWindow", "#6C8FA3", roughness=0.1, coat=0.5), bevel=0.01)
    # Front door with sidelight and a Colorbond porch with brick pier.
    bu.box("FrontDoor", (0.95, 0.08, 2.05), (0.35, 2.98, 1.03), material=P.M("FrontDoor", "#2C4A3E", roughness=0.45), bevel=0.015)
    bu.box("FrontSidelight", (0.3, 0.05, 2.0), (1.02, 2.98, 1.0), material=P.M("FrontSidelight", "#8FAEB9", roughness=0.08, coat=0.5))
    bu.box("FrontDoorHandle", (0.035, 0.05, 0.18), (0.72, 2.92, 1.05), material=P.M("FrontHandle", "#B08A4A", roughness=0.25, metallic=0.85), bevel=0.01)
    bu.box("PorchSlab", (2.4, 1.5, 0.12), (0.4, 2.35, 0.06), material=P.M("PorchConcrete", "#B8B2A7", roughness=0.8, family="concrete"), bevel=0.01)
    bu.box("PorchPier", (0.32, 0.32, 2.3), (1.38, 1.72, 1.16), material=brick, bevel=0.012)
    bu.box("PorchRoof", (3.2, 2.0, 0.07), (0.4, 2.1, 2.42), (math.radians(8), 0, 0), P.M("PorchRoof", P.COLORBOND["surfmist"], roughness=0.45, metallic=0.25, family="metal_painted"), bevel=0.02)
    # Main Colorbond roof line and gutter.
    roof_mat = P.M("HouseRoof", P.COLORBOND["monument"], roughness=0.45, metallic=0.35, family="metal_painted")
    bu.box("HouseRoof", (10.2, 6.4, 0.14), (0.0, 5.2, 4.35), (math.radians(19), 0, 0), roof_mat, bevel=0.02)
    bu.box("HouseFascia", (9.6, 0.05, 0.2), (0.0, 3.0, 4.02), material=P.M("HouseFascia", "#EAE7E0", roughness=0.4, metallic=0.2, family="metal_painted"))
    bu.box("HouseGutter", (9.65, 0.12, 0.1), (0.0, 2.97, 3.9), material=P.M("HouseGutter", "#EAE7E0", roughness=0.4, metallic=0.35, family="metal_painted"))
    bu.cylinder("HouseDownpipe", 0.04, 3.85, (-4.62, 2.98, 1.95), material=P.M("HouseDownpipe", P.COLORBOND["surfmist"], roughness=0.4, metallic=0.3, family="metal_painted"), segments=14)
    # Outdoor air-conditioning unit beside the garage wall and meter box.
    ac_col = P.M("AirCon", "#DFDDD7", roughness=0.5)
    bu.box("AirConUnit", (0.88, 0.34, 0.66), (2.65, 2.82, 2.55), material=ac_col, bevel=0.03)
    bu.cylinder("AirConFan", 0.25, 0.03, (2.5, 2.64, 2.55), (math.radians(90), 0, 0), P.M("AirConFan", "#25282B", roughness=0.6), segments=24)
    bu.box("MeterBox", (0.3, 0.1, 0.42), (3.35, 2.97, 1.55), material=P.M("MeterBox", "#D6D2C6", roughness=0.5), bevel=0.015)
    # Solar panels on the roof (very Australian).
    panel = P.M("SolarPanel", "#1E2D45", roughness=0.1, coat=0.7)
    for i in range(4):
        bu.box(f"SolarPanel_{i}", (1.45, 0.95, 0.035), (-2.8 + i * 1.8, 4.3, 4.61), (math.radians(19), 0, 0), panel)
    # Front garden bed with native shrubs and a planter box.
    P.gpo(location=(1.65, 2.98, 0.55), name="GPO_Porch")


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "midday", sun_scale=1.0, sky_scale=1.0)

    # Lawn strip, concrete driveway and nature strip/road beyond.
    P.grass_plane(scene, size=(26.0, 22.0), location=(0.0, 4.0, 0.0), colour="#6F8E4B", name="DrivewayLawn")
    concrete = P.bump_material("DrivewayConcrete", "#BDB7AB", roughness=0.85, scale=14.0, strength=0.2, distance=0.003, noise_detail=5.0, family="concrete")
    bu.box("DrivewaySlab", (3.6, 6.0, 0.04), (-1.52, -0.1, 0.012), material=concrete)
    for i in range(4):
        bu.box(f"DrivewayJoint_{i}", (3.62, 0.015, 0.008), (-1.52, -2.7 + i * 1.5, 0.031), material=P.M("DrivewayJoint", "#8A857B", roughness=0.9))
    # Path from the front door to the kerb.
    bu.box("FrontPath", (1.15, 5.4, 0.035), (0.4, -0.35, 0.011), material=P.M("FrontPath", "#C8C1B4", roughness=0.85, family="concrete"))
    # Road, kerb and gutter.
    bu.box("Kerb", (26.0, 0.16, 0.12), (0.0, -4.6, 0.06), material=P.M("Kerb", "#B3ADA2", roughness=0.85, family="concrete"), bevel=0.02)
    bu.box("Road", (26.0, 8.0, 0.03), (0.0, -8.6, 0.0), material=P.M("Road", "#4A4C4F", roughness=0.9, family="asphalt"))
    for i in range(7):
        bu.box(f"RoadDash_{i}", (0.9, 0.09, 0.005), (-9.0 + i * 3.0, -8.6, 0.018), material=P.M("RoadLine", "#E8E4D8", roughness=0.7, family="asphalt"))

    _house_facade(scene)

    # 4WD parked in the driveway (Australian white 4WD wagon with bullbar).
    P.car_4wd(location=(-1.52, -1.5, 0.032), rotation=(0, 0, math.radians(180)), colour=P.AUSSIE_CAR["white"], name="Driveway4WD", length=4.9, width=1.9, height=1.85, bullbar=True, tray="wagon")
    # Second car parked on the street.
    P.car_4wd(location=(6.4, -7.4, 0.0), rotation=(0, 0, math.radians(90)), colour=P.AUSSIE_CAR["silver"], name="StreetCar", length=4.4, width=1.8, height=1.5, bullbar=False, tray="hatch")

    # Letterbox, wheelie bins and front garden.
    post = P.M("LetterboxPost", "#6E5A44", roughness=0.7, family="wood")
    bu.cylinder("LetterboxPost", 0.035, 1.08, (-2.55, -3.3, 0.54), material=post, segments=12)
    bu.box("Letterbox", (0.4, 0.3, 0.22), (-2.55, -3.3, 1.18), material=P.M("Letterbox", P.COLORBOND["manor_red"], roughness=0.5, metallic=0.2, family="metal_painted"), bevel=0.03)
    bu.box("LetterboxSlot", (0.24, 0.02, 0.025), (-2.55, -3.44, 1.2), material=P.M("LetterboxSlot", "#111214", roughness=0.8, family="metal_painted"))
    # Wheelie bins out for bin day (red lid general waste, yellow lid recycling — Australian bin colours).
    for i, (x, col) in enumerate(((1.9, "#C8322B"), (2.45, "#E4B93F"))):
        bu.box(f"WheelieBinBody_{i}", (0.46, 0.52, 0.86), (x, -3.1, 0.47), material=P.M(f"WheelieBin_{i}", "#2E5A3C", roughness=0.65, family="plastic_matte"), bevel=0.04)
        bu.box(f"WheelieBinLid_{i}", (0.5, 0.56, 0.06), (x, -3.1, 0.92), material=P.M(f"WheelieBinLid_{i}", col, roughness=0.55, family="plastic_matte"), bevel=0.025)
        bu.cylinder(f"WheelieBinWheel_{i}", 0.09, 0.04, (x - 0.24, -2.86, 0.08), (math.radians(90), 0, 0), P.M("BinWheel", "#17181A", roughness=0.85), segments=16)
        bu.cylinder(f"WheelieBinWheel2_{i}", 0.09, 0.04, (x + 0.24, -2.86, 0.08), (math.radians(90), 0, 0), P.M("BinWheel", "#17181A", roughness=0.85), segments=16)

    # Native front garden bed with mulch, shrubs and gum trees.
    mulch = P.bump_material("GardenMulch", "#5D4432", roughness=0.95, scale=20.0, strength=0.4, distance=0.01, noise_detail=6.0, family="gravel")
    bu.box("GardenBedLeft", (2.4, 1.0, 0.06), (-3.4, 2.3, 0.03), material=mulch, bevel=0.03)
    bu.box("GardenBedRight", (1.3, 1.1, 0.06), (3.4, 2.2, 0.03), material=mulch, bevel=0.03)
    shade_cols = ["#5F7A48", "#74895A", "#4F6B40"]
    for i, (x, y, r) in enumerate(((-4.0, 2.3, 0.42), (-3.2, 2.2, 0.32), (-2.6, 2.35, 0.28), (3.3, 2.2, 0.38), (3.8, 2.3, 0.3))):
        bu.sphere(f"FrontShrub_{i}", r, (x, y, r * 0.6), material=P.M(f"FrontShrub_{i}", shade_cols[i % 3], roughness=0.85, family="leaves"), segments=16, rings=10, scale=(1.25, 0.85, 0.75))
    P.eucalypt(location=(-6.5, 5.5, 0.0), height=11.0, seed=3, name="DrivewayGumA", spread=3.2)
    P.eucalypt(location=(7.0, 6.2, 0.0), height=12.0, seed=7, name="DrivewayGumB", spread=3.4)
    P.eucalypt(location=(11.5, 3.2, 0.0), height=9.5, seed=11, name="NeighbourGum", spread=2.8)

    # Colorbond side fence and a soft fill for the house facade.
    P.colorbond_fence(scene, x0=-10.0, x1=-5.6, y=2.0, height=1.9, colour=P.COLORBOND["basalt"], name="SideFence")
    bu.area_light("DrivewayFacadeFill", location=(-3.0, -3.5, 4.0), target=(-0.6, 2.0, 1.2), energy=180.0, size=5.0, color=(1.0, 0.96, 0.9), temperature=5800)

    return scene_meta(
        slot=(-1.52, -1.8, 1.52),
        placement="floor",
        wall=(-1.52, 3.0, 1.9),
        camera=P.camera_cfg(lens=36.0, margin=1.45, elevation_offset=6.0),
        exposure=env["exposure"] + 0.05,
        description="Australian brick-veneer suburban driveway with Colorbond garage door, white 4WD, wheelie bins and gum trees",
    )
