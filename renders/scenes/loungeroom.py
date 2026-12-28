"""Australian loungeroom with summer-Christmas touches (no snow, no fireplace)."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 5.0, 4.2, 2.65
    P.room(scene, width=width, depth=depth, height=height, floor_colour=P.TIMBER["spotted_gum"], wall_colour="#E8E2D7", floor_reflect=0.25)
    P.skirting(scene, width, depth)

    back_y = depth / 2.0 - 0.01
    # Big double-hung window with sunny garden view; exterior midday light.
    P.window(location=(-1.35, back_y, 1.5), size=(1.5, 1.25), name="LoungeWindow", view="garden")
    # Western red cedar venetian blind, half raised (classic Australian).
    blind_mat = P.M("BlindCedar", "#B98B55", roughness=0.55, family="wood")
    for i in range(6):
        bu.box(f"Venetian_{i}", (1.46, 0.045, 0.008), (-1.35, back_y - 0.07, 1.86 - i * 0.028), rotation=(math.radians(-28), 0, 0), material=blind_mat)
    bu.box("VenetianHead", (1.52, 0.06, 0.03), (-1.35, back_y - 0.06, 1.93), material=blind_mat)

    # Pale timber floor rug.
    rug = P.bump_material("LoungeRug", "#D6CBB8", roughness=0.95, scale=35.0, strength=0.25, distance=0.004, family="carpet")
    bu.box("LoungeRug", (2.6, 1.9, 0.012), (0.0, 0.2, 0.007), material=rug)

    # Lounge suite: 3-seater with cushions, facing towards camera from the back wall area.
    linen = P.M("LoungeFabric", "#8A9A93", roughness=0.9, sheen=0.3, family="fabric")
    linen_dark = P.M("LoungeFabricDark", "#6E7E78", roughness=0.9, sheen=0.3, family="fabric")
    legs = P.M("LoungeLegs", "#3B2E25", roughness=0.5, family="wood")
    for i, x in enumerate((-1.05, 0.0, 1.05)):
        bu.box(f"SofaBase_{i}", (1.02, 0.92, 0.22), (x, 0.6, 0.26), material=linen_dark, bevel=0.06)
        bu.box(f"SofaSeat_{i}", (0.96, 0.82, 0.16), (x, 0.56, 0.45), material=linen, bevel=0.06)
        bu.box(f"SofaBack_{i}", (0.96, 0.22, 0.55), (x, 0.98, 0.72), (math.radians(-10), 0, 0), linen, bevel=0.06)
    bu.box("SofaArmL", (0.2, 0.96, 0.5), (-1.62, 0.6, 0.52), material=linen_dark, bevel=0.07)
    bu.box("SofaArmR", (0.2, 0.96, 0.5), (1.62, 0.6, 0.52), material=linen_dark, bevel=0.07)
    for x in (-1.55, 1.55):
        for y in (0.2, 1.0):
            bu.cylinder(f"SofaLeg_{x}_{y}", 0.025, 0.14, (x, y, 0.07), material=legs, segments=12)
    # Cushions: eucalyptus green, ochre and a summer-print one.
    for x, col, ang in ((-0.95, "#C9773F", 0.15), (0.85, "#3F6B5C", -0.1), (0.35, "#E9D9B7", 0.06)):
        bu.box(f"Cushion_{x}", (0.4, 0.12, 0.4), (x, 0.72, 0.66), (math.radians(-14), math.radians(ang * 40), 0), P.M(f"Cushion_{col}", col, roughness=0.9, sheen=0.4, family="fabric"), bevel=0.08)

    # Coffee table on the rug with summer fruit bowl and a magazine.
    table_top = P.bump_material("CoffeeTableTop", "#8C5E3A", roughness=0.4, scale=10.0, direction="X", strength=0.15, distortion=2.5, noise_detail=4.0, distance=0.002, family="wood")
    bu.box("CoffeeTop", (1.05, 0.6, 0.035), (0.0, -0.55, 0.4), material=table_top, bevel=0.015)
    for x in (-0.45, 0.45):
        for y in (-0.8, -0.3):
            bu.cylinder(f"CoffeeLeg_{x}_{y}", 0.02, 0.39, (x, y, 0.195), material=legs, segments=12)
    # Bowl of mangoes and plums (summer fruit).
    bowl = P.M("FruitBowl", "#D9D2C4", roughness=0.4)
    bu.cylinder("FruitBowl", 0.14, 0.055, (0.18, -0.55, 0.445), material=bowl, segments=28, radius2=0.1)
    fruit_cols = ["#E2A93B", "#C4452E", "#E2A93B", "#6B3A5B", "#D98A2B"]
    positions = [(0.18, -0.55, 0.47), (0.11, -0.6, 0.47), (0.24, -0.58, 0.47), (0.15, -0.49, 0.47), (0.22, -0.5, 0.47)]
    for i, (fx, fy, fz) in enumerate(positions):
        bu.sphere(f"Fruit_{i}", 0.045, (fx, fy, fz), material=P.M(f"Fruit_{fruit_cols[i]}", fruit_cols[i], roughness=0.45), scale=(0.8, 1.1, 0.9))
    bu.box("Magazine", (0.24, 0.3, 0.012), (-0.28, -0.55, 0.425), rotation=(0, 0, 0.22), material=P.M("MagazineCover", "#D9D2C4", roughness=0.6), bevel=0.002)
    bu.box("MagazineCoverStripe", (0.2, 0.05, 0.002), (-0.28, -0.575, 0.432), rotation=(0, 0, 0.22), material=P.M("MagazineStripe", "#C4452E", roughness=0.6))

    # TV unit / sideboard on the right with eucalyptus Christmas arrangement (summer Christmas!).
    side_top_z = 0.72
    side_mat = P.bump_material("Sideboard", "#B58B5E", roughness=0.42, scale=8.0, direction="Z", strength=0.16, distortion=2.0, noise_detail=4.0, distance=0.002, family="wood")
    bu.box("Sideboard", (1.5, 0.42, side_top_z), (1.55, 1.55, side_top_z / 2), material=side_mat, bevel=0.015)
    bu.box("SideboardDoorL", (0.68, 0.02, 0.52), (1.2, 1.335, 0.42), material=P.M("SidePanel", "#C9A57A", roughness=0.5, family="wood"), bevel=0.01)
    bu.box("SideboardDoorR", (0.68, 0.02, 0.52), (1.9, 1.335, 0.42), material=P.M("SidePanel", "#C9A57A", roughness=0.5, family="wood"), bevel=0.01)
    for x in (1.45, 1.65):
        bu.cylinder(f"SideHandle_{x}", 0.01, 0.09, (x, 1.32, 0.5), rotation=(0, math.radians(90), 0), material=P.M("BrassHandle", "#B08A4A", roughness=0.3, metallic=0.8), segments=12)
    # TV on sideboard against the back wall.
    bu.box("TV_Stand", (0.5, 0.18, 0.03), (1.55, 1.62, side_top_z + 0.015), material=P.M("TVStand", "#22252A", roughness=0.4), bevel=0.008)
    bu.box("TV_Neck", (0.06, 0.05, 0.16), (1.55, 1.65, side_top_z + 0.1), material=P.M("TVStand", "#22252A", roughness=0.4))
    bu.box("TV_Body", (1.18, 0.045, 0.68), (1.55, 1.68, side_top_z + 0.52), material=P.M("TVBody", "#16181B", roughness=0.35), bevel=0.012)
    bu.box("TV_Screen", (1.12, 0.004, 0.62), (1.55, 1.655, side_top_z + 0.52), material=P.M("TVScreen", "#101A22", roughness=0.08, coat=0.6))

    # Vase of WA Christmas tree / eucalyptus branches with red flowering gum (summer).
    vase_mat = P.M("Vase", "#3F6B5C", roughness=0.25, coat=0.4)
    bu.cylinder("Vase", 0.085, 0.24, (2.05, 1.5, side_top_z + 0.12), material=vase_mat, segments=24, radius2=0.05)
    r = bu.rng(77)
    for i in range(7):
        ang = i * 0.9
        h = 0.34 + r.random() * 0.14
        stem_x = 2.05 + math.sin(ang) * 0.09
        stem_y = 1.5 + math.cos(ang) * 0.05
        bu.cylinder(f"GumStem_{i}", 0.006, h, (stem_x, stem_y, side_top_z + 0.26 + h / 2), rotation=(math.cos(ang) * 0.25, math.sin(ang) * 0.25, 0), material=P.M("GumStem", "#6B5A3F", roughness=0.8, family="bark"), segments=8)
        bu.sphere(f"GumBloom_{i}", 0.035, (stem_x + math.sin(ang) * 0.07, stem_y + math.cos(ang) * 0.05, side_top_z + 0.26 + h), material=P.M("RedFloweringGum", "#C43A2E", roughness=0.8), scale=(1.1, 1.1, 0.8))
        bu.sphere(f"GumLeaf_{i}", 0.03, (stem_x - math.sin(ang) * 0.05, stem_y - 0.03, side_top_z + 0.26 + h * 0.7), material=P.M("GumLeaf", "#7E9B6B", roughness=0.7, family="leaves"), scale=(0.6, 1.4, 0.9))

    # Native wreath on the wall above the sideboard (eucalyptus + red gum blossoms, NOT northern-hemisphere holly/pine).
    wreath_c = (0.35, back_y - 0.05, 1.72)
    for i in range(16):
        a = i * 2 * math.pi / 16
        leaf = bu.sphere(f"WreathLeaf_{i}", 0.065, (wreath_c[0] + math.cos(a) * 0.22, wreath_c[1], wreath_c[2] + math.sin(a) * 0.22), material=P.M("GumLeaf", "#7E9B6B", roughness=0.7, family="leaves"), scale=(0.65, 0.4, 1.3))
        leaf.rotation_euler = (0.0, a, 0.0)
        if i % 5 == 0:
            bu.sphere(f"WreathBloom_{i}", 0.035, (wreath_c[0] + math.cos(a + 0.3) * 0.24, wreath_c[1] - 0.02, wreath_c[2] + math.sin(a + 0.3) * 0.24), material=P.M("RedFloweringGum", "#C43A2E", roughness=0.8), scale=(1.1, 0.9, 1.1))

    # Potted native plant in the corner and a floor lamp.
    P.plant_pot(location=(-2.15, 1.55, 0.0), scale=1.35, pot_colour="#C97B5A", name="CornerPlant", seed=5)
    bu.cylinder("FloorLampBase", 0.14, 0.025, (-1.9, 0.4, 0.013), material=P.M("LampBase", "#2B2D31", roughness=0.4, metallic=0.5), segments=24)
    bu.cylinder("FloorLampPole", 0.014, 1.5, (-1.9, 0.4, 0.76), material=P.M("LampBase", "#2B2D31", roughness=0.4, metallic=0.5), segments=12)
    bu.cylinder("FloorLampShade", 0.16, 0.24, (-1.9, 0.4, 1.62), material=P.M("LampShade", "#E9DFC9", roughness=0.8, alpha=0.9, family="fabric"), segments=24, radius2=0.13)
    bu.point_light("FloorLampBulb", location=(-1.9, 0.4, 1.56), energy=22.0, color=(1.0, 0.8, 0.55), radius=0.05)

    # Australian fittings: double 240V GPOs with switches and a light switch on the back wall.
    P.gpo(location=(0.35, back_y, 1.05), name="GPO_Lounge")
    P.gpo(location=(-0.2, back_y, 1.05), name="GPO_Lounge2")
    P.light_switch(location=(2.2, back_y, 1.15), name="LightSwitch_Lounge")
    # LED strip under the TV unit (cool white).
    bu.box("TVLED", (1.3, 0.02, 0.02), (1.55, 1.32, side_top_z - 0.04), material=P.E("TVLEDGlow", "#DDEEFF", 3.0))

    P.scene_world(scene, colour=(0.045, 0.05, 0.06, 1.0), strength=0.7, hdri="interior", hdri_strength=0.28)
    bu.area_light("LoungeWindowFill", location=(-1.35, 1.2, 1.65), target=(0.0, 1.2, 0.85), energy=230.0, size=1.4, color=(0.95, 0.97, 1.0), temperature=5600)
    bu.area_light("LoungeCeilingKey", location=(0.6, 0.3, 2.45), target=(0.4, 1.5, 0.85), energy=140.0, size=1.6, color=(1.0, 0.93, 0.84), temperature=4000)
    bu.area_light("LoungeShelfRim", location=(0.4, 2.05, 2.1), target=(0.35, 1.7, 0.9), energy=95.0, size=0.8, color=(1.0, 0.92, 0.82))

    return scene_meta(
        slot=(1.55, 1.50, side_top_z + 0.001),
        placement="floor",
        wall=(0.35, back_y, 1.05),
        camera=P.camera_cfg(lens=42.0, margin=1.4, elevation_offset=4.0),
        exposure=-0.1,
        description="Australian loungeroom with summer-Christmas eucalyptus arrangement, GPOs and veneitian blind",
    )
