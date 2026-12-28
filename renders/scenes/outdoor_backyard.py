"""Outdoor Australian backyard: lawn, Colorbond fence, Hills hoist and gum trees."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _outdoor_chair(name: str, location, rotation_z: float = 0.0):
    timber = P.M("OutdoorChairTimber", P.TIMBER["jarrah"], roughness=0.55, family="wood")
    parent = bu.new_empty(name, location=location, rotation=(0, 0, rotation_z), size=0.2)
    parts = [
        bu.box(f"{name}_Seat", (0.46, 0.44, 0.035), (0, 0, 0.44), material=timber, bevel=0.01),
        bu.box(f"{name}_Back", (0.46, 0.03, 0.42), (0, 0.22, 0.68), (math.radians(-12), 0, 0), timber, bevel=0.01),
    ]
    for sx in (-0.19, 0.19):
        for sy in (-0.18, 0.18):
            parts.append(bu.box(f"{name}_Leg_{sx}_{sy}", (0.04, 0.04, 0.44), (sx, sy, 0.22), material=timber, bevel=0.006))
        parts.append(bu.box(f"{name}_Arm_{sx}", (0.05, 0.44, 0.03), (sx, 0, 0.62), material=timber, bevel=0.008))
        parts.append(bu.box(f"{name}_ArmPost_{sx}", (0.04, 0.04, 0.2), (sx, -0.18, 0.53), material=timber, bevel=0.006))
    for o in parts:
        o.parent = parent
    return parent


def _slat_table(name: str, location, width: float = 1.55, depth: float = 0.85, height: float = 0.74):
    timber = P.bump_material("BackyardTableTimber", P.TIMBER["blackbutt"], roughness=0.5, scale=9.0, direction="X", strength=0.22, distortion=2.4, noise_detail=4.0, distance=0.002, family="wood")
    frame = P.M("BackyardTableFrame", "#2B2D30", roughness=0.45, metallic=0.5)
    parts = []
    slats = 7
    gap = 0.012
    slat_w = (depth - gap * (slats - 1)) / slats
    for i in range(slats):
        y = -depth / 2 + slat_w / 2 + i * (slat_w + gap)
        parts.append(bu.box(f"{name}_Slat_{i}", (width, slat_w, 0.03), (location[0], location[1] + y, location[2] + height - 0.015), material=timber, bevel=0.006))
    for sx in (-width / 2 + 0.1, width / 2 - 0.1):
        for sy in (-depth / 2 + 0.09, depth / 2 - 0.09):
            parts.append(bu.box(f"{name}_Leg_{sx}_{sy}", (0.05, 0.05, height - 0.03), (location[0] + sx, location[1] + sy, location[2] + (height - 0.03) / 2), material=frame, bevel=0.006))
        parts.append(bu.box(f"{name}_Rail_{sx}", (0.035, depth - 0.1, 0.035), (location[0] + sx, location[1], location[2] + 0.12), material=frame))
    return parts


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "morning")

    # Lawn and paved entertaining patio.
    P.grass_plane(scene, size=(24.0, 22.0), location=(0.0, 4.0, 0.0), colour="#6F8F4B", name="BackyardLawn")
    P.paving_plane(scene, size=(5.0, 3.6), location=(0.0, 0.75, 0.004), colour="#B8B0A2", name="PatioPaving", tile=0.6)
    # Garden bed along the fence with dark mulch.
    bu.box("GardenBed", (7.0, 0.55, 0.07), (0.0, 2.55, 0.035), material=P.bump_material("Mulch", "#4A3A2C", roughness=0.95, scale=45.0, strength=0.7, wave=False, distance=0.01, family="gravel"), bevel=0.02)

    # Colorbond boundary fence across the back with capping and posts.
    P.colorbond_fence(scene, x0=-6.5, x1=6.5, y=2.95, height=1.85, colour=P.COLORBOND["basalt"])

    # Slatted outdoor table (model slot), chairs and umbrella.
    table_x, table_y = 0.0, 0.55
    for part in _slat_table("BackyardTable", (table_x, table_y, 0.0)):
        pass
    _outdoor_chair("ChairLeft", (-1.18, 0.6, 0.0), rotation_z=math.radians(82))
    _outdoor_chair("ChairRight", (1.18, 0.5, 0.0), rotation_z=math.radians(-82))
    _outdoor_chair("ChairBack", (0.05, 1.32, 0.0), rotation_z=math.radians(178))
    # Umbrella in a weighted base beside the table.
    bu.cylinder("UmbrellaBase", 0.24, 0.09, (-0.95, 1.55, 0.045), material=P.M("UmbrellaBase", "#3A3D40", roughness=0.6), segments=24)
    bu.cylinder("UmbrellaPole", 0.022, 2.45, (-0.95, 1.55, 1.25), material=P.M("UmbrellaPole", "#D8D8D4", roughness=0.35, metallic=0.6), segments=14)
    canopy = P.M("BackyardUmbrellaCanopy", P.COLORBOND["surfmist"], roughness=0.85, family="fabric")
    bu.cylinder("UmbrellaCanopy", 1.45, 0.48, (-0.95, 1.55, 2.4), material=canopy, segments=24, radius2=0.05)

    # BBQ and esky on the patio edge.
    P.bbq(location=(-2.1, 1.25, 0.004), rotation=(0, 0, math.radians(15)))
    P.esky(location=(1.75, 0.15, 0.004), rotation=(0, 0, math.radians(-20)), colour="#2F7DB5")

    # Hills hoist rotary clothesline and summer washing in the yard.
    P.hills_hoist(location=(3.1, 1.55, 0.0), scale=1.0, seed=5)

    # Native planting: potted gums on the patio and shrubs in the garden bed.
    P.plant_pot(location=(-1.65, 2.1, 0.07), scale=1.25, pot_colour="#B5694B", name="PatioGumPot", seed=4)
    P.plant_pot(location=(2.35, 2.25, 0.07), scale=1.05, pot_colour="#C9B79E", name="PatioPot", seed=9)
    shrub_cols = ["#5F7A48", "#74895A", "#4F6B40"]
    for i, (x, r) in enumerate(((-2.6, 0.34), (-1.2, 0.28), (0.9, 0.3), (4.0, 0.36))):
        shrub = bu.sphere(f"NativeShrub_{i}", r, (x, 2.5, 0.07 + r * 0.55), material=P.M(f"Shrub_{i}", shrub_cols[i % 3], roughness=0.85, family="leaves"), segments=16, rings=10, scale=(1.2, 0.8, 0.75))

    # Tall eucalypts beyond the fence.
    P.eucalypt(location=(-3.8, 4.5, 0.0), height=8.5, seed=3, name="BackyardGumA", spread=2.8)
    P.eucalypt(location=(4.2, 4.9, 0.0), height=9.5, seed=7, name="BackyardGumB", spread=3.2)
    P.eucalypt(location=(0.6, 6.2, 0.0), height=10.5, seed=11, name="BackyardGumC", spread=3.4)

    # Soft bounce fill from the lawn side.
    bu.area_light("YardFill", location=(-2.5, -2.0, 2.6), target=(0.0, 0.9, 0.85), energy=120.0, size=3.0, color=(0.92, 0.96, 1.0), temperature=6200)

    return scene_meta(
        slot=(table_x, table_y, 0.741),
        placement="floor",
        wall=(1.35, 2.93, 1.22),
        camera=P.camera_cfg(lens=48.0, margin=1.42, elevation_offset=6.0),
        exposure=env["exposure"],
        description="Sunny Australian backyard with lawn, Colorbond fence, Hills hoist, gum trees and outdoor table",
    )
