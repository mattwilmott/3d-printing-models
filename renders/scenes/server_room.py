"""Lifelike server room aisle with racks, patch cabling and cool lighting."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _rack(name: str, location, height: float = 2.1, width: float = 0.66, depth: float = 1.05, units: int = 12, seed: int = 0, active_leds: bool = True):
    r = bu.rng(seed)
    steel = P.M("SR_RackSteel", "#16181B", roughness=0.42, metallic=0.6, family="metal_painted")
    mesh_mat = P.M("SR_RackMesh", "#0D0F11", roughness=0.75, family="metal_painted")
    face_mat = P.M("SR_FacePlate", "#24282D", roughness=0.38, metallic=0.5, family="metal_painted")
    x0, y0, z0 = location
    parts = [
        bu.box(f"{name}_Frame", (width, depth, height), (x0, y0, z0 + height / 2), material=steel, bevel=0.012),
        bu.box(f"{name}_Front", (width - 0.04, 0.02, height - 0.12), (x0, y0 - depth / 2 - 0.005, z0 + height / 2), material=mesh_mat),
    ]
    unit_h = (height - 0.2) / units
    for i in range(units):
        z = z0 + 0.12 + unit_h * (i + 0.5)
        parts.append(bu.box(f"{name}_Unit_{i}", (width - 0.1, 0.02, unit_h * 0.78), (x0, y0 - depth / 2 - 0.02, z), material=face_mat, bevel=0.004))
        if active_leds and i % 2 == 0:
            col = "#4CFF7A" if i % 4 == 0 else "#FFB048"
            for k in range(4):
                parts.append(bu.box(f"{name}_LED_{i}_{k}", (0.012, 0.006, 0.012), (x0 - 0.18 + k * 0.045, y0 - depth / 2 - 0.033, z + unit_h * 0.25), material=P.emissive_material(f"SR_LED_{col}", col, 5.0)))
            parts.append(bu.box(f"{name}_Vent_{i}", (0.3, 0.006, unit_h * 0.4), (x0 + 0.05, y0 - depth / 2 - 0.032, z - unit_h * 0.1), material=mesh_mat))
            if r.random() < 0.5:
                parts.append(bu.cylinder(f"{name}_Port_{i}", 0.018, 0.014, (x0 + 0.21, y0 - depth / 2 - 0.034, z + unit_h * 0.2), (math.radians(90), 0, 0), P.M("SR_Port", "#0F3157", roughness=0.3), segments=10))
    return bu.join(name, parts)


def _overhead_tray(y: float, length: float = 7.0, height: float = 2.35):
    steel = P.M("SR_Tray", "#8E9397", roughness=0.35, metallic=0.85, family="metal_brushed")
    objs = []
    for x in (-length / 2, length / 2):
        pass
    for i in range(int(length / 0.9)):
        x = -length / 2 + 0.45 + i * 0.9
        objs.append(bu.box(f"TrayHanger_{i}", (0.02, 0.04, 0.3), (x, y, height + 0.2), material=steel))
    objs.append(bu.box("TrayRail", (length, 0.32, 0.04), (0.0, y, height), material=steel))
    cable_cols = ["#2C7BB6", "#F2C14E", "#C94C4C", "#4E9F6B", "#8E6BBF", "#D9D9D9"]
    for i in range(10):
        mat = P.M(f"SR_Cable_{i}", cable_cols[i % len(cable_cols)], roughness=0.55, family="plastic_matte")
        objs.append(bu.box(f"TrayCable_{i}", (length * 0.95, 0.018, 0.018), (0.0, y - 0.12 + i * 0.026, height + 0.035 + (i % 3) * 0.012), material=mat, bevel=0.006))
    return bu.join("OverheadTray", objs)


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    P.room(scene, width=3.4, depth=6.4, height=3.0, floor_colour="#555A60", wall_colour="#D5D8DB", floor_reflect=0.25)
    # Raised floor tile grid.
    tile_mat = P.M("SR_RaisedTile", "#3F444A", roughness=0.5, family="tile")
    for i in range(8):
        for j in range(14):
            bu.box(f"FloorTile_{i}_{j}", (0.38, 0.44, 0.004), (-1.54 + i * 0.44, -2.7 + j * 0.42, 0.006), material=tile_mat)

    # Racks down the left and right sides, facing the aisle (model shelf in the centre rack row).
    for i in range(3):
        y = 1.5 - i * 1.25
        _rack(f"RackL_{i}", (-1.25, y, 0.0), seed=10 + i)
        _rack(f"RackR_{i}", (1.25, y, 0.0), seed=30 + i)

    # Centre pedestal / rack top where the model sits (height 0.95 m, in the aisle).
    steel = P.M("SR_Pedestal", "#1D2024", roughness=0.42, metallic=0.55, family="metal_painted")
    bu.box("CentreCabinet", (0.82, 0.62, 0.93), (0.0, 1.02, 0.465), material=steel, bevel=0.012)
    bu.box("CentreTop", (0.88, 0.68, 0.03), (0.0, 1.02, 0.945), material=P.M("SR_Top", "#2A2E33", roughness=0.35, metallic=0.4, family="plastic_matte"), bevel=0.008)
    bu.box("CentreFront", (0.72, 0.02, 0.78), (0.0, 0.70, 0.47), material=P.M("SR_Perf", "#101214", roughness=0.7, family="plastic_matte"))
    for i in range(6):
        bu.box(f"CentreLogo_{i}", (0.44, 0.006, 0.014), (0.0, 0.688, 0.15 + i * 0.022), material=P.M("SR_Vent", "#2A2D31", roughness=0.6))

    _overhead_tray(y=0.4, length=6.0, height=2.4)
    _overhead_tray(y=1.9, length=6.0, height=2.45)

    # Cool fluorescent/LED tube fixtures along the ceiling.
    tube = P.emissive_material("SR_LightTube", "#DDEEFF", 6.0)
    for y in (-1.6, 0.0, 1.6):
        for x in (-0.5, 0.5):
            bu.box(f"LightFixture_{y}_{x}", (0.08, 1.1, 0.04), (x, y, 2.86), material=tube)
    P.scene_world(scene, colour=(0.015, 0.02, 0.028, 1.0), strength=0.35, hdri="interior", hdri_strength=0.15)
    bu.area_light("ServerKey", location=(-0.6, -0.4, 2.45), target=(0.0, 1.0, 0.95), energy=190.0, size=1.6, size_y=0.4, color=(0.82, 0.9, 1.0), temperature=6800)
    bu.area_light("ServerFill", location=(0.9, 0.4, 2.2), target=(0.0, 1.0, 0.95), energy=85.0, size=1.2, color=(0.75, 0.86, 1.0))
    bu.area_light("ServerRim", location=(0.0, 2.3, 2.0), target=(0.0, 1.0, 0.95), energy=120.0, size=0.8, color=(0.7, 0.85, 1.0))
    bu.point_light("LedBounceA", location=(-0.9, 0.2, 1.2), energy=14.0, color=(0.3, 0.9, 0.55), radius=0.2)
    bu.point_light("LedBounceB", location=(0.9, 0.1, 1.3), energy=12.0, color=(0.35, 0.65, 1.0), radius=0.2)

    return scene_meta(
        slot=(0.0, 1.02, 0.961),
        placement="floor",
        camera=P.camera_cfg(lens=46.0, margin=1.35, elevation_offset=3.0),
        exposure=-0.15,
        description="Server room aisle with racks, overhead cable tray and cool LED lighting",
    )
