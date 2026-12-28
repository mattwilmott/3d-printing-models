"""Lifelike homelab scene: rack shelf with server gear and status LEDs."""

from __future__ import annotations

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _server_unit(name: str, width: float, depth: float, height: float, location, bays: int = 8, leds: bool = True):
    body_mat = P.M("RackChassis", "#23262A", roughness=0.42, metallic=0.55, family="metal_painted")
    face_mat = P.M("RackFace", "#2E3237", roughness=0.38, metallic=0.5, family="metal_painted")
    vent_mat = P.M("RackVent", "#101214", roughness=0.8)
    parts = [
        bu.box(f"{name}_Body", (width, depth, height), location, material=body_mat, bevel=0.008),
        bu.box(f"{name}_Face", (width, 0.02, height * 0.94), (location[0], location[1] - depth / 2 - 0.008, location[2]), material=face_mat, bevel=0.004),
    ]
    bay_w = (width - 0.16) / bays
    for i in range(bays):
        x = location[0] - width / 2 + 0.08 + bay_w * (i + 0.5)
        parts.append(bu.box(f"{name}_Bay_{i}", (bay_w * 0.82, 0.012, height * 0.68), (x, location[1] - depth / 2 - 0.02, location[2]), material=vent_mat, bevel=0.003))
        if leds:
            col = "#5CFF7E" if i % 3 else "#FFB347"
            parts.append(bu.box(f"{name}_LED_{i}", (0.012, 0.006, 0.012), (x + bay_w * 0.3, location[1] - depth / 2 - 0.026, location[2] + height * 0.3), material=P.emissive_material(f"LED_{col}", col, 4.0)))
    for o in parts:
        o.parent = None
    return bu.join(name, parts)


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    P.room(scene, width=4.4, depth=3.4, height=2.5, floor_colour="#6C645B", wall_colour="#D7D3CA", floor_reflect=0.2)
    P.skirting(scene, 4.4, 3.4)

    # Open-frame 12U rack on the back wall, with shelf at 0.92 m for the model.
    steel = P.M("RackSteel", "#1E2124", roughness=0.4, metallic=0.6, family="metal_brushed")
    rack_x, rack_y = 0.0, 1.25
    for sx in (-0.30, 0.30):
        for sy in (-0.22, 0.22):
            bu.box(f"RackPost_{sx}_{sy}", (0.04, 0.04, 1.6), (rack_x + sx, rack_y + sy, 0.8), material=steel, bevel=0.005)
    for z in (0.12, 0.62, 1.18, 1.56):
        bu.box(f"RackRail_{z}", (0.64, 0.04, 0.04), (rack_x, rack_y - 0.22, z), material=steel)
        bu.box(f"RackRailB_{z}", (0.64, 0.04, 0.04), (rack_x, rack_y + 0.22, z), material=steel)

    # Shelf where the model sits.
    shelf_mat = P.M("RackShelf", "#30353A", roughness=0.45, metallic=0.4, family="metal_painted")
    bu.box("RackShelf", (0.68, 0.5, 0.025), (rack_x, rack_y, 1.16), material=shelf_mat, bevel=0.005)
    bu.box("RackShelfLip", (0.68, 0.02, 0.05), (rack_x, rack_y - 0.25, 1.18), material=shelf_mat, bevel=0.005)

    # Lower shelf: NAS box, UPS, switch.
    _server_unit("NAS", 0.34, 0.34, 0.24, (-0.14, rack_y + 0.02, 0.75), bays=5)
    _server_unit("Switch", 0.44, 0.22, 0.05, (0.08, rack_y - 0.02, 1.00), bays=10)
    bu.box("UPS", (0.26, 0.32, 0.3), (-0.18, rack_y + 0.02, 0.28), material=P.M("UPSCase", "#1C1E21", roughness=0.5, family="plastic_matte"), bevel=0.012)
    bu.box("UPSScreen", (0.09, 0.004, 0.04), (-0.18, rack_y - 0.145, 0.33), material=P.emissive_material("UPSScreen", "#5CC9FF", 2.2))
    for i in range(4):
        bu.box(f"UPSLed_{i}", (0.012, 0.004, 0.012), (-0.23 + i * 0.035, rack_y - 0.145, 0.26), material=P.emissive_material(f"UPSLed_{i}", "#5CFF7E" if i < 3 else "#FFB347", 4.0))

    # Patch cables (semi-circular sweeps) from switch to server.
    cable_cols = ["#2E86AB", "#E4B363", "#C94C4C", "#4E9F6B", "#8858A8"]
    for i in range(7):
        x = -0.12 + i * 0.04
        mat = P.M(f"PatchCable_{i}", cable_cols[i % len(cable_cols)], roughness=0.55, family="plastic_matte")
        segs = 6
        for s in range(segs):
            t0, t1 = s / segs, (s + 1) / segs
            import math

            a0, a1 = math.pi * t0, math.pi * t1
            x0 = x + 0.1 * t0 + 0.012 * math.sin(a0)
            z0 = 1.03 + 0.13 * math.sin(a0)
            x1 = x + 0.1 * t1 + 0.012 * math.sin(a1)
            z1 = 1.03 + 0.13 * math.sin(a1)
            bu.cylinder(f"Cable_{i}_{s}", 0.004, 0.028, ((x0 + x1) / 2, rack_y - 0.16, (z0 + z1) / 2), (0, math.pi / 2, 0), mat, segments=8)

    # Desk with monitor on the left showing homelab dashboard.
    desk_top = P.M("DeskTimber", P.TIMBER["spotted_gum"], roughness=0.45, family="wood")
    bu.box("DeskTop", (1.5, 0.7, 0.04), (-1.25, 0.95, 0.74), material=desk_top, bevel=0.01)
    for sx in (-1.95, -0.55):
        bu.box(f"DeskLeg_{sx}", (0.05, 0.6, 0.72), (sx, 0.95, 0.36), material=P.M("DeskLeg", "#2A2C2F", roughness=0.5, family="metal_painted"))
    P.monitor(location=(-1.25, 1.12, 0.76), width=0.62, screen_colour="#1F4E6C", screen_strength=1.5)
    P.keyboard(location=(-1.25, 0.85, 0.76), width=0.42)
    P.mug(location=(-0.82, 0.86, 0.76), colour="#D98C7A")
    P.gpo(location=(-1.8, 1.7, 0.95), name="GPO_Homelab")
    P.light_switch(location=(-2.05, 1.7, 1.1), name="LightSwitch_Homelab")

    # Hanging network cable tray / conduit and cool server room ambience.
    P.scene_world(scene, colour=(0.06, 0.075, 0.1, 1.0), strength=1.6, hdri="interior", hdri_strength=0.35)
    bu.area_light("RackKey", location=(-0.9, 0.4, 2.1), target=(0.0, 1.2, 1.1), energy=420.0, size=1.4, color=(0.85, 0.92, 1.0), temperature=6800)
    bu.area_light("RackWarm", location=(1.3, 1.0, 1.9), target=(0.0, 1.25, 1.2), energy=200.0, size=0.9, color=(1.0, 0.86, 0.7))
    bu.area_light("RackFrontFill", location=(0.0, 0.2, 1.5), target=(0.0, 1.25, 1.15), energy=140.0, size=0.8, color=(0.95, 0.97, 1.0))
    bu.point_light("RackGlowGreen", location=(0.0, 1.0, 0.9), energy=6.0, color=(0.35, 1.0, 0.5), radius=0.15)
    bu.point_light("RackGlowBlue", location=(-0.1, 1.0, 1.10), energy=4.0, color=(0.4, 0.75, 1.0), radius=0.12)

    return scene_meta(
        slot=(rack_x, rack_y, 1.173),
        placement="floor",
        camera=P.camera_cfg(lens=52.0, margin=1.32, elevation_offset=3.0),
        exposure=0.55,
        description="Homelab open rack shelf with NAS, patch switch, UPS and status LEDs",
    )
