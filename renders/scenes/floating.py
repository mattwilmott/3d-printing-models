"""Clean floating product render: product on air with rim lights and a soft shadow."""

from __future__ import annotations

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    if P.is_pbr_enabled():
        bu.world_with_hdri(
            scene,
            "studio_softbox",
            strength=0.4,
            background=(0.09, 0.1, 0.115, 1.0),
            assets_root=P.pbr_context().get("assets_root"),
        )
    else:
        bu.world_with_gradient(scene, top=(0.02, 0.024, 0.03, 1.0), bottom=(0.16, 0.18, 0.2, 1.0), strength=1.0)

    # Large shadow catcher plane below the product, fading to the background.
    floor = bu.plane("ShadowFloor", (8.0, 8.0), location=(0.0, 0.0, 0.0), material=P.M("ShadowFloorMat", "#272A2E", roughness=0.85))
    bu.shadow_catcher(floor)

    # Slot sits 0.32 m above the floor so the product floats.
    slot = (0.0, 0.0, 0.32)

    # Product-on-air lighting: strong rim strips either side, soft top key, cool under-fill.
    bu.area_light("RimLeft", location=(-1.5, 1.3, 1.0), target=(0.0, 0.0, 0.32), energy=640.0, size=0.35, size_y=1.4, color=(0.82, 0.9, 1.0))
    bu.area_light("RimRight", location=(1.5, 1.2, 1.05), target=(0.0, 0.0, 0.32), energy=640.0, size=0.35, size_y=1.4, color=(1.0, 0.92, 0.84))
    bu.area_light("TopKey", location=(0.0, -1.3, 2.4), target=(0.0, 0.0, 0.32), energy=300.0, size=1.5, color=(1.0, 1.0, 1.0))
    bu.area_light("UnderGlow", location=(0.0, -0.9, 0.06), target=(0.0, 0.0, 0.32), energy=70.0, size=1.4, color=(0.55, 0.68, 0.9))

    return scene_meta(
        slot=slot,
        placement="centre",
        camera=P.camera_cfg(lens=62.0, margin=1.3, elevation_offset=-8.0, angles={"top": (24.0, 62.0)}),
        exposure=0.15,
        description="Product floating on air with rim lighting and a soft floor shadow",
    )
