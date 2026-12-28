"""Australian suburban garage with Colorbond roller door, workbench and 4WD."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 5.6, 6.0, 2.7
    P.room(scene, width=width, depth=depth, height=height, floor_colour="#8F908C", wall_colour="#D8D5CE", floor_reflect=0.22)
    # Exposed brick/skirt along the walls.
    bu.box("GarageSkirt", (width, 0.05, 0.35), (0.0, depth / 2.0 - 0.02, 0.175), material=P.M("GarageSkirt", "#B8B2A6", roughness=0.85, family="concrete"))

    back_y = depth / 2.0 - 0.01
    # Roller door at the back of the garage shown partially open with daylight outside.
    door_mat = P.M("ColorbondDoor", P.COLORBOND["surfmist"], roughness=0.4, metallic=0.2, family="metal_painted")
    for i in range(9):
        bu.box(f"RollerDoorSlat_{i}", (4.6, 0.05, 0.16), (0.0, back_y - 0.02, 0.08 + i * 0.17), material=door_mat, bevel=0.006)
    # Bottom section raised (open) to show the driveway and daylight.
    bu.box("DoorOpeningLight", (4.6, 0.02, 0.6), (0.0, back_y, 0.38), material=P.E("GarageDaylight", "#CFE4F2", 1.2))

    # Workbench along the left wall with pegboard, vice, tools, shelves and storage.
    bench_z = 0.92
    bench_x = -1.75
    timber = P.bump_material("GarageBenchTop", "#B58B5E", roughness=0.5, scale=10.0, direction="X", strength=0.25, distortion=2.6, noise_detail=4.0, distance=0.003, family="wood")
    frame = P.M("GarageBenchFrame", "#3F4448", roughness=0.4, metallic=0.5, family="metal_painted")
    bu.box("GarageBenchTop", (0.62, 2.6, 0.05), (bench_x, 0.7, bench_z - 0.025), material=timber, bevel=0.012)
    for y in (-0.5, 0.7, 1.9):
        bu.box(f"GarageBenchLeg_{y}", (0.06, 0.06, bench_z - 0.05), (bench_x, y, (bench_z - 0.05) / 2), material=frame, bevel=0.008)
        bu.box(f"GarageBenchStretcher_{y}", (0.04, 2.4, 0.04), (bench_x, 0.7, 0.22), material=frame)
    bu.box("GarageBenchShelf", (0.56, 2.5, 0.035), (bench_x, 0.7, 0.24), material=P.M("BenchShelf", "#C9C3B6", roughness=0.6))
    # Shelf storage: plastic crates, paint tins, oil bottles.
    for i, (y, col) in enumerate(((-0.35, "#3F7FB5"), (-0.05, "#D94F3D"), (1.5, "#4E9F6B"), (1.8, "#E4B93F"))):
        bu.box(f"Crate_{i}", (0.44, 0.28, 0.22), (bench_x, y, 0.365), material=P.M(f"Crate_{col}", col, roughness=0.55, family="plastic_matte"), bevel=0.015)
    for i, y in enumerate((0.4, 0.55, 0.68)):
        bu.cylinder(f"PaintTin_{i}", 0.075, 0.16, (bench_x, y, 0.33), material=P.M(f"PaintTin_{i}", ["#D9D2C4", "#B54A32", "#3F4448"][i], roughness=0.35, metallic=0.5), segments=22)

    # Pegboard on the back wall above the workbench with tools.
    bu.box("Pegboard", (0.03, 2.4, 1.2), (bench_x - 0.26, 0.7, 1.55), material=P.M("Pegboard", "#C9B892", roughness=0.8, family="wood"))
    tool_steel = P.M("ToolSteel", "#A9B0B5", roughness=0.3, metallic=0.85)
    tool_red = P.M("ToolRed", "#B8402E", roughness=0.45)
    tool_black = P.M("ToolBlack", "#1F2124", roughness=0.6)
    # Hammer, saw, spanners, spirit level, cordless drill (generic, no brand marks).
    bu.cylinder("HammerHandle", 0.014, 0.3, (bench_x - 0.22, 0.1, 1.72), rotation=(0, math.radians(8), 0), material=P.M("HammerWood", "#B58B5E", roughness=0.5), segments=12)
    bu.box("HammerHead", (0.05, 0.16, 0.05), (bench_x - 0.2, 0.1, 1.88), material=tool_steel, bevel=0.01)
    bu.box("Saw", (0.004, 0.42, 0.13), (bench_x - 0.23, 0.45, 1.78), rotation=(math.radians(0), 0, 0), material=tool_steel, bevel=0.002)
    bu.box("SawHandle", (0.035, 0.14, 0.11), (bench_x - 0.23, 0.27, 1.8), material=tool_red, bevel=0.025)
    for i in range(4):
        bu.box(f"Spanner_{i}", (0.014, 0.012, 0.2 + i * 0.03), (bench_x - 0.23, 0.75 + i * 0.07, 1.75), material=tool_steel, bevel=0.004)
    bu.box("Level", (0.04, 0.7, 0.05), (bench_x - 0.23, 1.25, 1.9), material=tool_red, bevel=0.008)
    bu.cylinder("LevelVial", 0.012, 0.1, (bench_x - 0.25, 1.25, 1.9), rotation=(math.radians(90), 0, 0), material=P.M("Vial", "#B9E0B0", roughness=0.1), segments=14)
    # Drill
    bu.box("DrillBody", (0.09, 0.2, 0.18), (bench_x - 0.18, 1.65, 1.78), material=tool_red, bevel=0.025)
    bu.cylinder("DrillChuck", 0.03, 0.1, (bench_x - 0.12, 1.65, 1.78), rotation=(0, math.radians(90), 0), material=tool_steel, segments=16)
    bu.box("DrillBattery", (0.1, 0.14, 0.12), (bench_x - 0.18, 1.62, 1.63), material=tool_black, bevel=0.015)
    # Bench vice on the front edge of the workbench.
    bu.box("ViceBase", (0.16, 0.14, 0.06), (bench_x + 0.2, 1.1, bench_z + 0.03), material=P.M("ViceBlue", "#3F5C7E", roughness=0.4, metallic=0.4), bevel=0.012)
    bu.box("ViceJaw1", (0.12, 0.05, 0.14), (bench_x + 0.2, 1.16, bench_z + 0.12), material=P.M("ViceBlue", "#3F5C7E", roughness=0.4, metallic=0.4), bevel=0.012)
    bu.box("ViceJaw2", (0.12, 0.05, 0.14), (bench_x + 0.2, 1.0, bench_z + 0.12), material=P.M("ViceBlue", "#3F5C7E", roughness=0.4, metallic=0.4), bevel=0.012)
    bu.cylinder("ViceHandle", 0.01, 0.26, (bench_x + 0.2, 0.96, bench_z + 0.12), rotation=(0, math.radians(90), 0), material=tool_steel, segments=12)

    # 4WD parked in the garage (nose towards the roller door / camera-left).
    P.car_4wd(location=(0.9, 0.2, 0.0), rotation=(0, 0, math.radians(90)), colour=P.AUSSIE_CAR["white"], name="Garage4WD", bullbar=True, tray="wagon")

    # Shelving unit on the right wall with storage boxes, esky and jerry cans.
    shel_x = 2.45
    shelf_steel = P.M("ShelfSteel", "#7E8488", roughness=0.4, metallic=0.6)
    for y in (-0.6, 0.4, 1.4):
        for x in (shel_x - 0.25, shel_x + 0.25):
            bu.box(f"ShelfPost_{x}_{y}", (0.04, 0.04, 1.9), (x, y, 0.95), material=shelf_steel)
    for z in (0.2, 0.75, 1.3, 1.85):
        bu.box(f"ShelfTier_{z}", (0.6, 2.1, 0.03), (shel_x, 0.4, z), material=shelf_steel)
    for i, (y, col, w) in enumerate(((-0.3, "#C9B892", 0.42), (0.1, "#3F7FB5", 0.34), (0.9, "#C9B892", 0.46), (1.3, "#B54A32", 0.3))):
        bu.box(f"StorageBox_{i}", (w, 0.42, 0.3), (shel_x, y, 0.365), material=P.M(f"StorageBox_{i}_{col}", col, roughness=0.7, family="plastic_matte"), bevel=0.015)
        bu.box(f"StorageBoxLabel_{i}", (w * 0.5, 0.006, 0.1), (shel_x, y, 0.36), rotation=(0, 0, 0), material=P.M("BoxLabel", "#F1EDE2", roughness=0.8))
    for i, col in enumerate(("#B54A32", "#3F6B5C")):
        bu.box(f"JerryCan_{i}", (0.2, 0.32, 0.44), (shel_x - 0.02, 0.85 + i * 0.42, 0.98), material=P.M(f"Jerry_{col}", col, roughness=0.5), bevel=0.04)
        bu.cylinder(f"JerryCap_{i}", 0.03, 0.06, (shel_x - 0.02, 0.74 + i * 0.42, 1.22), material=P.M("JerryCap", "#1F2124", roughness=0.5), segments=14)
    P.esky(location=(shel_x, -0.3, 1.32), rotation=(0, 0, math.radians(90)), colour="#2F7DB5", name="GarageEsky")

    # Bicycles / surfboard / esky on floor, and a wheelie bin by the door.
    bu.box("Surfboard", (0.55, 0.08, 1.75), (-2.35, 2.3, 0.88), rotation=(0.12, 0, 0.08), material=P.M("Surfboard", "#EFEDE6", roughness=0.25, coat=0.4), bevel=0.04)
    bu.box("SurfboardStripe", (0.1, 0.084, 1.68), (-2.35, 2.3, 0.88), rotation=(0.12, 0, 0.08), material=P.M("SurfStripe", "#2F7DB5", roughness=0.3), bevel=0.02)
    bu.box("WheelieBin", (0.55, 0.6, 1.0), (-2.15, 2.65, 0.5), material=P.M("BinGreen", "#3F6B5C", roughness=0.55, family="plastic_matte"), bevel=0.04)
    bu.box("WheelieBinLid", (0.6, 0.66, 0.06), (-2.15, 2.65, 1.02), rotation=(math.radians(-4), 0, 0), material=P.M("BinLid", "#2F5247", roughness=0.55, family="plastic_matte"), bevel=0.03)
    for x in (-2.35, -1.95):
        bu.cylinder(f"BinWheel_{x}", 0.09, 0.06, (x, 2.35, 0.09), rotation=(math.radians(90), 0, 0), material=P.M("BinWheel", "#1F2124", roughness=0.75), segments=18)
    # Work light, fluorescent tube on the ceiling.
    bu.box("GarageTube1", (0.12, 1.2, 0.05), (0.0, 0.2, 2.62), material=P.E("GarageTube", "#E8F1FF", 4.5))
    bu.box("GarageTube2", (0.12, 1.2, 0.05), (-1.2, 0.2, 2.62), material=P.E("GarageTube", "#E8F1FF", 4.5))
    # Australian GPOs with switches on the back wall and a light switch near the roller door.
    P.gpo(location=(-1.3, back_y, 1.25), name="GPO_Garage")
    P.gpo(location=(-0.75, back_y, 1.25), name="GPO_Garage2")
    P.light_switch(location=(2.3, back_y, 1.25), name="LightSwitch_Garage")

    P.paving_plane(scene, size=(7.0, 7.0), location=(0.0, 0.0, 0.0), colour="#9A968D", name="GarageFloor", tile=0.8)

    P.scene_world(scene, colour=(0.04, 0.045, 0.05, 1.0), strength=0.55, hdri="interior", hdri_strength=0.25)
    bu.area_light("GarageKey1", location=(-1.2, 0.0, 2.5), target=(0.0, 1.0, 0.9), energy=200.0, size=1.8, color=(0.92, 0.96, 1.0), temperature=6000)
    bu.area_light("GarageKey2", location=(1.0, 0.2, 2.5), target=(0.0, 1.0, 0.9), energy=160.0, size=1.8, color=(0.92, 0.96, 1.0), temperature=6000)
    bu.area_light("GarageDoorDaylight", location=(0.0, 2.7, 1.2), target=(0.0, 1.0, 1.0), energy=180.0, size=2.4, color=(0.9, 0.95, 1.0), temperature=6200)
    bu.area_light("GarageBenchLight", location=(-1.9, 0.7, 2.1), target=(-1.75, 0.7, 0.92), energy=90.0, size=1.0, color=(1.0, 0.95, 0.88), temperature=4500)

    return scene_meta(
        slot=(-1.75, 0.9, 0.921),
        placement="floor",
        wall=(-0.9, back_y, 1.1),
        camera=P.camera_cfg(lens=34.0, margin=1.42, elevation_offset=4.0),
        exposure=-0.15,
        description="Australian suburban garage with Colorbond roller door, workbench, pegboard and a 4WD",
    )
