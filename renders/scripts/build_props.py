#!/usr/bin/env python3
"""Build the procedural CC0 prop library (GLB files) under renders/assets/props.

Run inside Blender::

    blender -b --factory-startup -P renders/scripts/build_props.py
    blender -b --factory-startup -P renders/scripts/build_props.py -- --only desk,monitor --force

The script is deterministic (no random seeds, fixed geometry) and rewrites the
``bounds`` block in ``renders/assets/props/manifest.yaml`` when ``--update-bounds``
is given. Props are joined into one mesh per file with simple Principled
materials so they import cleanly into any scene.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

from renders.materials.filament import simple_material  # noqa: E402
from renders.scripts import blender_utils as bu  # noqa: E402

PROPS_ROOT = ROOT / "renders" / "assets" / "props"

RED = "#B23A2E"
STEEL = "#A7ACB0"
DARK = "#24272B"
TIMBER = "#8A5A2E"
WHITE = "#EAE7E1"
GREEN = "#4F7A3A"
SOIL = "#4A3B2A"
BLUE = "#2C6E8F"
CORRUGATED = "#5E6E6A"


def m(name: str, colour: str, roughness: float = 0.5, metallic: float = 0.0, **kw):
    return simple_material(f"Prop_{name}", colour, roughness=roughness, metallic=metallic, **kw)


def _cleanup() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def studio_cyclorama() -> list:
    sweep = m("Cyc", WHITE, roughness=0.75)
    floor = bu.plane("CycleFloor", (8.0, 3.5), location=(0.0, -1.75, 0.0), material=sweep)
    wall = bu.box("CycleWall", (8.0, 0.12, 3.2), location=(0.0, 3.6, 1.6), material=sweep)
    fillet = bu.cylinder("CycleFillet", 0.6, 8.0, location=(0.0, 3.0, 0.0), rotation=(0.0, math.radians(90), 0.0), material=sweep, segments=24)
    # Fillet above the floor curve: half cylinder at the wall join.
    fillet.location = (0.0, 3.0, 0.6)
    return [floor, wall, fillet]


def studio_pedestal() -> list:
    mat = m("Plinth", WHITE, roughness=0.55)
    return [bu.cylinder("Plinth", 0.24, 0.06, location=(0.0, 0.0, 0.03), material=mat, segments=48, bevel=0.008)]


def studio_softbox() -> list:
    panel = m("Panel", "#F4F2ED", roughness=0.9)
    frame = m("Frame", DARK, roughness=0.5, metallic=0.6)
    stand = m("Stand", STEEL, roughness=0.35, metallic=0.9)
    parts = [
        bu.box("SoftboxPanel", (0.8, 0.08, 0.8), location=(0.0, 0.0, 1.3), material=panel),
        bu.box("SoftboxFrame", (0.86, 0.1, 0.86), location=(0.0, 0.0, 1.3), material=frame),
        bu.cylinder("StandPole", 0.025, 1.0, location=(0.0, 0.0, 0.5), material=stand),
        bu.box("StandFoot", (0.5, 0.5, 0.04), location=(0.0, 0.0, 0.02), material=stand),
    ]
    # Panel faces +Y; move its front face slightly ahead of the frame block.
    parts[0].location.y = 0.06
    return parts


def server_rack() -> list:
    steel = m("RackSteel", DARK, roughness=0.4, metallic=0.8)
    rail = m("RackRail", STEEL, roughness=0.3, metallic=0.9)
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.box(f"Post{sx}{sy}", (0.05, 0.05, 0.72), location=(sx * 0.275, sy * 0.275, 0.36), material=steel))
    for z in (0.02, 0.24, 0.48, 0.7):
        parts.append(bu.box(f"RailF{z}", (0.55, 0.04, 0.03), location=(0.0, 0.275, z), material=rail))
        parts.append(bu.box(f"RailB{z}", (0.55, 0.04, 0.03), location=(0.0, -0.275, z), material=rail))
    parts.append(bu.box("ShelfMid", (0.55, 0.55, 0.03), location=(0.0, 0.0, 0.24), material=steel))
    parts.append(bu.box("ShelfLow", (0.55, 0.55, 0.03), location=(0.0, 0.0, 0.06), material=steel))
    return parts


def pc_case() -> list:
    body = m("Case", DARK, roughness=0.45, metallic=0.4)
    trim = m("Trim", "#3A3F45", roughness=0.4, metallic=0.5)
    foot = m("Foot", "#141414", roughness=0.8)
    parts = [
        bu.box("CaseBody", (0.22, 0.46, 0.44), location=(0.0, 0.0, 0.24), material=body, bevel=0.012),
        bu.box("FrontPanel", (0.2, 0.02, 0.4), location=(0.0, 0.235, 0.24), material=trim),
        bu.cylinder("PowerButton", 0.012, 0.01, location=(0.07, 0.248, 0.41), rotation=(math.radians(90), 0.0, 0.0), material=trim),
        bu.box("FootFL", (0.04, 0.04, 0.02), location=(-0.08, -0.2, 0.01), material=foot),
        bu.box("FootFR", (0.04, 0.04, 0.02), location=(0.08, -0.2, 0.01), material=foot),
        bu.box("FootBL", (0.04, 0.04, 0.02), location=(-0.08, 0.2, 0.01), material=foot),
        bu.box("FootBR", (0.04, 0.04, 0.02), location=(0.08, 0.2, 0.01), material=foot),
    ]
    return parts


def cable_tray() -> list:
    tray = m("Tray", STEEL, roughness=0.35, metallic=0.9)
    cable = m("Cable", "#2A2A2A", roughness=0.6)
    parts = [
        bu.box("TrayFloor", (0.9, 0.18, 0.015), location=(0.0, 0.0, 0.0075), material=tray),
        bu.box("TraySideF", (0.9, 0.012, 0.06), location=(0.0, 0.084, 0.03), material=tray),
        bu.box("TraySideB", (0.9, 0.012, 0.06), location=(0.0, -0.084, 0.03), material=tray),
        bu.box("TrayEndL", (0.012, 0.18, 0.06), location=(-0.444, 0.0, 0.03), material=tray),
        bu.box("TrayEndR", (0.012, 0.18, 0.06), location=(0.444, 0.0, 0.03), material=tray),
    ]
    for i in range(4):
        parts.append(
            bu.cylinder(f"Cable{i}", 0.011, 0.8, location=(-0.1 + i * 0.07, -0.04 + i * 0.022, 0.03 + (i % 2) * 0.015),
                        rotation=(0.0, math.radians(90), 0.0), material=cable, segments=12)
        )
    return parts


def desk() -> list:
    top = m("DeskTop", TIMBER, roughness=0.42)
    leg = m("DeskLeg", DARK, roughness=0.45, metallic=0.7)
    parts = [
        bu.box("DeskTop", (1.5, 0.72, 0.03), location=(0.0, 0.0, 0.725), material=top, bevel=0.006),
        bu.box("DeskLegL", (0.05, 0.06, 0.71), location=(-0.68, 0.28, 0.355), material=leg),
        bu.box("DeskLegR", (0.05, 0.06, 0.71), location=(0.68, 0.28, 0.355), material=leg),
        bu.box("DeskLegBL", (0.05, 0.06, 0.71), location=(-0.68, -0.28, 0.355), material=leg),
        bu.box("DeskLegBR", (0.05, 0.06, 0.71), location=(0.68, -0.28, 0.355), material=leg),
        bu.box("DeskRailTop", (1.36, 0.04, 0.05), location=(0.0, 0.28, 0.66), material=leg),
        bu.box("DeskRailBottom", (1.36, 0.04, 0.05), location=(0.0, -0.28, 0.12), material=leg),
    ]
    return parts


def monitor() -> list:
    shell = m("MonitorShell", DARK, roughness=0.4)
    screen = simple_material("Prop_MonitorScreen", "#111418", roughness=0.25, emission="#2C6E8F", emission_strength=1.4)
    parts = [
        bu.box("MonitorPanel", (0.62, 0.03, 0.36), location=(0.0, 0.0, 0.27), material=shell, bevel=0.006),
        bu.box("MonitorScreen", (0.58, 0.004, 0.32), location=(0.0, 0.017, 0.27), material=screen),
        bu.box("MonitorNeck", (0.05, 0.03, 0.24), location=(0.0, -0.055, 0.12), material=shell),
        bu.box("MonitorBase", (0.24, 0.18, 0.015), location=(0.0, -0.02, 0.0075), material=shell),
    ]
    return parts


def plant() -> list:
    pot = m("PlantPot", "#C46A3A", roughness=0.7)
    leaf = m("PlantLeaf", GREEN, roughness=0.55)
    soil = m("PlantSoil", SOIL, roughness=0.9)
    parts = [
        bu.cylinder("PlantPot", 0.16, 0.28, location=(0.0, 0.0, 0.14), material=pot, segments=32, bevel=0.01),
        bu.cylinder("PlantSoil", 0.145, 0.02, location=(0.0, 0.0, 0.275), material=soil, segments=24),
    ]
    counts = [(0.0, 0.0, 0.62, 0.09), (0.11, 0.05, 0.52, 0.07), (-0.1, 0.06, 0.5, 0.075), (0.05, -0.11, 0.54, 0.07), (-0.07, -0.09, 0.46, 0.065)]
    for i, (x, y, z, r) in enumerate(counts):
        parts.append(bu.sphere(f"Leaf{i}", r, location=(x, y, z), material=leaf, scale=(1.0, 0.75, 1.35)))
        parts.append(bu.cylinder(f"Stem{i}", 0.008, max(0.05, z - 0.27), location=(x * 0.4, y * 0.4, 0.27 + max(0.05, z - 0.27) / 2.0), material=leaf, segments=8))
    return parts


def shelf() -> list:
    metal = m("ShelfMetal", STEEL, roughness=0.4, metallic=0.85)
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.box(f"ShelfPost{sx}{sy}", (0.035, 0.035, 1.5), location=(sx * 0.43, sy * 0.18, 0.75), material=metal))
    for i, z in enumerate((0.08, 0.52, 0.96, 1.44)):
        parts.append(bu.box(f"ShelfTier{i}", (0.9, 0.4, 0.03), location=(0.0, 0.0, z), material=metal))
    parts.append(bu.box("ShelfBackBrace", (0.86, 0.02, 0.02), location=(0.0, -0.19, 1.1), material=metal))
    return parts


def workbench() -> list:
    timber = m("BenchTimber", "#7A5A3A", roughness=0.7)
    parts = [
        bu.box("BenchTop", (1.8, 0.7, 0.06), location=(0.0, 0.0, 0.85), material=timber, bevel=0.006),
        bu.box("BenchShelf", (1.7, 0.62, 0.04), location=(0.0, 0.0, 0.25), material=timber),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.box(f"BenchLeg{sx}{sy}", (0.09, 0.09, 0.82), location=(sx * 0.82, sy * 0.29, 0.41), material=timber))
    return parts


def wall_shelf() -> list:
    board = m("HooksBoard", TIMBER, roughness=0.6)
    hook = m("HooksMetal", STEEL, roughness=0.35, metallic=0.9)
    parts = [
        bu.box("WallBoard", (0.9, 0.03, 0.14), location=(0.0, -0.015, 0.04), material=board),
        bu.box("WallLedge", (0.9, 0.12, 0.025), location=(0.0, -0.06, 0.125), material=board, bevel=0.004),
    ]
    for i in range(5):
        x = -0.34 + i * 0.17
        parts.append(bu.cylinder(f"HookArm{i}", 0.012, 0.08, location=(x, -0.06, 0.0), rotation=(math.radians(90), 0.0, 0.0), material=hook, segments=12))
        parts.append(bu.cylinder(f"HookPost{i}", 0.012, 0.04, location=(x, -0.095, -0.015), material=hook, segments=12))
        parts.append(bu.box(f"HookBack{i}", (0.04, 0.018, 0.04), location=(x, -0.035, 0.04), material=hook))
    return parts


def outdoor_table() -> list:
    timber = m("OutdoorTimber", "#6E5236", roughness=0.75)
    parts = [
        bu.box("OutdoorTableTop", (1.7, 0.9, 0.06), location=(0.0, 0.0, 0.72), material=timber, bevel=0.008),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.box(f"OutdoorTableLeg{sx}{sy}", (0.08, 0.08, 0.7), location=(sx * 0.75, sy * 0.36, 0.35), material=timber))
    parts.append(bu.box("OutdoorTableStretcher", (1.5, 0.05, 0.05), location=(0.0, 0.36, 0.2), material=timber))
    return parts


def outdoor_chair() -> list:
    timber = m("ChairTimber", "#7B5C3E", roughness=0.7)
    steel = m("ChairSteel", DARK, roughness=0.45, metallic=0.7)
    parts = [
        bu.box("ChairSeat", (0.48, 0.46, 0.04), location=(0.0, 0.0, 0.44), material=timber),
    ]
    for sx in (-1, 1):
        parts.append(bu.box(f"ChairLegF{sx}", (0.035, 0.035, 0.44), location=(sx * 0.2, 0.2, 0.22), material=steel))
        parts.append(bu.box(f"ChairLegB{sx}", (0.035, 0.035, 0.44), location=(sx * 0.2, -0.2, 0.22), material=steel))
        parts.append(bu.box(f"ChairArm{sx}", (0.04, 0.45, 0.03), location=(sx * 0.23, 0.0, 0.63), material=timber))
        parts.append(bu.box(f"ChairBackPost{sx}", (0.035, 0.035, 0.4), location=(sx * 0.2, -0.21, 0.64), material=steel))
    for z in (0.66, 0.74, 0.82):
        parts.append(bu.box(f"ChairSlat{int(z * 100)}", (0.4, 0.025, 0.06), location=(0.0, -0.21, z), material=timber))
    return parts


def drone() -> list:
    body = m("DroneBody", "#2B2D31", roughness=0.4)
    arm = m("DroneArm", "#3C4046", roughness=0.45, metallic=0.3)
    prop = m("DroneProp", "#17191C", roughness=0.35)
    accent = m("DroneAccent", RED, roughness=0.5)
    parts = [
        bu.box("DroneBody", (0.1, 0.14, 0.045), location=(0.0, 0.0, 0.055), material=body, bevel=0.01),
        bu.box("DroneStrip", (0.06, 0.05, 0.03), location=(0.0, 0.03, 0.078), material=accent),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.cylinder(f"DroneArm{sx}{sy}", 0.012, 0.26, location=(sx * 0.08, sy * 0.08, 0.06), rotation=(0.0, math.radians(90), math.radians(45) * sx * sy), material=arm, segments=10))
            parts.append(bu.cylinder(f"DroneMotor{sx}{sy}", 0.022, 0.03, location=(sx * 0.17, sy * 0.17, 0.07), material=arm, segments=16))
            parts.append(bu.cylinder(f"DroneProp{sx}{sy}", 0.1, 0.004, location=(sx * 0.17, sy * 0.17, 0.086), material=prop, segments=20))
            parts.append(bu.cylinder(f"DroneSkid{sx}{sy}", 0.008, 0.05, location=(sx * 0.07, sy * 0.07, 0.025), material=arm, segments=8))
    return parts


def planter_box() -> list:
    metal = m("PlanterMetal", CORRUGATED, roughness=0.5, metallic=0.6)
    soil = m("PlanterSoil", SOIL, roughness=0.9)
    leaf = m("PlanterLeaf", GREEN, roughness=0.6)
    parts = [
        bu.box("PlanterFront", (1.0, 0.02, 0.4), location=(0.0, 0.21, 0.2), material=metal),
        bu.box("PlanterBack", (1.0, 0.02, 0.4), location=(0.0, -0.21, 0.2), material=metal),
        bu.box("PlanterLeft", (0.02, 0.44, 0.4), location=(-0.49, 0.0, 0.2), material=metal),
        bu.box("PlanterRight", (0.02, 0.44, 0.4), location=(0.49, 0.0, 0.2), material=metal),
        bu.box("PlanterBase", (0.96, 0.4, 0.02), location=(0.0, 0.0, 0.01), material=metal),
        bu.box("PlanterSoil", (0.94, 0.38, 0.03), location=(0.0, 0.0, 0.36), material=soil),
    ]
    for i in range(5):
        x = -0.36 + i * 0.18
        parts.append(bu.sphere(f"Seedling{i}", 0.055, location=(x, 0.0, 0.42), material=leaf, scale=(1.0, 0.8, 0.9)))
        parts.append(bu.cylinder(f"SeedStem{i}", 0.006, 0.06, location=(x, 0.0, 0.38), material=leaf, segments=6))
    return parts


def hills_hoist() -> list:
    steel = m("HoistSteel", STEEL, roughness=0.35, metallic=0.9)
    line = m("HoistLine", "#D8D8D2", roughness=0.7)
    parts = [
        bu.cylinder("HoistMast", 0.035, 1.9, location=(0.0, 0.0, 0.95), material=steel, segments=16),
        bu.cylinder("HoistHub", 0.09, 0.08, location=(0.0, 0.0, 1.55), material=steel, segments=20),
    ]
    for i in range(4):
        ang = i * math.pi / 2.0 + math.pi / 4.0
        dx, dy = math.cos(ang), math.sin(ang)
        parts.append(bu.box(f"HoistArm{i}", (1.6, 0.03, 0.03), location=(dx * 0.62, dy * 0.62, 1.55), rotation=(0.0, 0.0, ang), material=steel))
        parts.append(bu.cylinder(f"HoistStay{i}", 0.008, 0.32, location=(dx * 0.45, dy * 0.45, 1.39), rotation=(0.0, math.radians(90), ang), material=steel, segments=6))
    for i in range(4):
        ang = (i + 0.5) * math.pi / 2.0 + math.pi / 4.0
        dx, dy = math.cos(ang), math.sin(ang)
        for r in (0.55, 0.85, 1.12):
            parts.append(bu.cylinder(f"HoistRing{i}{int(r * 100)}", 0.004, 0.9, location=(dx * 0.0, dy * 0.0, 1.55), rotation=(math.radians(90), 0.0, ang + math.pi / 2.0), material=line, segments=6))
    return parts


def bbq() -> list:
    steel = m("BBQSteel", STEEL, roughness=0.3, metallic=0.9)
    hood = m("BBQHood", "#22252A", roughness=0.35, metallic=0.7)
    parts = [
        bu.box("BBQCart", (1.0, 0.55, 0.5), location=(0.0, 0.0, 0.45), material=hood),
        bu.box("BBQSideL", (0.2, 0.5, 0.25), location=(-0.6, 0.0, 0.72), material=steel),
        bu.box("BBQSideR", (0.2, 0.5, 0.25), location=(0.6, 0.0, 0.72), material=steel),
        bu.box("BBQPlate", (0.72, 0.55, 0.08), location=(0.0, 0.0, 0.74), material=steel),
        bu.cylinder("BBQHood", 0.32, 0.55, location=(0.0, 0.0, 0.8), rotation=(math.radians(90), 0.0, 0.0), material=hood, segments=24),
        bu.box("BBQHandle", (0.5, 0.03, 0.03), location=(0.0, 0.32, 0.98), material=steel),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.cylinder(f"BBQWheel{sx}{sy}", 0.07, 0.04, location=(sx * 0.42, sy * 0.24, 0.07), rotation=(math.radians(90), 0.0, 0.0), material=hood, segments=16))
    return parts


def toolbox() -> list:
    red = m("ToolboxRed", RED, roughness=0.4, metallic=0.4)
    steel = m("ToolboxSteel", STEEL, roughness=0.3, metallic=0.9)
    parts = [
        bu.box("ToolboxBody", (0.52, 0.26, 0.18), location=(0.0, 0.0, 0.09), material=red, bevel=0.01),
        bu.box("ToolboxLid", (0.52, 0.26, 0.05), location=(0.0, 0.0, 0.205), material=red, bevel=0.01),
        bu.box("ToolboxHandle", (0.2, 0.03, 0.03), location=(0.0, 0.0, 0.255), material=steel),
        bu.box("ToolboxLatchL", (0.04, 0.02, 0.06), location=(-0.16, 0.135, 0.18), material=steel),
        bu.box("ToolboxLatchR", (0.04, 0.02, 0.06), location=(0.16, 0.135, 0.18), material=steel),
    ]
    return parts


def filament_spool() -> list:
    rim = m("SpoolRim", "#1D1F22", roughness=0.5)
    filament = m("SpoolFilament", "#D9782D", roughness=0.45)
    parts = [
        bu.cylinder("SpoolBottom", 0.1, 0.008, location=(0.0, 0.0, 0.004), material=rim, segments=32),
        bu.cylinder("SpoolTop", 0.1, 0.008, location=(0.0, 0.0, 0.066), material=rim, segments=32),
        bu.cylinder("SpoolFilament", 0.082, 0.054, location=(0.0, 0.0, 0.035), material=filament, segments=32),
        bu.cylinder("SpoolHub", 0.03, 0.074, location=(0.0, 0.0, 0.037), material=rim, segments=24),
    ]
    return parts


def lounge_sofa() -> list:
    fabric = m("SofaFabric", "#6B7A8F", roughness=0.85)
    timber = m("SofaTimber", TIMBER, roughness=0.55)
    parts = [
        bu.box("SofaBase", (1.9, 0.9, 0.28), location=(0.0, 0.0, 0.3), material=fabric, bevel=0.03),
        bu.box("SofaBack", (1.9, 0.22, 0.55), location=(0.0, -0.34, 0.62), material=fabric, bevel=0.03),
        bu.box("SofaArmL", (0.2, 0.9, 0.36), location=(-0.85, 0.0, 0.52), material=fabric, bevel=0.03),
        bu.box("SofaArmR", (0.2, 0.9, 0.36), location=(0.85, 0.0, 0.52), material=fabric, bevel=0.03),
        bu.box("SofaCushionL", (0.62, 0.7, 0.14), location=(-0.32, 0.06, 0.5), material=fabric, bevel=0.04),
        bu.box("SofaCushionR", (0.62, 0.7, 0.14), location=(0.32, 0.06, 0.5), material=fabric, bevel=0.04),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(bu.box(f"SofaFoot{sx}{sy}", (0.06, 0.06, 0.16), location=(sx * 0.8, sy * 0.35, 0.08), material=timber))
    return parts


def coffee_table() -> list:
    timber = m("CoffeeTimber", TIMBER, roughness=0.45)
    return [
        bu.cylinder("CoffeeTop", 0.6, 0.035, location=(0.0, 0.0, 0.38), material=timber, segments=48, bevel=0.006),
        bu.cylinder("CoffeeStem", 0.08, 0.34, location=(0.0, 0.0, 0.18), material=timber, segments=24),
        bu.cylinder("CoffeeBase", 0.3, 0.025, location=(0.0, 0.0, 0.0125), material=timber, segments=32),
    ]


def laundry_tub() -> list:
    cab = m("TubCabinet", WHITE, roughness=0.6)
    steel = m("TubSteel", STEEL, roughness=0.3, metallic=0.9)
    parts = [
        bu.box("TubCabinet", (0.9, 0.6, 0.86), location=(0.0, 0.0, 0.43), material=cab),
        bu.box("TubTop", (0.9, 0.6, 0.04), location=(0.0, 0.0, 0.88), material=steel),
        bu.box("TubBasin", (0.55, 0.42, 0.1), location=(-0.12, 0.03, 0.9), material=cab),
        bu.cylinder("TubTap", 0.012, 0.22, location=(-0.12, -0.22, 0.98), material=steel, segments=12),
        bu.cylinder("TubSpout", 0.01, 0.14, location=(-0.12, -0.16, 1.06), rotation=(math.radians(90), 0.0, 0.0), material=steel, segments=10),
        bu.box("TubDoorLine", (0.9, 0.005, 0.01), location=(0.0, -0.303, 0.45), material=cab),
    ]
    return parts


def bathroom_vanity() -> list:
    cab = m("VanityCab", WHITE, roughness=0.55)
    tile = m("VanityTile", "#D9DEDC", roughness=0.3)
    steel = m("VanitySteel", STEEL, roughness=0.25, metallic=0.95)
    parts = [
        bu.box("VanityCab", (0.9, 0.5, 0.7), location=(0.0, 0.0, 0.35), material=cab, bevel=0.008),
        bu.box("VanityTop", (0.92, 0.52, 0.04), location=(0.0, 0.0, 0.72), material=tile),
        bu.cylinder("VanityBasin", 0.2, 0.05, location=(0.0, 0.0, 0.755), material=cab, segments=32),
        bu.cylinder("VanityTap", 0.012, 0.16, location=(0.0, 0.2, 0.82), material=steel, segments=12),
        bu.box("VanityMirror", (0.7, 0.02, 0.8), location=(0.0, 0.24, 1.35), material=steel),
    ]
    return parts


def bed() -> list:
    frame = m("BedFrame", TIMBER, roughness=0.5)
    linen = m("BedLinen", "#E4E0D8", roughness=0.9)
    quilt = m("BedQuilt", "#9BA7A0", roughness=0.9)
    parts = [
        bu.box("BedBase", (1.6, 2.1, 0.22), location=(0.0, 0.0, 0.2), material=frame),
        bu.box("BedHead", (1.6, 0.08, 0.75), location=(0.0, 1.02, 0.55), material=frame),
        bu.box("BedMattress", (1.52, 2.0, 0.24), location=(0.0, 0.0, 0.44), material=linen, bevel=0.04),
        bu.box("BedQuilt", (1.55, 1.35, 0.08), location=(0.0, -0.25, 0.59), material=quilt, bevel=0.03),
        bu.box("BedPillowL", (0.55, 0.38, 0.12), location=(-0.36, 0.78, 0.62), material=linen, bevel=0.04),
        bu.box("BedPillowR", (0.55, 0.38, 0.12), location=(0.36, 0.78, 0.62), material=linen, bevel=0.04),
    ]
    return parts


def toy_blocks() -> list:
    colours = ["#C0392B", "#2471A3", "#D4AC0D", "#1E8449", "#7D3C98"]
    parts = []
    spots = [(0.0, 0.0, 0.03, 0.06, 0.06, 0.06, 0.0), (0.08, 0.04, 0.03, 0.06, 0.06, 0.06, 0.2), (0.13, -0.03, 0.03, 0.06, 0.06, 0.06, -0.3),
             (-0.08, 0.05, 0.025, 0.05, 0.05, 0.05, 0.5), (-0.06, -0.06, 0.03, 0.06, 0.06, 0.06, 0.1), (0.05, 0.09, 0.025, 0.05, 0.05, 0.05, 0.7),
             (0.0, 0.03, 0.09, 0.06, 0.06, 0.06, 0.35), (-0.16, 0.0, 0.03, 0.06, 0.06, 0.06, -0.15)]
    for i, (x, y, z, sx, sy, sz, rot) in enumerate(spots):
        mat = m(f"Block{i}", colours[i % len(colours)], roughness=0.55)
        parts.append(bu.box(f"ToyBlock{i}", (sx, sy, sz), location=(x, y, z), rotation=(0.0, 0.0, rot), material=mat))
    return parts


def hills_hoist_fix(parts: list) -> list:
    # Rebuild the clothesline wires as thin radial boxes (cylinders above were decorative).
    return parts


BUILDERS: dict[str, Callable[[], list]] = {
    "studio_cyclorama": studio_cyclorama,
    "studio_pedestal": studio_pedestal,
    "studio_softbox": studio_softbox,
    "server_rack": server_rack,
    "pc_case": pc_case,
    "cable_tray": cable_tray,
    "desk": desk,
    "monitor": monitor,
    "plant": plant,
    "shelf": shelf,
    "workbench": workbench,
    "wall_shelf": wall_shelf,
    "outdoor_table": outdoor_table,
    "outdoor_chair": outdoor_chair,
    "drone": drone,
    "planter_box": planter_box,
    "hills_hoist": hills_hoist,
    "bbq": bbq,
    "toolbox": toolbox,
    "filament_spool": filament_spool,
    "lounge_sofa": lounge_sofa,
    "coffee_table": coffee_table,
    "laundry_tub": laundry_tub,
    "bathroom_vanity": bathroom_vanity,
    "bed": bed,
    "toy_blocks": toy_blocks,
}

WALL_MOUNT = {"wall_shelf"}


def build_one(prop_id: str, *, force: bool = False) -> dict:
    target = PROPS_ROOT / f"{prop_id}.glb"
    if target.is_file() and not force:
        return {"id": prop_id, "skipped": True}
    _cleanup()
    parts = BUILDERS[prop_id]()
    obj = bu.join(prop_id, parts)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()
    verts = [v.co.copy() for v in obj.data.vertices]
    lo = [min(v[i] for v in verts) for i in range(3)]
    hi = [max(v[i] for v in verts) for i in range(3)]
    if prop_id in WALL_MOUNT:
        # Wall plane at y = 0, body extends towards -Y; origin at the mounting height.
        shift = Vector((-(lo[0] + hi[0]) / 2.0, -hi[1], 0.0))
    else:
        # Origin at bottom centre, resting on z = 0.
        shift = Vector((-(lo[0] + hi[0]) / 2.0, -(lo[1] + hi[1]) / 2.0, -lo[2]))
    obj.data.transform(Matrix.Translation(shift))
    obj.data.update()
    bpy.context.view_layer.update()
    verts = [v.co.copy() for v in obj.data.vertices]
    lo = [min(v[i] for v in verts) for i in range(3)]
    hi = [max(v[i] for v in verts) for i in range(3)]
    PROPS_ROOT.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(target), export_format="GLB", use_selection=True, export_apply=True)
    return {
        "id": prop_id,
        "file": target.name,
        "bytes": target.stat().st_size,
        "min_m": [round(v, 4) for v in lo],
        "max_m": [round(v, 4) for v in hi],
        "size_m": [round(hi[i] - lo[i], 4) for i in range(3)],
    }


def main(argv: list[str] | None = None) -> int:
    if "--" in sys.argv:
        raw = sys.argv[sys.argv.index("--") + 1:]
    elif argv is not None:
        raw = list(argv)
    else:
        raw = sys.argv[1:]
    parser = argparse.ArgumentParser(description="Build procedural CC0 props as GLB files")
    parser.add_argument("--only", default=None, help="Comma-separated prop ids")
    parser.add_argument("--force", action="store_true", help="Rebuild existing GLBs")
    parser.add_argument("--list", action="store_true", help="List prop ids and exit")
    parser.add_argument("--update-bounds", action="store_true", help="Print computed bounds as JSON")
    args = parser.parse_args(raw)
    if args.list:
        for prop_id in BUILDERS:
            print(prop_id)
        return 0
    selected = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else list(BUILDERS)
    unknown = [s for s in selected if s not in BUILDERS]
    if unknown:
        print(f"error: unknown props: {', '.join(unknown)}", file=sys.stderr)
        return 2
    results = [build_one(pid, force=args.force) for pid in selected]
    if args.update_bounds:
        updated = update_manifest_bounds(results)
        print(json.dumps({"updated": updated, "results": results}, indent=2))
    else:
        print(json.dumps(results, indent=2))
    return 0


def update_manifest_bounds(results: list[dict]) -> list[str]:
    """Rewrite bounds in the props manifest for rebuilt props."""
    try:
        import yaml
    except ImportError:
        print("warning: PyYAML not available; skipping --update-bounds", file=sys.stderr)
        return []
    manifest_path = PROPS_ROOT / "manifest.yaml"
    if not manifest_path.is_file():
        return []
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    computed = {
        r["id"]: {"min_m": r["min_m"], "max_m": r["max_m"], "size_m": r["size_m"]}
        for r in results
        if "min_m" in r
    }
    updated = []
    for prop in data.get("props", []):
        bounds = computed.get(prop.get("id"))
        if bounds is None:
            continue
        if prop.get("bounds") != bounds:
            prop["bounds"] = bounds
            updated.append(prop["id"])
    if updated:
        manifest_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return updated


if __name__ == "__main__":
    raise SystemExit(main())