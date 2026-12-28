"""Australian Colorbond garden shed scene with timber potting bench and tools."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _shed(scene: bpy.types.Scene):
    """Colorbond corrugated garden shed with open doorway and timber frame."""
    wall_col = P.COLORBOND["manor_red"]
    trim = P.COLORBOND["surfmist"]
    base = P.M("ShedBase", "#A8A296", roughness=0.85, family="concrete")
    # Shed floor slab, back wall and side walls (front left open for the camera).
    bu.box("ShedSlab", (4.4, 3.4, 0.1), (0.0, 2.0, 0.05), material=base, bevel=0.01)
    P.corrugated_wall("ShedWallBack", (4.4, 0.05, 2.5), (0.0, 3.68, 1.35), colour=wall_col)
    P.corrugated_wall("ShedWallLeft", (0.05, 3.4, 2.5), (-2.18, 2.0, 1.35), colour=wall_col)
    P.corrugated_wall("ShedWallRight", (0.05, 3.4, 2.5), (2.18, 2.0, 1.35), colour=wall_col)
    # Front gable wall with a wide doorway.
    P.corrugated_wall("ShedFrontLeft", (0.9, 0.05, 2.5), (-1.75, 0.32, 1.35), colour=wall_col)
    P.corrugated_wall("ShedFrontRight", (0.9, 0.05, 2.5), (1.75, 0.32, 1.35), colour=wall_col)
    P.corrugated_wall("ShedFrontLintel", (2.7, 0.05, 0.55), (0.0, 0.32, 2.28), colour=wall_col)
    # Fibre-cement barge boards and corrugated roof pitch.
    roof_col = P.COLORBOND["monument"]
    bu.box("ShedRoofLeft", (2.5, 3.9, 0.05), (-1.08, 2.0, 2.86), (0, math.radians(-16), 0), P.M("ShedRoofL", roof_col, roughness=0.45, metallic=0.4, family="metal_painted"), bevel=0.01)
    bu.box("ShedRoofRight", (2.5, 3.9, 0.05), (1.08, 2.0, 2.86), (0, math.radians(16), 0), P.M("ShedRoofR", roof_col, roughness=0.45, metallic=0.4, family="metal_painted"), bevel=0.01)
    bu.box("ShedRidgeCap", (0.18, 3.96, 0.07), (0.0, 2.0, 3.2), material=P.M("ShedRidge", trim, roughness=0.45, metallic=0.35, family="metal_painted"), bevel=0.02)
    # Timber door frame and fascia.
    timber = P.M("ShedTimber", P.TIMBER["pine"], roughness=0.65, family="wood")
    for x in (-1.32, 1.32):
        bu.box(f"ShedDoorJamb_{x}", (0.09, 0.12, 2.1), (x, 0.32, 1.15), material=timber, bevel=0.01)
    bu.box("ShedDoorHead", (2.8, 0.12, 0.09), (0.0, 0.32, 2.13), material=timber, bevel=0.01)
    # Open sliding door parked to the right externally, on a top track.
    P.corrugated_wall("ShedDoorOpen", (1.25, 0.035, 1.95), (2.05, 0.06, 1.02), colour=P.COLORBOND["manor_red"])
    bu.box("ShedDoorTrack", (3.9, 0.05, 0.05), (0.55, 0.02, 2.04), material=P.M("ShedTrack", "#9EA3A7", roughness=0.3, metallic=0.85))
    bu.box("ShedGableFront", (4.4, 0.06, 0.55), (0.0, 0.32, 2.9), material=P.M("ShedGable", wall_col, roughness=0.5, metallic=0.3, family="metal_painted"))


def _potting_bench(scene: bpy.types.Scene):
    """Treated pine potting bench along the back wall with terracotta pots."""
    top_z = 0.92
    timber = P.bump_material("PottingBenchTimber", P.TIMBER["pine"], roughness=0.55, scale=9.0, direction="X", strength=0.22, distortion=2.2, noise_detail=4.0, distance=0.002, family="wood")
    frame = P.M("PottingBenchFrame", "#4A4037", roughness=0.6)
    bu.box("PottingBenchTop", (2.6, 0.72, 0.05), (0.0, 3.26, top_z - 0.025), material=timber, bevel=0.012)
    for sx in (-1.22, 1.22):
        for sy in (2.96, 3.56):
            bu.box(f"PottingBenchLeg_{sx}_{sy}", (0.07, 0.07, top_z - 0.05), (sx, sy, (top_z - 0.05) / 2), material=frame, bevel=0.008)
    bu.box("PottingBenchShelf", (2.5, 0.66, 0.035), (0.0, 3.26, 0.3), material=timber, bevel=0.008)
    # Terracotta pots, seed trays, watering can, potting mix bag.
    pot = P.M("Terracotta", "#C06E4A", roughness=0.8, family="tile")
    for i, (x, s) in enumerate(((-1.05, 1.0), (-0.78, 0.75), (1.08, 0.9), (0.82, 0.65))):
        bu.cylinder(f"TerracottaPot_{i}", 0.09 * s, 0.14 * s, (x, 3.2 + (i % 2) * 0.18, top_z + 0.07 * s), material=pot, segments=20, radius2=0.065 * s, bevel=0.01)
        bu.cylinder(f"PotRim_{i}", 0.098 * s, 0.03 * s, (x, 3.2 + (i % 2) * 0.18, top_z + 0.13 * s), material=pot, segments=20, bevel=0.008)
    bu.box("SeedTray", (0.42, 0.3, 0.06), (-0.35, 3.15, top_z + 0.03), material=P.M("SeedTray", "#26292C", roughness=0.6), bevel=0.012)
    for i in range(3):
        bu.sphere(f"Seedling_{i}", 0.06, (-0.5 + i * 0.14, 3.15, top_z + 0.1), material=P.M("Seedling", "#5F8A45", roughness=0.8), segments=10, rings=7, scale=(1.0, 0.9, 1.0))
    # Watering can.
    can_mat = P.M("WateringCan", "#3F7C8C", roughness=0.4, metallic=0.4)
    bu.cylinder("WateringCanBody", 0.1, 0.22, (0.45, 3.1, top_z + 0.11), material=can_mat, segments=22, bevel=0.015)
    bu.cylinder("WateringCanSpout", 0.02, 0.34, (0.64, 3.1, top_z + 0.16), rotation=(0, math.radians(52), 0), material=can_mat, segments=12)
    bu.cylinder("WateringCanRose", 0.055, 0.04, (0.78, 3.1, top_z + 0.27), rotation=(0, math.radians(52), 0), material=can_mat, segments=16)
    bu.torus("WateringCanHandle", 0.09, 0.012, (0.3, 3.1, top_z + 0.12), (math.radians(90), 0, 0), can_mat)
    # Bag of potting mix and garden hose coil on the slab.
    bu.box("PottingMixBag", (0.52, 0.34, 0.16), (1.25, 2.1, 0.18), rotation=(0, 0, math.radians(18)), material=P.M("PottingMixBag", "#3A5A3F", roughness=0.75), bevel=0.05)
    hose_mat = P.M("GardenHose", "#3F8A4A", roughness=0.55)
    for i in range(3):
        bu.torus(f"HoseCoil_{i}", 0.34 - i * 0.035, 0.018, (-1.35, 1.4, 0.14 + i * 0.035), (0, 0, 0), hose_mat)
    return top_z


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "afternoon", sun_scale=0.95, sky_scale=1.0)

    # Lawn and a paved apron at the shed entrance.
    P.grass_plane(scene, size=(24.0, 22.0), location=(0.0, 3.0, 0.0), colour="#6F8E4B", name="GardenLawn")
    P.paving_plane(scene, size=(3.4, 1.8), location=(0.0, -0.55, 0.004), colour="#B5ADA2", name="ShedApron", tile=0.5)
    _shed(scene)
    top_z = _potting_bench(scene)

    # Shelving on the shed wall with paint tins, seed packets, hand tools.
    steel = P.M("ShedShelfSteel", "#6E7377", roughness=0.45, metallic=0.6, family="metal_brushed")
    bu.box("ShedShelfHigh", (1.7, 0.32, 0.04), (-0.9, 3.46, 1.72), material=P.M("ShedShelfTimber", P.TIMBER["ply"], roughness=0.65, family="wood"), bevel=0.008)
    for sx in (-1.65, -0.15):
        bu.box(f"ShelfBracket_{sx}", (0.035, 0.3, 0.22), (sx, 3.46, 1.59), material=steel)
    for i, col in enumerate(("#C8322B", "#2A4E6B", "#E4B93F", "#EDEBE4", "#5F7A48")):
        bu.cylinder(f"PaintTin_{i}", 0.06, 0.13, (-1.55 + i * 0.2, 3.44, 1.81), material=P.M(f"PaintTin_{i}", col, roughness=0.4, metallic=0.4), segments=20)
    # Hanging garden tools: spade, rake, secateurs on hooks by the door.
    timber_h = P.M("ToolHandle", P.TIMBER["blackbutt"], roughness=0.55, family="wood")
    blade = P.M("ToolBlade", "#A9AEB2", roughness=0.3, metallic=0.85, family="metal_brushed")
    bu.cylinder("SpadeHandle", 0.02, 1.15, (-1.85, 0.36, 1.35), rotation=(0, 0, 0), material=timber_h, segments=12)
    bu.box("SpadeBlade", (0.24, 0.03, 0.36), (-1.85, 0.36, 0.6), material=blade, bevel=0.04)
    bu.cylinder("RakeHandle", 0.02, 1.25, (1.85, 0.36, 1.4), rotation=(0, 0, 0), material=timber_h, segments=12)
    bu.box("RakeHead", (0.42, 0.05, 0.05), (1.85, 0.36, 0.76), material=blade, bevel=0.01)
    for i in range(6):
        bu.box(f"RakeTine_{i}", (0.02, 0.02, 0.1), (1.67 + i * 0.072, 0.36, 0.69), material=blade)

    # Wheelbarrow and compost bin beside the shed.
    barrow_mat = P.M("Wheelbarrow", "#3F5A7A", roughness=0.45, metallic=0.3)
    bu.box("WheelbarrowTray", (0.62, 0.85, 0.28), (2.75, 1.5, 0.46), (0, 0, math.radians(-15)), barrow_mat, bevel=0.1)
    bu.cylinder("WheelbarrowWheel", 0.19, 0.08, (0.66, 0.88, 0.2), (math.radians(90), 0, 0), P.M("Tyre", "#151617", roughness=0.85, family="rubber"), segments=20, bevel=0.03)
    bu.box("WheelbarrowLegL", (0.04, 0.08, 0.42), (0.66, 0.05, 0.44), (math.radians(12), 0, math.radians(-15)), steel, bevel=0.01)
    bu.box("WheelbarrowLegR", (0.04, 0.08, 0.42), (1.15, 0.09, 0.44), (math.radians(12), 0, math.radians(-15)), steel, bevel=0.01)
    bu.box("CompostBin", (0.55, 0.5, 0.85), (-2.7, 1.7, 0.42), material=P.M("CompostBin", "#2E4A36", roughness=0.7, family="plastic_matte"), bevel=0.03)
    bu.box("CompostBinLid", (0.58, 0.53, 0.07), (-2.7, 1.7, 0.88), material=P.M("CompostBinLid", "#263D2D", roughness=0.7, family="plastic_matte"), bevel=0.02)

    # Colorbond fence behind the shed, gum trees and potted natives.
    P.colorbond_fence(scene, x0=-9.0, x1=9.0, y=5.0, height=1.9, colour=P.COLORBOND["basalt"], name="GardenFence")
    P.eucalypt(location=(-5.6, 7.6, 0.0), height=9.5, seed=3, name="GardenGumA", spread=3.0)
    P.eucalypt(location=(5.2, 8.2, 0.0), height=11.0, seed=7, name="GardenGumB", spread=3.2)
    P.plant_pot(location=(-2.55, 0.3, 0.004), scale=1.2, pot_colour="#C97B5A", name="GardenPotA", seed=4)
    P.plant_pot(location=(1.65, 0.1, 0.004), scale=1.0, pot_colour="#D9C9B4", name="GardenPotB", seed=6)

    # Soft opening light and warm afternoon fill.
    bu.area_light("ShedInteriorFill", location=(0.0, 0.6, 2.3), target=(0.0, 3.1, 1.1), energy=240.0, size=1.8, color=(1.0, 0.94, 0.86), temperature=5000)
    bu.area_light("ShedFrontFill", location=(-2.6, -3.4, 2.8), target=(0.0, 1.6, 0.9), energy=160.0, size=3.0, color=(1.0, 0.96, 0.9), temperature=5600)

    return scene_meta(
        slot=(0.0, 3.16, top_z + 0.001),
        placement="floor",
        wall=(0.0, 3.64, 1.68),
        camera=P.camera_cfg(lens=42.0, margin=1.45, elevation_offset=5.0),
        exposure=env["exposure"] + 0.15,
        description="Australian Colorbond garden shed with potting bench, terracotta pots, tools and gum trees",
    )
