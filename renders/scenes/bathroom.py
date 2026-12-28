"""Australian bathroom with tiled wall, vanity, tapware and 240V GPO."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _tile_wall(name: str, size, location, tile: float = 0.3, colour: str = "#E9E6DF", grout: str = "#BFB9AE"):
    """Tiled wall slab facing -Y (front face at y = location[1])."""
    w, h = size
    mat = P.M(f"{name}_Tile_{colour}", colour, roughness=0.18, coat=0.35, family="tile")
    grout_mat = P.M(f"{name}_Grout", grout, roughness=0.85)
    parts = [bu.box(f"{name}_Backing", (w, 0.03, h), (0.0, 0.015, 0.0), material=grout_mat)]
    cols = max(1, int(round(w / tile)))
    rows = max(1, int(round(h / tile)))
    tw = w / cols
    th = h / rows
    for i in range(cols):
        for j in range(rows):
            x = -w / 2 + tw * (i + 0.5)
            z = -h / 2 + th * (j + 0.5)
            parts.append(bu.box(f"{name}_T_{i}_{j}", (tw - 0.004, 0.012, th - 0.004), (x, -0.006, z), material=mat, bevel=0.0015))
    joined = bu.join(name, parts)
    joined.location = location
    return joined


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 3.2, 3.0, 2.55
    P.room(scene, width=width, depth=depth, height=height, floor_colour="#B7B2A8", wall_colour="#D7E2E4", floor_reflect=0.35)
    P.skirting(scene, width, depth)

    back_y = depth / 2.0 - 0.01
    # Large format floor tiles and a tiled feature wall behind the vanity.
    floor_tile = P.M("BathFloorTile", "#A9A49A", roughness=0.2, coat=0.3, family="tile")
    for i in range(5):
        for j in range(4):
            bu.box(f"FloorTile_{i}_{j}", (0.62, 0.72, 0.004), (-1.3 + i * 0.65, -1.05 + j * 0.72, 0.004), material=floor_tile)
    # Bathroom wall tiling: lower half / full height tiling to 2.1 m.
    _tile_wall("BathTiles", (width, 2.15), (0.0, back_y - 0.005, 1.075), tile=0.3, colour="#E6E2D9")
    # Painted wall above the tiles.
    bu.box("BathWallUpper", (width, 0.02, height - 2.15), (0.0, back_y, 2.15 + (height - 2.15) / 2), material=P.M("BathWallPaint", "#C9D8D8", roughness=0.85, family="plaster_paint"))

    # Vanity unit: floating oak cabinet with stone top and above-counter basin.
    top_z = 0.85
    oak = P.bump_material("VanityOak", P.TIMBER["spotted_gum"], roughness=0.42, scale=9.0, direction="X", strength=0.16, distortion=2.2, noise_detail=4.0, distance=0.002, family="wood")
    bu.box("VanityCabinet", (1.5, 0.48, 0.46), (0.0, back_y - 0.26, top_z - 0.055 - 0.23), material=oak, bevel=0.015)
    bu.box("VanityDrawerLine", (1.42, 0.012, 0.012), (0.0, back_y - 0.505, top_z - 0.18), material=P.M("DrawerGap", "#2B2620", roughness=0.8))
    stone = P.bump_material("VanityStone", "#E7E4DD", roughness=0.22, scale=45.0, strength=0.05, distance=0.001, family="concrete")
    bu.box("VanityTop", (1.56, 0.52, 0.04), (0.0, back_y - 0.27, top_z - 0.02), material=stone, bevel=0.012)
    # Basin (vessel style, matte white ceramic).
    ceramic = P.M("BasinCeramic", "#F4F2EE", roughness=0.12, coat=0.5)
    bu.cylinder("Basin", 0.2, 0.13, (0.0, back_y - 0.28, top_z + 0.065), material=ceramic, segments=40, radius2=0.17)
    bu.cylinder("BasinWater", 0.16, 0.004, (0.0, back_y - 0.28, top_z + 0.125), material=P.M("BasinWater", "#BFD6DF", roughness=0.05))
    # Basin mixer tapware (chrome).
    chrome = P.M("Chrome", "#C9CFD3", roughness=0.12, metallic=0.95)
    bu.cylinder("TapBase", 0.022, 0.16, (0.0, back_y - 0.07, top_z + 0.08), material=chrome, segments=20)
    bu.cylinder("TapSpout", 0.016, 0.16, (0.0, back_y - 0.15, top_z + 0.17), rotation=(math.radians(90), 0, 0), material=chrome, segments=20)
    bu.cylinder("TapLever", 0.01, 0.09, (0.05, back_y - 0.07, top_z + 0.17), rotation=(0, math.radians(90), 0), material=chrome, segments=14)
    # Toothbrush cup, soap dispenser, soap dish, folded towel.
    bu.cylinder("ToothCup", 0.035, 0.1, (-0.48, back_y - 0.3, top_z + 0.05), material=P.M("CupSage", "#8FA8A0", roughness=0.3, coat=0.3), segments=20)
    for i in range(2):
        bu.cylinder(f"Toothbrush_{i}", 0.006, 0.17, (-0.49 + i * 0.025, back_y - 0.3, top_z + 0.14), rotation=(0.15 * (i - 0.5), 0.1, 0), material=P.M("Toothbrush", ["#3F7FB5", "#D97A2E"][i], roughness=0.4), segments=10)
    bu.cylinder("SoapPumpBottle", 0.04, 0.16, (0.55, back_y - 0.3, top_z + 0.08), material=P.M("SoapBottle", "#D9B46A", roughness=0.25, coat=0.3), segments=20)
    bu.cylinder("SoapPumpNozzle", 0.008, 0.05, (0.55, back_y - 0.3, top_z + 0.18), material=chrome, segments=10)
    bu.box("SoapDish", (0.12, 0.08, 0.02), (0.3, back_y - 0.28, top_z + 0.012), material=ceramic, bevel=0.006)

    # Mirror cabinet with shaving light on the tiled wall, above the vanity.
    bu.box("MirrorCabinet", (0.95, 0.13, 0.78), (0.0, back_y - 0.07, 1.62), material=P.M("MirrorCabinet", "#F1EFEA", roughness=0.4), bevel=0.01)
    bu.box("MirrorGlass", (0.9, 0.004, 0.73), (0.0, back_y - 0.138, 1.62), material=P.M("Mirror", "#C8D7DD", roughness=0.03, metallic=0.95, coat=0.8))
    bu.box("MirrorLightBar", (0.8, 0.04, 0.03), (0.0, back_y - 0.15, 2.04), material=P.E("MirrorLight", "#FFF1DA", 4.0))

    # Australian GPO next to the mirror (IP-rated bathroom GPO with switch) and light switch.
    P.gpo(location=(-0.78, back_y, 1.32), name="GPO_Bathroom")
    P.gpo(location=(-0.78, back_y, 1.42), name="GPO_Bathroom2")
    P.light_switch(location=(0.95, back_y, 1.32), name="LightSwitch_Bathroom")

    # Shower recess at the left: glass screen, tiled floor, shower head on rail.
    bu.box("ShowerBase", (0.95, 1.1, 0.04), (-1.05, 1.1, 0.03), material=P.M("ShowerBase", "#EFEDE8", roughness=0.3), bevel=0.01)
    bu.box("ShowerGlass", (0.016, 1.15, 2.0), (-0.56, 1.0, 1.03), material=P.M("ShowerGlass", "#CFE0E4", roughness=0.04, transmission=0.8, alpha=0.22))
    bu.box("ShowerFrame", (0.03, 0.03, 2.02), (-0.56, 0.42, 1.03), material=chrome)
    bu.cylinder("ShowerRail", 0.012, 0.85, (-1.45, 1.55, 1.55), material=chrome, segments=14)
    bu.cylinder("ShowerHead", 0.09, 0.03, (-1.35, 1.5, 1.98), rotation=(0, math.radians(55), 0), material=chrome, segments=24, radius2=0.05)

    # Framed print (Australian native botanical) and a bath mat.
    bu.box("PrintFrame", (0.42, 0.03, 0.55), (1.15, back_y - 0.03, 1.65), material=P.M("FrameTimber", "#4A3728", roughness=0.6))
    bu.box("PrintPaper", (0.36, 0.004, 0.49), (1.15, back_y - 0.048, 1.65), material=P.M("PrintPaper", "#F1EDE2", roughness=0.8))
    bu.box("PrintLeaf", (0.09, 0.002, 0.3), (1.14, back_y - 0.052, 1.63), rotation=(0, 0, 0.3), material=P.M("PrintLeaf", "#6E8C60", roughness=0.7))
    bu.box("BathMat", (0.7, 0.45, 0.02), (0.0, 0.8, 0.012), material=P.bump_material("BathMat", "#B7C9C2", roughness=0.95, scale=55.0, strength=0.35, distance=0.005, family="fabric"), bevel=0.01)

    # Towel rail on the right wall with towels.
    bu.cylinder("TowelRail", 0.012, 0.7, (1.53, 0.45, 1.25), rotation=(math.radians(90), 0, 0), material=chrome, segments=14)
    towel_cols = ["#D9C2A2", "#6E8C93"]
    for i, col in enumerate(towel_cols):
        bu.box(f"Towel_{i}", (0.08, 0.36, 0.6), (1.5 - i * 0.035, 0.45, 1.08), material=P.bump_material(f"Towel_{col}", col, roughness=0.95, scale=80.0, strength=0.4, distance=0.004, family="fabric"), bevel=0.025)

    # Lighting: bright mirror light, soft ceiling light, window fill from none (internal bathroom).
    P.scene_world(scene, colour=(0.05, 0.06, 0.07, 1.0), strength=0.7, hdri="interior", hdri_strength=0.3)
    bu.area_light("MirrorGlow", location=(0.0, back_y - 0.2, 2.0), target=(0.0, back_y - 0.35, 1.0), energy=110.0, size=0.8, color=(1.0, 0.95, 0.88), temperature=4200)
    bu.area_light("BathCeiling", location=(0.0, 0.2, 2.45), target=(0.0, 1.2, 0.9), energy=170.0, size=1.5, color=(0.96, 0.98, 1.0), temperature=5600)
    bu.area_light("BathRim", location=(0.6, 1.9, 1.85), target=(0.0, 1.6, 1.0), energy=75.0, size=0.8, color=(0.9, 0.95, 1.0))

    return scene_meta(
        slot=(0.0, back_y - 0.3, top_z + 0.001),
        placement="floor",
        wall=(-0.78, back_y, 1.25),
        camera=P.camera_cfg(lens=42.0, margin=1.38, elevation_offset=3.0),
        exposure=-0.15,
        description="Australian bathroom with tiled wall, vanity, chrome tapware, mirror cabinet and 240V GPOs",
    )
