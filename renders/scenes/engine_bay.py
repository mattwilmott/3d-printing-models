"""Lifelike open-bonnet engine bay of an Australian 4WD."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    # Outdoor sun lighting with the bonnet propped open.
    sky = P.sun_and_sky(scene, "afternoon", sun_scale=0.85, sky_scale=0.75)

    # Ground: concrete driveway.
    P.paving_plane(scene, size=(10.0, 10.0), colour="#B2AEA6", name="Driveway", tile=0.6)

    # Car body: white 4WD wagon with bonnet raised, viewed from front.
    body_colour = P.AUSSIE_CAR["white"]
    paint = P.M("BayPaint", body_colour, roughness=0.24, metallic=0.35, coat=0.8, family="metal_painted")
    trim = P.M("BayTrim", "#1B1D1F", roughness=0.6, family="plastic_matte")
    rubber = P.M("BayRubber", "#151617", roughness=0.85, family="rubber")
    steel = P.M("BaySteel", "#8F9498", roughness=0.35, metallic=0.8, family="metal_brushed")
    alloy = P.M("BayAlloy", "#AEB4B8", roughness=0.3, metallic=0.9, family="metal_brushed")
    bay_paint = P.M("BayInnerPaint", "#D9DCDD", roughness=0.4, coat=0.3, family="metal_painted")
    bay_grime = P.M("BayGrime", "#2C2A27", roughness=0.85)

    # Main car placed so the engine bay is at the origin, nose towards camera (-Y).
    car_ref = (0.0, 1.55, 0.0)
    parts = [
        # Lower body / chassis
        bu.box("Chassis", (1.9, 4.8, 0.42), (0, car_ref[1] + 0.2, 0.62), material=paint, bevel=0.06),
        bu.box("Underbody", (1.7, 4.4, 0.22), (0, car_ref[1] + 0.2, 0.36), material=trim, bevel=0.04),
        # Engine bay surround (firewall and guards)
        bu.box("Firewall", (1.66, 0.06, 0.62), (0, car_ref[1] - 0.42, 0.96), material=bay_paint, bevel=0.02),
        bu.box("GuardL", (0.08, 1.0, 0.56), (-0.88, car_ref[1] - 1.05, 0.96), material=bay_paint, bevel=0.02),
        bu.box("GuardR", (0.08, 1.0, 0.56), (0.88, car_ref[1] - 1.05, 0.96), material=bay_paint, bevel=0.02),
        bu.box("CoreSupport", (1.7, 0.07, 0.4), (0, car_ref[1] - 1.55, 0.9), material=trim, bevel=0.02),
        # Cabin behind the firewall
        bu.box("Cabin", (1.8, 2.5, 0.9), (0, car_ref[1] + 0.95, 1.45), material=paint, bevel=0.1),
        bu.box("CabinGlassL", (0.02, 1.9, 0.5), (-0.91, car_ref[1] + 0.95, 1.55), material=P.M("BayGlass", "#1E2A32", roughness=0.06, metallic=0.1, coat=1.0)),
        bu.box("CabinGlassR", (0.02, 1.9, 0.5), (0.91, car_ref[1] + 0.95, 1.55), material=P.M("BayGlass", "#1E2A32", roughness=0.06, metallic=0.1, coat=1.0)),
        bu.box("Windscreen", (1.6, 0.04, 0.66), (0, car_ref[1] - 0.28, 1.48), (math.radians(-28), 0, 0), P.M("BayGlass", "#1E2A32", roughness=0.06, metallic=0.1, coat=1.0), bevel=0.01),
        bu.box("RoofRack", (1.2, 1.7, 0.05), (0, car_ref[1] + 0.95, 2.02), material=trim, bevel=0.01),
        # Bullbar at front
        bu.box("Bullbar", (1.84, 0.16, 0.34), (0, car_ref[1] - 2.45, 0.72), material=trim, bevel=0.05),
        bu.box("BullbarRailL", (0.06, 0.06, 0.5), (-0.5, car_ref[1] - 2.5, 1.0), material=trim, bevel=0.02),
        bu.box("BullbarRailR", (0.06, 0.06, 0.5), (0.5, car_ref[1] - 2.5, 1.0), material=trim, bevel=0.02),
        # Headlights
        bu.box("HeadlightL", (0.34, 0.06, 0.2), (-0.7, car_ref[1] - 2.22, 0.92), material=P.emissive_material("BayHeadlight", "#FFF3D6", 0.6), bevel=0.02),
        bu.box("HeadlightR", (0.34, 0.06, 0.2), (0.7, car_ref[1] - 2.22, 0.92), material=P.emissive_material("BayHeadlight", "#FFF3D6", 0.6), bevel=0.02),
    ]
    for o in parts:
        o.parent = None
    bu.join("CarBody", parts)

    # Wheels
    for ax_x in (-0.9, 0.9):
        for ax_y in (car_ref[1] - 1.35, car_ref[1] + 1.55):
            bu.cylinder(f"Wheel_{ax_x}_{ax_y}", 0.43, 0.3, (ax_x * 1.02, ax_y, 0.43), (0, math.radians(90), 0), rubber, segments=28, bevel=0.04)
            bu.cylinder(f"Rim_{ax_x}_{ax_y}", 0.26, 0.31, (ax_x * 1.02, ax_y, 0.43), (0, math.radians(90), 0), alloy, segments=24, bevel=0.02)

    # Engine bay contents: engine block, intake plenum, battery, coolant reservoir, airbox, hoses.
    bay_z = 0.62
    bu.box("EngineBlock", (0.58, 0.62, 0.46), (-0.12, car_ref[1] - 0.86, bay_z + 0.23), material=P.M("EngineBlock", "#4A4E52", roughness=0.55, metallic=0.55, family="metal_painted"), bevel=0.03)
    bu.box("ValveCover", (0.46, 0.58, 0.1), (-0.12, car_ref[1] - 0.86, bay_z + 0.52), material=P.M("ValveCover", "#7B8085", roughness=0.4, metallic=0.7, family="metal_brushed"), bevel=0.04)
    bu.box("Plenum", (0.34, 0.52, 0.11), (-0.12, car_ref[1] - 0.86, bay_z + 0.63), material=P.M("Plenum", "#2E3236", roughness=0.5, family="plastic_matte"), bevel=0.05)
    for i in range(4):
        bu.cylinder(f"Runner_{i}", 0.03, 0.2, (-0.28 + i * 0.1, car_ref[1] - 0.86, bay_z + 0.56), material=steel, segments=14)
    # Airbox + intake pipe on the left (RHD: battery on the left/right differs; generic layout).
    bu.box("Airbox", (0.32, 0.32, 0.26), (0.56, car_ref[1] - 0.8, bay_z + 0.13), material=P.M("Airbox", "#26292D", roughness=0.5), bevel=0.03)
    bu.cylinder("IntakePipe", 0.055, 0.46, (0.34, car_ref[1] - 0.86, bay_z + 0.46), (0, math.radians(78), 0), P.M("IntakePipe", "#2B2E32", roughness=0.5), segments=16)
    # Battery with terminals and red/black leads.
    bu.box("Battery", (0.32, 0.24, 0.24), (-0.6, car_ref[1] - 0.78, bay_z + 0.12), material=P.M("BatteryCase", "#1D1F22", roughness=0.55, family="plastic_matte"), bevel=0.02)
    bu.box("BatteryLabel", (0.2, 0.005, 0.1), (-0.6, car_ref[1] - 0.902, bay_z + 0.15), material=P.M("BatteryLabel", "#D4B33A", roughness=0.5))
    bu.cylinder("BatteryTermNeg", 0.018, 0.03, (-0.72, car_ref[1] - 0.78, bay_z + 0.255), material=P.M("TermNeg", "#1F2A3A", roughness=0.4, metallic=0.6), segments=12)
    bu.cylinder("BatteryTermPos", 0.018, 0.03, (-0.48, car_ref[1] - 0.78, bay_z + 0.255), material=P.M("TermPos", "#8A2420", roughness=0.4, metallic=0.6), segments=12)
    # Coolant reservoir (translucent) with orange coolant.
    bu.box("CoolantTank", (0.26, 0.18, 0.24), (0.62, car_ref[1] - 0.32, bay_z + 0.35), material=P.M("CoolantTank", "#D8E2E6", roughness=0.2, alpha=0.55), bevel=0.02)
    bu.box("Coolant", (0.22, 0.14, 0.12), (0.62, car_ref[1] - 0.32, bay_z + 0.29), material=P.M("Coolant", "#E07A2E", roughness=0.2, alpha=0.75))
    # Radiator + cowl.
    bu.box("Radiator", (1.1, 0.06, 0.5), (0.0, car_ref[1] - 1.48, bay_z + 0.3), material=P.M("Radiator", "#2A2D30", roughness=0.7, metallic=0.4, family="metal_painted"), bevel=0.01)
    bu.cylinder("RadiatorHose", 0.032, 0.4, (-0.28, car_ref[1] - 1.3, bay_z + 0.5), (math.radians(20), math.radians(80), 0), rubber, segments=14)

    # Bonnet propped open above the bay, hinged at the windscreen side.
    bonnet = bu.box("Bonnet", (1.78, 1.5, 0.04), (0.0, car_ref[1] - 0.8, 0.0), material=paint, bevel=0.02)
    bonnet.location = (0.0, car_ref[1] - 0.36, 1.72)
    bonnet.rotation_euler = (math.radians(-42), 0, 0)
    bu.box("BonnetLiner", (1.6, 1.32, 0.02), (0.0, 0.0, 0.032), material=P.M("BonnetLiner", "#1E2022", roughness=0.9, family="fabric")).parent = bonnet
    bu.cylinder("BonnetStrut", 0.012, 0.72, (0.66, car_ref[1] - 1.0, 1.2), (math.radians(-52), 0, 0), steel, segments=10)

    # Warm engine-bay work light + sky fill.
    bu.area_light("BayWorkLight", location=(-0.7, -0.4, 2.15), target=(0.0, 0.75, 0.9), energy=140.0, size=1.1, color=(1.0, 0.96, 0.9), temperature=5200)
    P.eucalypt(location=(4.2, 4.5, 0.0), height=6.0, seed=4, name="BayGum")

    return scene_meta(
        slot=(0.0, 0.3, 0.69),
        placement="floor",
        camera=P.camera_cfg(lens=40.0, margin=1.3, elevation_offset=6.0, angles={"three_quarter": (30, 20), "front": (0, 16), "detail": (-28, 14)}),
        exposure=-0.05,
        description="Open bonnet engine bay of an Australian 4WD in afternoon sun",
    )
