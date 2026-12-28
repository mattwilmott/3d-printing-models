"""Australian racetrack pit lane: kerbs, barriers, grandstand and race control."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _kerb(scene: bpy.types.Scene):
    red = P.M("KerbRed", "#C9322B", roughness=0.55, family="concrete")
    white = P.M("KerbWhite", "#EEEDE7", roughness=0.55, family="concrete")
    parts = []
    segments = 12
    for i in range(segments):
        y = -3.6 + i * 0.62
        parts.append(bu.box(f"Kerb_{i}", (0.42, 0.6, 0.09), (-1.9, y, 0.045), material=red if i % 2 == 0 else white, bevel=0.02))
    return bu.join("RacingKerb", parts)


def _tyre_wall(name: str, location, count: int = 6, colours=("#C8322B", "#EDEBE4")):
    parent = bu.new_empty(name, location=location, size=0.3)
    rubber = P.M("TyreWall", "#1B1C1D", roughness=0.9, family="rubber")
    paint_a = P.M("TyrePaintA", colours[0], roughness=0.7)
    paint_b = P.M("TyrePaintB", colours[1], roughness=0.7)
    for i in range(count):
        for row in range(2):
            tyre = bu.cylinder(f"{name}_Tyre_{i}_{row}", 0.32, 0.24, (0.0, -1.5 + i * 0.64, 0.24 + row * 0.56), rotation=(math.radians(90), 0, 0), material=rubber, segments=22, bevel=0.05)
            tyre.parent = parent
            band = bu.cylinder(f"{name}_Band_{i}_{row}", 0.325, 0.12, (0.0, -1.5 + i * 0.64, 0.24 + row * 0.56), rotation=(math.radians(90), 0, 0), material=paint_a if (i + row) % 2 == 0 else paint_b, segments=22)
            band.parent = parent
    return parent


def _grandstand(location=(0.0, 9.5, 0.0)):
    parent = bu.new_empty("Grandstand", location=location, size=0.5)
    concrete = P.M("StandConcrete", "#B6B2A9", roughness=0.85, family="concrete")
    steel = P.M("StandSteel", "#4B5055", roughness=0.4, metallic=0.6, family="metal_brushed")
    roof_mat = P.M("StandRoof", P.COLORBOND["deep_ocean"], roughness=0.45, metallic=0.4, family="metal_painted")
    crowd_cols = ["#C8322B", "#2A4E6B", "#E4B93F", "#EDEBE4", "#5F7A48", "#D9782D"]
    tiers = 6
    for t in range(tiers):
        y = t * 0.75
        z = 0.4 + t * 0.45
        slab = bu.box(f"GrandstandTier_{t}", (20.0, 0.85, 0.42), (0, y, z), material=concrete, bevel=0.02)
        slab.parent = parent
        # Seats and simplified spectators.
        for i in range(22):
            x = -9.2 + i * 0.86
            if t < 4 and (i * 7 + t * 3) % 5 in (0, 2):
                col = crowd_cols[(i + t * 2) % len(crowd_cols)]
                body = bu.box(f"Spectator_{t}_{i}", (0.32, 0.24, 0.52), (x, y - 0.18, z + 0.47), material=P.M(f"Spectator_{col}", col, roughness=0.85, family="fabric"), bevel=0.08)
                body.parent = parent
                head = bu.sphere(f"SpectatorHead_{t}_{i}", 0.11, (x, y - 0.18, z + 0.82), material=P.M("Skin", "#D9A57E", roughness=0.8), segments=12, rings=8)
                head.parent = parent
            seat = bu.box(f"StandSeat_{t}_{i}", (0.42, 0.36, 0.08), (x, y + 0.08, z + 0.26), material=steel, bevel=0.015)
            seat.parent = parent
    # Roof canopy on steel columns.
    roof = bu.box("GrandstandRoof", (21.0, 6.2, 0.16), (0, 1.9, 4.6), (math.radians(-4), 0, 0), roof_mat, bevel=0.03)
    roof.parent = parent
    for x in (-10.2, -5.1, 0.0, 5.1, 10.2):
        col = bu.box(f"GrandstandColumn_{x}", (0.18, 0.18, 4.5), (x, 4.6, 2.25), material=steel, bevel=0.02)
        col.parent = parent
    return parent


def _race_control(location=(-12.5, 9.0, 0.0)):
    parent = bu.new_empty("RaceControl", location=location, size=0.5)
    wall = P.M("ControlCladding", P.COLORBOND["surfmist"], roughness=0.6, family="metal_painted")
    glass = P.M("ControlGlass", "#3B6D8C", roughness=0.05, metallic=0.3, coat=0.8)
    roof = P.M("ControlRoof", P.COLORBOND["monument"], roughness=0.5, metallic=0.3, family="metal_painted")
    parts = [
        bu.box("ControlTower", (3.4, 3.0, 4.6), (0, 0, 2.3), material=wall, bevel=0.04),
        bu.box("ControlGlazing", (3.5, 3.1, 1.2), (0, -0.05, 4.15), material=glass, bevel=0.03),
        bu.box("ControlRoof", (3.9, 3.5, 0.22), (0, 0, 4.85), material=roof, bevel=0.04),
        bu.cylinder("ControlMast", 0.04, 2.4, (1.2, 0.8, 6.0), material=P.M("MastSteel", "#8E9397", roughness=0.35, metallic=0.8, family="metal_brushed"), segments=10),
    ]
    for o in parts:
        o.parent = parent
    return parent


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "golden_hour", sun_scale=0.9, sky_scale=1.05)

    # Hotmix track surface with painted edge line and pit lane concrete.
    asphalt = P.bump_material("TrackAsphalt", "#2E3033", roughness=0.78, scale=90.0, strength=0.35, wave=False, noise_detail=5.0, distance=0.006, family="asphalt")
    bu.plane("TrackSurface", (60.0, 18.0), (0.0, 0.0, 0.0), material=asphalt)
    bu.plane("PitLaneConcrete", (60.0, 4.5), (0.0, -1.2, 0.005), material=P.bump_material("PitConcrete", "#8B8C8A", roughness=0.82, scale=35.0, strength=0.3, wave=False, noise_detail=4.0, distance=0.004, family="concrete"))
    # White track edge line and painted pit boxes.
    paint = P.M("TrackPaint", "#EDEBE4", roughness=0.55)
    bu.box("TrackEdgeLine", (60.0, 0.12, 0.008), (0.0, 1.05, 0.008), material=paint)
    for i in range(8):
        bu.box(f"PitBox_{i}", (0.08, 2.6, 0.008), (-6.0 + i * 1.9, -1.2, 0.012), material=paint)
    bu.box("PitBoxTop", (15.2, 0.08, 0.008), (0.65, 0.1, 0.012), material=paint)

    # Run-off grass and red/white kerb on the track side.
    P.grass_plane(scene, size=(60.0, 12.0), location=(0.0, -9.5, 0.002), colour="#78924F", name="RunoffGrass")
    P.grass_plane(scene, size=(60.0, 12.0), location=(0.0, 12.0, 0.002), colour="#78924F", name="InfieldGrass")
    _kerb(scene)

    # Pit wall with timing stand and tyre wall on the inside of the corner.
    concrete = P.M("PitWallConcrete", "#C6C1B6", roughness=0.78, family="concrete")
    bu.box("PitWall", (26.0, 0.28, 0.95), (0.0, -0.55, 0.475), material=concrete, bevel=0.02)
    bu.box("PitWallTop", (26.0, 0.34, 0.1), (0.0, -0.55, 1.0), material=P.M("PitWallCap", P.COLORBOND["deep_ocean"], roughness=0.5, metallic=0.3, family="metal_painted"), bevel=0.02)
    bu.box("PitWallStripe", (26.0, 0.29, 0.12), (0.0, -0.56, 0.62), material=P.M("PitWallStripe", "#C8322B", roughness=0.55))
    # Timing gantry / start lights over the pit lane.
    steel = P.M("GantrySteel", "#3F4449", roughness=0.4, metallic=0.7, family="metal_brushed")
    for x in (-2.4, 2.4):
        bu.box(f"GantryPost_{x}", (0.16, 0.16, 4.9), (x, 0.65, 2.45), material=steel, bevel=0.02)
    bu.box("GantryBeam", (5.0, 0.26, 0.3), (0.0, 0.65, 4.7), material=steel, bevel=0.03)
    for i in range(5):
        col = "#C8322B" if i < 3 else "#3A3D40"
        bu.sphere(f"StartLight_{i}", 0.11, (-0.68 + i * 0.34, 0.48, 4.68), material=P.emissive_material(f"StartLight_{i}", col, 5.0 if i < 3 else 0.1), segments=14, rings=8)
    # Pit board with generic team name and race number.
    board_mat = P.M("PitBoard", "#1F4E3D", roughness=0.55, family="plastic_matte")
    bu.box("PitBoard", (2.2, 0.08, 1.1), (1.75, 0.25, 3.65), material=board_mat, bevel=0.03)
    bu.text_object("PitBoardText", "LAP 24", size=0.34, location=(0.95, 0.16, 3.68), rotation=(math.radians(90), 0, 0), material=P.M("PitBoardText", "#EDEBE4", roughness=0.6, family="plastic_matte"))

    _tyre_wall("TyreWallCorner", location=(4.6, 2.35, 0.0), count=6)
    _grandstand(location=(0.0, 8.4, 0.0))
    _race_control(location=(-11.0, 7.2, 0.0))

    # A couple of parked race cars (generic open-wheeler-derived silhouettes) in the pit lane.
    for i, (x, y, col) in enumerate(((-5.6, -2.4, "#C8322B"), (7.2, -2.5, "#E4B93F"))):
        body = P.M(f"RaceCar_{i}", col, roughness=0.25, metallic=0.25, coat=0.8, family="metal_painted")
        carbon = P.M("RaceCarbon", "#1A1C1E", roughness=0.4, metallic=0.2, family="plastic_matte")
        bu.box(f"RaceCarBody_{i}", (2.5, 0.7, 0.34), (x, y, 0.42), material=body, bevel=0.1)
        bu.box(f"RaceCarNose_{i}", (1.0, 0.32, 0.16), (x + 1.6, y, 0.28), material=body, bevel=0.05)
        bu.box(f"RaceCarWingF_{i}", (0.34, 1.5, 0.08), (x + 2.2, y, 0.18), material=carbon, bevel=0.02)
        bu.box(f"RaceCarWingR_{i}", (0.36, 1.35, 0.16), (x - 1.45, y, 0.72), material=carbon, bevel=0.02)
        bu.box(f"RaceCarCockpit_{i}", (0.7, 0.42, 0.22), (x - 0.1, y, 0.62), material=carbon, bevel=0.08)
        bu.box(f"RaceCarHalo_{i}", (0.12, 0.5, 0.06), (x + 0.25, y, 0.78), material=carbon, bevel=0.02)
        for ax in (x + 1.45, x - 1.25):
            for side in (-0.78, 0.78):
                bu.cylinder(f"RaceCarWheel_{i}_{ax:.1f}_{side}", 0.34, 0.3, (ax, y + side, 0.34), (math.radians(90), 0, 0), P.M("SlickTyre", "#161718", roughness=0.85, family="rubber"), segments=24, bevel=0.05)

    # Pit garage facade behind the lane.
    garage_wall = P.M("PitBuilding", P.COLORBOND["monument"], roughness=0.5, metallic=0.25, family="metal_painted")
    bu.box("PitBuilding", (30.0, 3.0, 4.2), (0.0, -5.5, 2.1), material=garage_wall, bevel=0.03)
    bu.box("PitBuildingFascia", (30.0, 0.2, 0.55), (0.0, -3.95, 4.35), material=P.M("PitFascia", P.COLORBOND["surfmist"], roughness=0.5, family="metal_painted"), bevel=0.03)
    for i in range(5):
        x = -12.0 + i * 6.0
        bu.box(f"PitGarageDoor_{i}", (4.2, 0.08, 3.1), (x, -3.97, 1.6), material=P.M(f"PitDoor_{i}", "#23272B" if i % 2 else "#2E3237", roughness=0.6), bevel=0.03)
        bu.box(f"PitGarageLight_{i}", (3.2, 0.05, 0.12), (x, -4.0, 3.35), material=P.emissive_material(f"PitLight_{i}", "#F4F6F2", 3.0))

    # Australian gum trees behind the grandstand and outfield.
    for i, (x, y, h, seed) in enumerate(((-9.0, 15.0, 11.0, 3), (-2.0, 17.0, 13.0, 7), (7.5, 16.0, 12.0, 11), (14.0, 14.0, 9.5, 17), (-18.0, 13.0, 10.0, 19))):
        P.eucalypt(location=(x, y, 0.0), height=h, seed=seed, name=f"TrackGum_{i}", spread=h * 0.36)

    # Pit lane light pools.
    for i, x in enumerate((-6.0, 0.0, 6.0)):
        bu.area_light(f"PitLamp_{i}", location=(x, -2.2, 4.0), target=(x, 0.2, 0.6), energy=300.0, size=1.4, color=(0.95, 0.97, 1.0), temperature=6000)
    bu.area_light("GoldenFill", location=(-3.5, -4.0, 3.0), target=(0.0, 0.3, 0.8), energy=380.0, size=3.2, color=(1.0, 0.88, 0.74), temperature=4200)

    return scene_meta(
        slot=(0.0, 0.45, 0.008),
        placement="floor",
        wall=(-1.85, 2.6, 1.25),
        camera=P.camera_cfg(lens=40.0, margin=1.45, elevation_offset=5.0),
        exposure=env["exposure"] + 0.25,
        description="Australian racetrack pit lane at golden hour with kerbs, tyre wall, gantry and grandstand",
    )
