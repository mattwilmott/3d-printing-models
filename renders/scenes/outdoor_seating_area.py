"""Undercover Australian outdoor seating area: timber deck, pergola, BBQ and backyard."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _pergola_and_house(scene: bpy.types.Scene):
    """Weatherboard house wall with a Colorbond-lined undercover alfresco and timber pergola."""
    house_col = P.COLORBOND["surfmist"]
    trim = "#EAE7E0"
    P.weatherboard_wall("AlfrescoHouseWall", (7.4, 0.12, 2.9), (0.0, 3.0, 1.45), colour=house_col)
    # Brick plinth at the base of the weatherboards (classic Australian brick veneer).
    brick = P.bump_material("AlfrescoBrick", "#9C5D4A", roughness=0.85, scale=22.0, strength=0.35, distance=0.004, noise_detail=5.0, family="brick")
    bu.box("AlfrescoBrickPlinth", (7.4, 0.1, 0.42), (0.0, 2.92, 0.21), material=brick, bevel=0.012)
    # Corner posts and beams, Colorbond fascia and corrugated iron roof over the deck.
    post = P.M("AlfrescoPost", P.TIMBER["merbau"], roughness=0.55, family="wood")
    beam = P.M("AlfrescoBeam", P.TIMBER["merbau"], roughness=0.55, family="wood")
    for x in (-2.9, 2.9):
        bu.box(f"AlfrescoPost_{x}", (0.12, 0.12, 2.55), (x, 0.25, 1.3), material=post, bevel=0.015)
    bu.box("AlfrescoBeamFront", (6.1, 0.14, 0.2), (0.0, 0.25, 2.62), material=beam, bevel=0.015)
    bu.box("AlfrescoBeamBack", (6.1, 0.14, 0.2), (0.0, 2.8, 2.62), material=beam, bevel=0.015)
    for x in (-2.9, -1.45, 0.0, 1.45, 2.9):
        bu.box(f"AlfrescoRafter_{x}", (0.07, 2.75, 0.11), (x, 1.52, 2.68), material=beam, bevel=0.01)
    # Corrugated Colorbond roof (sloping gently toward the yard).
    roof_col = P.COLORBOND["manor_red"]
    roof_mat = P.bump_material("AlfrescoRoof", roof_col, roughness=0.45, metallic=0.35, scale=55.0, strength=0.3, distance=0.004, direction="Y", family="metal_painted")
    bu.box("AlfrescoRoof", (6.5, 3.2, 0.035), (0.0, 1.45, 2.82), (math.radians(5), 0, 0), roof_mat)
    bu.box("AlfrescoFascia", (6.55, 0.04, 0.16), (0.0, -0.12, 2.72), material=P.M("AlfrescoFascia", "#EAE7E0", roughness=0.45, metallic=0.25, family="metal_painted"))
    bu.box("AlfrescoGutter", (6.6, 0.1, 0.09), (0.0, -0.16, 2.62), material=P.M("AlfrescoGutter", "#EAE7E0", roughness=0.4, metallic=0.35, family="metal_painted"))
    # Downpipe at the right post.
    bu.cylinder("AlfrescoDownpipe", 0.035, 2.6, (3.02, 0.12, 1.3), material=P.M("AlfrescoDownpipe", P.COLORBOND["surfmist"], roughness=0.4, metallic=0.3, family="metal_painted"), segments=14)
    # Sliding stacker door wall (large glass opening to the loungeroom) on the house wall.
    glass = P.M("AlfrescoGlass", "#7FA2B4", roughness=0.05, coat=0.7)
    frame_mat = P.M("AlfrescoFrame", "#3B3E42", roughness=0.35, metallic=0.5, family="metal_painted")
    bu.box("AlfrescoDoorFrame", (3.1, 0.08, 2.25), (-0.7, 2.92, 1.18), material=frame_mat, bevel=0.015)
    for i in range(3):
        bu.box(f"AlfrescoDoorGlass_{i}", (0.94, 0.02, 2.05), (-1.68 + i * 0.98, 2.87, 1.16), material=glass)
    # Double power point and light switch on the wall beside the door (240V Australian fitting).
    P.gpo(location=(1.45, 2.94, 0.58), name="GPO_Alfresco")
    P.light_switch(location=(2.1, 2.94, 1.25), name="LightSwitch_Alfresco")

    # Outdoor ceiling fan with light under the alfresco roof (iconic Australian).
    fan_mat = P.M("OutdoorFan", "#2E3135", roughness=0.4, metallic=0.3, family="plastic_matte")
    bu.cylinder("FanRod", 0.02, 0.42, (0.0, 1.45, 2.48), material=fan_mat, segments=12)
    bu.cylinder("FanMotor", 0.13, 0.12, (0.0, 1.45, 2.25), material=fan_mat, segments=24, bevel=0.02)
    for i in range(4):
        angle = i * math.pi / 2
        blade = bu.box(f"FanBlade_{i}", (0.72, 0.15, 0.015), (math.cos(angle) * 0.42, 1.45 + math.sin(angle) * 0.42, 2.24), (0, 0, angle), P.M("FanBlade", P.TIMBER["merbau"], roughness=0.5, family="wood"), bevel=0.03)
        blade.scale = (1.0, 1.0, 1.0)
    bu.cylinder("FanLight", 0.11, 0.09, (0.0, 1.45, 2.15), material=P.E("FanLightGlow", "#FFE8C4", 5.0), segments=20)
    bu.point_light("FanLightBulb", location=(0.0, 1.45, 2.06), energy=45.0, color=(1.0, 0.85, 0.64), radius=0.08)


def _outdoor_furniture():
    """Timber outdoor dining table, six chairs and a centrepiece."""
    timber = P.bump_material("OutdoorTableTimber", P.TIMBER["merbau"], roughness=0.55, scale=9.0, direction="X", strength=0.2, distortion=2.0, noise_detail=4.0, distance=0.002, family="wood")
    frame = P.M("OutdoorFurnitureFrame", "#2B2D30", roughness=0.45, metallic=0.4, family="metal_painted")
    table_x, table_y, top_z = 0.0, 0.35, 0.75 + 0.07
    bu.box("OutdoorTableTop", (1.95, 0.98, 0.055), (table_x, table_y, top_z - 0.0275), material=timber, bevel=0.015)
    for sx in (-0.82, 0.82):
        for sy in (-0.38, 0.38):
            bu.box(f"OutdoorTableLeg_{sx}_{sy}", (0.07, 0.07, top_z - 0.055), (table_x + sx, table_y + sy, (top_z - 0.055) / 2), material=frame, bevel=0.01)
    bu.box("OutdoorTableStretcher", (1.7, 0.05, 0.06), (table_x, table_y, 0.18), material=frame, bevel=0.01)

    # Six chairs (three a side).
    for i, offset in enumerate((-0.68, 0.0, 0.68)):
        for side in (-1, 1):
            cy = table_y + side * 0.72
            bu.box(f"ChairSeat_{i}_{side}", (0.46, 0.44, 0.045), (table_x + offset, cy, 0.45), material=timber, bevel=0.02)
            back_y = cy + side * 0.2
            bu.box(f"ChairBack_{i}_{side}", (0.46, 0.045, 0.42), (table_x + offset, back_y, 0.70), (math.radians(side * -8), 0, 0), timber, bevel=0.015)
            for lx in (-0.19, 0.19):
                bu.box(f"ChairLegF_{i}_{side}_{lx}", (0.035, 0.035, 0.43), (table_x + offset + lx, cy - side * 0.18, 0.215), material=frame, bevel=0.008)
                bu.box(f"ChairLegB_{i}_{side}_{lx}", (0.035, 0.035, 0.85), (table_x + offset + lx, back_y, 0.425), material=frame, bevel=0.008)

    # Centrepiece: esky on the deck, a fruit platter and drinks on the table.
    bu.cylinder("Platter", 0.2, 0.025, (table_x, table_y, top_z + 0.012), material=P.M("Platter", "#E5DED0", roughness=0.35), segments=28)
    for i, (dx, dy, col) in enumerate(((-0.07, 0.03, "#D9A441"), (0.06, -0.02, "#C4472E"), (0.0, 0.07, "#7A9B4F"), (-0.05, -0.07, "#E2B24A"), (0.09, 0.06, "#C4472E"))):
        bu.sphere(f"PlatterFruit_{i}", 0.038, (table_x + dx, table_y + dy, top_z + 0.05), material=P.M(f"PlatterFruit_{i}", col, roughness=0.5), segments=14, rings=9)
    for i in range(3):
        bu.cylinder(f"Stubby_{i}", 0.032, 0.14, (table_x - 0.6 + i * 0.55, table_y + 0.25, top_z + 0.07), material=P.M("StubbyGlass", "#6B4A2A", roughness=0.15, coat=0.5), segments=16)
    bu.cylinder("WaterJug", 0.075, 0.24, (table_x + 0.45, table_y - 0.18, top_z + 0.12), material=P.M("WaterJug", "#B9D3DA", roughness=0.12, coat=0.4, alpha=0.75), segments=20, radius2=0.06)
    return table_x, table_y, top_z


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "golden_hour", sun_scale=1.0, sky_scale=1.25)

    # Lawn and garden beyond the deck, with a Colorbond fence and gum trees.
    P.grass_plane(scene, size=(26.0, 24.0), location=(0.0, 6.0, 0.0), colour="#6E8C4A", name="AlfrescoLawn")
    P.timber_deck(scene, size=(6.2, 2.9), location=(0.0, 1.55, 0.0), colour=P.TIMBER["merbau"], plank_width=0.095, direction="x", name="AlfrescoDeck")
    P.paving_plane(scene, size=(2.2, 6.0), location=(4.1, 1.4, 0.004), colour="#B5ADA2", name="AlfrescoPath", tile=0.5)
    _pergola_and_house(scene)
    table_x, table_y, top_z = _outdoor_furniture()

    # BBQ on the deck, esky and potted natives.
    P.bbq(location=(-2.2, 0.75, 0.0), rotation=(0, 0, math.radians(28)), name="AlfrescoBBQ")
    P.esky(location=(2.3, 0.35, 0.0), rotation=(0, 0, math.radians(-15)), colour="#2F7DB5", name="AlfrescoEsky")
    P.plant_pot(location=(-2.6, 1.25, 0.01), scale=1.35, pot_colour="#B5694B", name="DeckGumPot", seed=4)
    P.plant_pot(location=(2.65, 1.3, 0.01), scale=1.1, pot_colour="#C9B79E", name="DeckPot", seed=9)

    # Yard beyond the deck: Hills hoist, garden bed, fence and eucalypts.
    P.hills_hoist(location=(3.4, 4.4, 0.0), scale=1.05, seed=5)
    P.colorbond_fence(scene, x0=-11.0, x1=11.0, y=7.4, height=1.95, colour=P.COLORBOND["basalt"], name="AlfrescoFence")
    shade_cols = ["#5F7A48", "#74895A", "#4F6B40"]
    for i, x in enumerate((-3.9, -2.4, -0.8, 0.7, 2.2, 3.8)):
        r = 0.34 + (i % 3) * 0.06
        bu.sphere(f"AlfrescoShrub_{i}", r, (x, 5.6, r * 0.55), material=P.M(f"AlfrescoShrub_{i}", shade_cols[i % 3], roughness=0.85, family="leaves"), segments=16, rings=10, scale=(1.2, 0.85, 0.75))
    P.eucalypt(location=(-5.2, 9.5, 0.0), height=10.0, seed=3, name="AlfrescoGumA", spread=3.0)
    P.eucalypt(location=(4.8, 10.2, 0.0), height=11.5, seed=7, name="AlfrescoGumB", spread=3.3)
    P.eucalypt(location=(-0.5, 12.0, 0.0), height=12.5, seed=11, name="AlfrescoGumC", spread=3.4)

    # Warm undercover lighting: downlights and soft golden-hour fill.
    for x in (-1.6, 1.6):
        bu.cylinder(f"Downlight_{x}", 0.075, 0.02, (x, 1.45, 2.64), material=P.E(f"DownlightGlow_{x}", "#FFE9C8", 5.0), segments=18)
        bu.point_light(f"DownlightBulb_{x}", location=(x, 1.45, 2.56), energy=28.0, color=(1.0, 0.86, 0.68), radius=0.06)
    bu.area_light("AlfrescoKey", location=(0.0, 2.4, 2.45), target=(0.0, 0.5, 0.85), energy=170.0, size=2.4, color=(1.0, 0.93, 0.84), temperature=4300)
    bu.area_light("AlfrescoFrontFill", location=(-1.5, -2.0, 2.0), target=(0.0, 0.8, 0.85), energy=110.0, size=3.0, color=(1.0, 0.94, 0.88), temperature=5200)

    return scene_meta(
        slot=(table_x, table_y, top_z + 0.001),
        placement="floor",
        wall=(1.45, 2.9, 1.15),
        camera=P.camera_cfg(lens=40.0, margin=1.42, elevation_offset=5.0),
        exposure=env["exposure"] + 0.85,
        description="Undercover Australian alfresco deck with pergola, outdoor dining, BBQ, Hills hoist and gum trees at golden hour",
    )
