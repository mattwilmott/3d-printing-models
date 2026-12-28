"""Australian backyard swimming pool: paving, water, glass fence and summer loungers."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _pool_shell(scene: bpy.types.Scene):
    """Concrete pool shell, tiled waterline and ripple water surface."""
    shell = P.M("PoolConcrete", "#C9C3B7", roughness=0.8, family="concrete")
    tile = P.M("PoolTile", "#3C7C95", roughness=0.3, family="tile")
    water = P.pool_water(scene, size=(4.4, 7.6), location=(0.0, 0.9, 0.06), name="PoolWater")
    # Coping stones around the pool edge.
    parts = [
        bu.box("PoolCoping_L", (0.42, 8.5, 0.09), (-2.45, 0.9, 0.045), material=shell, bevel=0.03),
        bu.box("PoolCoping_R", (0.42, 8.5, 0.09), (2.45, 0.9, 0.045), material=shell, bevel=0.03),
        bu.box("PoolCoping_F", (5.3, 0.42, 0.09), (0.0, -3.13, 0.045), material=shell, bevel=0.03),
        bu.box("PoolCoping_B", (5.3, 0.42, 0.09), (0.0, 4.93, 0.045), material=shell, bevel=0.03),
    ]
    # Waterline tile band just inside the coping.
    bu.box("PoolWaterline_L", (0.06, 8.2, 0.16), (-2.2, 0.9, 0.07), material=tile)
    bu.box("PoolWaterline_R", (0.06, 8.2, 0.16), (2.2, 0.9, 0.07), material=tile)
    # Steps and handrail at the shallow end.
    for i, z in enumerate((0.03, -0.12, -0.3)):
        bu.box(f"PoolStep_{i}", (1.1, 0.42, 0.16), (-1.35, -2.35 - i * 0.38, z), material=tile, bevel=0.02)
    rail = P.M("PoolHandrail", "#C8CDD1", roughness=0.25, metallic=0.9, family="metal_brushed")
    bu.cylinder("HandrailPostL", 0.025, 0.95, (-1.85, -2.15, 0.47), material=rail, segments=12)
    bu.cylinder("HandrailPostR", 0.025, 0.95, (-0.85, -2.15, 0.47), material=rail, segments=12)
    bu.cylinder("HandrailTop", 0.025, 1.05, (-1.35, -2.15, 0.95), rotation=(0, math.radians(90), 0), material=rail, segments=12)
    bu.cylinder("HandrailRungL", 0.022, 0.55, (-1.85, -2.05, 0.7), rotation=(math.radians(70), 0, 0), material=rail, segments=10)
    bu.cylinder("HandrailRungR", 0.022, 0.55, (-0.85, -2.05, 0.7), rotation=(math.radians(70), 0, 0), material=rail, segments=10)
    return water


def _fence(scene: bpy.types.Scene):
    """Frameless glass pool fence with stainless spigots (Australian compliance)."""
    glass = P.M("PoolFenceGlass", "#BFE0E8", roughness=0.03, transmission=0.85, alpha=0.28)
    steel = P.M("PoolFenceSteel", "#C9CED2", roughness=0.22, metallic=0.92)
    back_y = 5.6
    for i in range(5):
        x = -4.8 + i * 2.4
        bu.box(f"PoolFencePanelBack_{i}", (2.3, 0.012, 1.25), (x, back_y, 0.66), material=glass)
        bu.box(f"PoolFenceSpigotB_{i}", (0.06, 0.05, 0.16), (x - 1.0, back_y, 0.08), material=steel)
        bu.box(f"PoolFenceSpigotB2_{i}", (0.06, 0.05, 0.16), (x + 1.0, back_y, 0.08), material=steel)
    for i in range(3):
        y = 1.4 + i * 2.05
        bu.box(f"PoolFencePanelSide_{i}", (0.012, 2.0, 1.25), (4.95, y, 0.66), material=glass)
        bu.box(f"PoolFenceSpigotS_{i}", (0.05, 0.06, 0.16), (4.95, y - 0.8, 0.08), material=steel)
        bu.box(f"PoolFenceSpigotS2_{i}", (0.05, 0.06, 0.16), (4.95, y + 0.8, 0.08), material=steel)
    bu.box("PoolFenceGate", (1.1, 0.012, 1.25), (1.25, back_y - 0.02, 0.66), material=glass)
    bu.cylinder("PoolFenceHandle", 0.018, 0.22, (1.68, back_y - 0.08, 1.02), rotation=(0, 0, math.radians(90)), material=steel, segments=10)


def _lounger(name: str, location, rotation_z: float, colour: str = "#F2EEE2"):
    frame = P.M("LoungerFrame", "#E8E7E2", roughness=0.35, metallic=0.4, family="metal_brushed")
    cushion = P.M(f"LoungerCushion_{colour}", colour, roughness=0.85, sheen=0.3, family="fabric")
    parent = bu.new_empty(name, location=location, rotation=(0, 0, rotation_z), size=0.2)
    parts = [
        bu.box(f"{name}_Seat", (0.68, 1.45, 0.08), (0, 0.2, 0.34), material=cushion, bevel=0.03),
        bu.box(f"{name}_Back", (0.68, 0.85, 0.08), (0, -0.85, 0.58), (math.radians(-48), 0, 0), cushion, bevel=0.03),
        bu.box(f"{name}_FrameL", (0.04, 2.1, 0.05), (-0.34, 0.0, 0.25), material=frame, bevel=0.01),
        bu.box(f"{name}_FrameR", (0.04, 2.1, 0.05), (0.34, 0.0, 0.25), material=frame, bevel=0.01),
    ]
    for sx in (-0.3, 0.3):
        for sy in (-0.85, 0.85):
            parts.append(bu.cylinder(f"{name}_Leg_{sx}_{sy}", 0.025, 0.25, (sx, sy, 0.125), material=frame, segments=10))
    for o in parts:
        o.parent = parent
    return parent


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "midday", sun_scale=0.85, sky_scale=0.78)

    # Concrete surrounds and lawn beyond the fence.
    P.paving_plane(scene, size=(22.0, 18.0), location=(0.0, 1.5, 0.0), colour="#BEB7A8", name="PoolPaving", tile=0.55)
    P.grass_plane(scene, size=(30.0, 14.0), location=(0.0, 12.0, 0.002), colour="#74924A", name="PoolLawn")
    _pool_shell(scene)
    _fence(scene)

    # Loungers beside the pool and a small side table with drinks.
    _lounger("LoungerA", (3.65, 0.4, 0.004), math.radians(88), colour="#F2EEE2")
    _lounger("LoungerB", (3.65, 2.35, 0.004), math.radians(92), colour="#E9DFC6")
    bu.box("PoolSideTable", (0.42, 0.42, 0.04), (3.65, -1.0, 0.42), material=P.M("PoolSideTable", "#F1EDE2", roughness=0.4), bevel=0.015)
    bu.cylinder("PoolSideTableLeg", 0.03, 0.4, (3.65, -1.0, 0.2), material=P.M("PoolSideTableLeg", "#B5B8BB", roughness=0.35, metallic=0.7), segments=12)
    P.mug(location=(3.6, -1.02, 0.44), colour="#2A9D8F", name="PoolDrink")
    P.esky(location=(-3.25, 0.9, 0.004), rotation=(0, 0, math.radians(12)), colour="#2F7DB5")

    # Pool umbrella canopy shading part of the paved area.
    P.beach_umbrella(location=(-3.3, -1.6, 0.004), rotation=(0, 0, 0), name="PoolUmbrella", colour="#2A9D8F")

    # Tropical-style potted plants and Australian natives in the surrounds.
    P.plant_pot(location=(-3.6, 4.3, 0.004), scale=1.5, pot_colour="#C9B79E", name="PoolPlantA", seed=3)
    P.plant_pot(location=(3.6, 4.6, 0.004), scale=1.35, pot_colour="#B5694B", name="PoolPlantB", seed=8)
    for i, (x, r) in enumerate(((-5.0, 0.45), (5.0, 0.5), (-1.8, 0.4))):
        bu.sphere(f"PoolBush_{i}", r, (x, 6.9, r * 0.6), material=P.M(f"PoolBush_{i}", ["#5F7A48", "#6F8852", "#4E6B3E"][i], roughness=0.88, family="leaves"), segments=14, rings=9, scale=(1.2, 0.9, 0.8))

    # Timber boundary fence and gum trees behind the pool.
    P.colorbond_fence(scene, x0=-10.0, x1=10.0, y=7.2, height=1.9, colour=P.COLORBOND["shale_grey"], name="PoolBoundaryFence")
    P.eucalypt(location=(-5.8, 9.8, 0.0), height=11.0, seed=5, name="PoolGumA", spread=3.4)
    P.eucalypt(location=(5.5, 10.6, 0.0), height=10.0, seed=9, name="PoolGumB", spread=3.0)
    P.hills_hoist(location=(7.6, 1.5, 0.0), scale=0.95, seed=3)

    # Pool water caustic bounce, sky fill.
    bu.area_light("PoolBounce", location=(0.0, 0.5, 1.2), target=(0.0, 0.9, 2.4), energy=160.0, size=4.0, color=(0.72, 0.92, 1.0))
    bu.area_light("PoolFill", location=(-2.0, -3.5, 2.8), target=(0.0, 0.4, 0.5), energy=170.0, size=3.2, color=(1.0, 0.97, 0.92), temperature=5800)

    return scene_meta(
        slot=(4.15, 1.45, 0.004),
        placement="floor",
        wall=(3.6, -2.7, 1.05),
        camera=P.camera_cfg(lens=44.0, margin=1.46, elevation_offset=8.0),
        exposure=env["exposure"] - 0.55,
        description="Australian backyard swimming pool with paving, glass fence, loungers, umbrella and gum trees",
    )
