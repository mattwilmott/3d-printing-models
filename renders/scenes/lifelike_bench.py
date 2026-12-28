"""Lifelike maker's workbench scene (Australian garage bench)."""

from __future__ import annotations

import random

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    r = random.Random(int(params.get("seed", 1)))
    env = P.room(scene, width=5.2, depth=3.6, height=2.5, floor_colour="#5C5E5F", wall_colour=P.COLORBOND["surfmist"], floor_reflect=0.15)
    P.skirting(scene, 5.2, 3.6)

    # Pegboard tool wall on the back wall.
    peg_mat = P.M("Pegboard", "#C9B48E", roughness=0.72, family="wood")
    bu.box("Pegboard", (2.6, 0.02, 1.1), (0.0, 1.64, 1.65), material=peg_mat)
    for i in range(15):
        for j in range(6):
            bu.cylinder(f"Peg_{i}_{j}", 0.006, 0.012, (-1.1 + i * 0.16, 1.625, 1.25 + j * 0.16), (1.5708, 0, 0), P.M("PegHole", "#3A342C", roughness=0.8, family="wood"), segments=8)

    # Hanging hand tools: hammers, spanners, saw, square.
    steel = P.M("ToolSteel", "#9A9FA3", roughness=0.3, metallic=0.85, family="metal_brushed")
    red = P.M("ToolRed", "#B5342A", roughness=0.45)
    for i, x in enumerate((-0.9, -0.62, -0.32)):
        bu.box(f"HammerHandle_{i}", (0.03, 0.02, 0.3), (x, 1.60, 1.7), material=P.M("HandleWood", "#A0744A", roughness=0.55, family="wood"), bevel=0.006)
        bu.box(f"HammerHead_{i}", (0.13, 0.035, 0.045), (x, 1.60, 1.86), material=steel, bevel=0.006)
    for i in range(5):
        bu.box(f"Spanner_{i}", (0.022, 0.01, 0.28 + i * 0.03), (0.05 + i * 0.07, 1.60, 1.6), material=steel, bevel=0.004)
    bu.box("SawBlade", (0.5, 0.006, 0.11), (0.52, 1.60, 1.8), material=steel, bevel=0.002)
    bu.box("SawHandle", (0.14, 0.03, 0.11), (0.82, 1.60, 1.8), material=P.M("SawHandle", "#3E6EA8", roughness=0.5), bevel=0.02)
    bu.box("CombinationSquare", (0.28, 0.01, 0.03), (-1.12, 1.6, 1.65), material=red, bevel=0.003)

    # Timber workbench with steel frame and vice.
    bench_top = P.bump_material("BenchTop", "#A67C52", roughness=0.5, scale=10.0, direction="X", strength=0.2, distortion=2.3, noise_detail=4.0, distance=0.003, family="wood")
    frame = P.M("BenchFrame", "#2B2E32", roughness=0.45, metallic=0.5, family="metal_painted")
    top_z = 0.9
    bu.box("BenchTop", (2.5, 0.75, 0.06), (0.0, 1.3, top_z - 0.03), material=bench_top, bevel=0.01)
    for sx in (-1.15, 1.15):
        for sy in (0.98, 1.62):
            bu.box(f"BenchLeg_{sx}_{sy}", (0.06, 0.06, top_z - 0.06), (sx, sy, (top_z - 0.06) / 2), material=frame, bevel=0.006)
    bu.box("BenchRailBack", (2.3, 0.04, 0.12), (0.0, 1.6, top_z - 0.12), material=frame)
    bu.box("BenchShelf", (2.4, 0.65, 0.03), (0.0, 1.3, 0.22), material=bench_top, bevel=0.006)
    # Bench vice.
    bu.box("ViceBase", (0.12, 0.16, 0.08), (-1.02, 0.98, top_z + 0.04), material=P.M("ViceBlue", "#2E5E8C", roughness=0.4, metallic=0.6), bevel=0.012)
    bu.box("ViceJaw", (0.16, 0.06, 0.12), (-1.02, 0.96, top_z + 0.12), material=P.M("ViceBlue2", "#2E5E8C", roughness=0.4, metallic=0.6), bevel=0.012)
    bu.cylinder("ViceScrew", 0.012, 0.26, (-1.02, 0.86, top_z + 0.1), (1.5708, 0, 0), steel, segments=12)

    # Bench clutter: calipers, screwdrivers, solder station, small parts trays.
    bu.box("CaliperBody", (0.24, 0.06, 0.012), (0.7, 1.05, top_z + 0.012), material=steel, bevel=0.004)
    bu.box("CaliperJaw", (0.03, 0.14, 0.012), (0.6, 1.09, top_z + 0.022), material=steel, bevel=0.004)
    bu.box("CaliperDisplay", (0.06, 0.04, 0.016), (0.72, 1.05, top_z + 0.024), material=P.M("CaliperGreen", "#4F6B4A", roughness=0.4))
    for i in range(4):
        bu.cylinder(f"ScrewdriverShaft_{i}", 0.004, 0.14, (0.35 + i * 0.05, 1.36, top_z + 0.008), (1.5708, 0, r.uniform(-0.1, 0.1)), steel, segments=8)
        bu.cylinder(f"ScrewdriverHandle_{i}", 0.014, 0.1, (0.35 + i * 0.05, 1.45, top_z + 0.018), (1.5708, 0, 0), red if i % 2 else P.M("HandleYellow", "#D9A62E", roughness=0.45), segments=12)
    bu.box("SolderStation", (0.16, 0.14, 0.1), (-0.55, 1.45, top_z + 0.05), material=P.M("SolderCase", "#3A3E44", roughness=0.5), bevel=0.01)
    bu.box("SolderDisplay", (0.08, 0.004, 0.04), (-0.55, 1.378, top_z + 0.07), material=P.emissive_material("SolderDisplay", "#FF8C2E", 3.0))
    bu.cylinder("SolderIron", 0.012, 0.2, (-0.42, 1.42, top_z + 0.03), (0, 1.2, 0.3), P.M("IronHandle", "#2A2C30", roughness=0.6), segments=12)
    bu.box("PartsTray", (0.3, 0.2, 0.04), (0.1, 1.5, top_z + 0.02), material=P.M("TrayGreen", "#3F7A5E", roughness=0.55), bevel=0.008)
    for i in range(6):
        bu.box(f"TrayScrew_{i}", (0.012, 0.012, 0.01), (0.02 + i * 0.03, 1.48 + (i % 2) * 0.04, top_z + 0.045), material=steel)

    # Filament spools on the shelf and bench end.
    P.filament_spool(location=(-0.6, 1.3, 0.235), colour="#D9782D", name="SpoolOrange")
    P.filament_spool(location=(-0.3, 1.35, 0.235), colour="#2F3237", name="SpoolBlack")
    P.filament_spool(location=(0.9, 1.25, top_z + 0.0), colour="#4A5058", name="SpoolGrey", lying=False, rotation=(0, 0, 0.4))
    P.toolbox(location=(1.1, 1.35, 0.9), rotation=(0, 0, -0.25))

    # Wall GPOs (Australian 240 V double outlet + switch) and a hanging LED battens.
    P.gpo(location=(1.9, 1.8, 1.15), name="GPO_Bench")
    P.light_switch(location=(2.2, 1.8, 1.25), name="LightSwitch_Bench")
    P.gpo(location=(-1.8, 1.8, 1.15), name="GPO_Bench2", rotation=(0, 0, 0))

    P.scene_world(scene, colour=(0.06, 0.07, 0.085, 1.0), strength=1.2, hdri="interior", hdri_strength=0.35)
    P.bench_light(scene, location=(0.0, 0.9, 2.35), energy=95.0, size=1.3)
    bu.area_light("BenchFill", location=(-1.8, 0.4, 1.6), target=(0.0, 1.2, 0.95), energy=38.0, size=1.5, color=(0.88, 0.93, 1.0), temperature=6500)
    bu.area_light("BenchRim", location=(0.4, 2.0, 1.9), target=(0.0, 1.2, 0.95), energy=55.0, size=0.7, color=(1.0, 0.92, 0.82))

    return scene_meta(
        slot=(0.0, 1.15, top_z + 0.001),
        placement="floor",
        camera=P.camera_cfg(lens=50.0, margin=1.35, elevation_offset=4.0),
        exposure=-0.9,
        description="Maker's workbench with pegboard, tools and filament spools",
    )
