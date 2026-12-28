"""Lifelike right-hand-drive car dashboard interiors (Australian market).

Themes:
  * ``patrol``   - boxy 4WD wagon dash, charcoal plastics with orange accents.
  * ``forester`` - compact SUV dash, dark grey with silver trim and blue accents.

Camera sits in the cabin looking towards the windscreen (+Y), so the driver's
side (right-hand drive) is on the right of the frame: instrument binnacle and
steering wheel at +X, centre stack around x=0, passenger side at -X.
"""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu

THEMES = {
    "patrol": {
        "dash": "#2B2D30",
        "dash_top": "#36393D",
        "trim": "#1C1E21",
        "accent": "#D97A2E",
        "seats": "#4B4238",
        "screen": "#2E6C8A",
        "badge": "4WD",
    },
    "forester": {
        "dash": "#33363A",
        "dash_top": "#40444A",
        "trim": "#1E2023",
        "accent": "#3F7FB5",
        "seats": "#2F3236",
        "screen": "#2A5E78",
        "badge": "AWD",
    },
}


def _air_vent(name: str, location, rotation=(0.0, 0.0, 0.0), size=(0.16, 0.03, 0.09)):
    frame = P.M("Dash_VentFrame", "#17191C", roughness=0.45, family="plastic_matte")
    blade = P.M("Dash_VentBlade", "#3A3E43", roughness=0.4, family="plastic_matte")
    parent = bu.new_empty(name, location=location, rotation=rotation, size=0.03)
    w, d, h = size
    parts = [
        bu.box(f"{name}_Frame", (w, d, h), (0, 0, 0), material=frame, bevel=0.008),
        bu.box(f"{name}_Cavity", (w - 0.02, d * 0.6, h - 0.02), (0, -d * 0.4, 0), material=P.M("Dash_VentCavity", "#070808", roughness=0.9, family="plastic_matte")),
    ]
    for i in range(4):
        z = -h / 2 + 0.016 + i * (h - 0.032) / 3
        parts.append(bu.box(f"{name}_Slat_{i}", (w - 0.03, 0.014, 0.007), (0, -d * 0.65, z), (math.radians(22), 0, 0), blade))
    parts.append(bu.box(f"{name}_Tang", (0.012, 0.012, h * 0.6), (0, -d * 0.75, 0), material=P.M("Dash_VentTang", "#565B61", roughness=0.35, family="plastic_matte")))
    for o in parts:
        o.parent = parent
    return parent


def _instrument_cluster(theme: dict, location):
    bezel = P.M("Dash_Bezel", "#121416", roughness=0.4, family="plastic_matte")
    glass = P.M("Dash_ClusterGlass", "#0C1418", roughness=0.08, coat=0.8, family="plastic_matte")
    parent = bu.new_empty("Cluster", location=location, size=0.1)
    parts = [
        bu.box("Cluster_Hood", (0.4, 0.16, 0.1), (0, 0.02, 0.03), material=P.M("Dash_Hood", theme["dash_top"], roughness=0.6, family="plastic_matte"), bevel=0.03),
        bu.box("Cluster_Face", (0.36, 0.03, 0.13), (0, -0.06, 0.0), material=bezel, bevel=0.012),
        bu.box("Cluster_Glass", (0.32, 0.004, 0.1), (0, -0.077, 0.0), material=glass, bevel=0.006),
    ]
    # Two analogue dials + centre digital display, RHD (speedo right of centre).
    for i, x in enumerate((-0.11, 0.0, 0.11)):
        r = 0.042 if i != 1 else 0.036
        parts.append(bu.cylinder(f"Cluster_Dial_{i}", r, 0.008, (x, -0.08, 0.0), (math.radians(90), 0, 0), P.emissive_material(f"Cluster_Dial_{theme['accent']}_{i}", "#16222A", 1.0), segments=24))
        parts.append(bu.torus(f"Cluster_Ring_{i}", r, 0.003, (x, -0.083, 0.0), (math.radians(90), 0, 0), P.M("Cluster_Ring", "#C7CCD1", roughness=0.3, metallic=0.6), major_segments=24, minor_segments=6))
        parts.append(bu.box(f"Cluster_Needle_{i}", (0.004, 0.004, r * 0.7), (x, -0.088, r * 0.18), (0, math.radians(-30 + i * 25), 0), P.emissive_material(f"Cluster_Needle_{theme['accent']}", theme["accent"], 3.5)))
    parts.append(bu.box("Cluster_Digital", (0.06, 0.004, 0.032), (0.0, -0.085, -0.02), material=P.emissive_material("Cluster_Digital", theme["accent"], 2.5)))
    for o in parts:
        o.parent = parent
    return parent


def _centre_stack(theme: dict, location):
    """Touchscreen, HVAC controls, vents and hazard button on the centre stack."""
    parent = bu.new_empty("CentreStack", location=location, size=0.1)
    bezel = P.M("Stack_Bezel", "#111315", roughness=0.35, coat=0.2)
    silver = P.M("Stack_Silver", "#A4A9AE", roughness=0.3, metallic=0.75)
    parts = [
        bu.box("Stack_Frame", (0.42, 0.07, 0.52), (0, 0, 0), material=P.M("Stack_Frame", theme["dash"], roughness=0.55, family="plastic_matte"), bevel=0.02),
        bu.box("Stack_ScreenBezel", (0.36, 0.02, 0.24), (0, -0.04, 0.11), material=bezel, bevel=0.012),
        bu.box("Stack_Screen", (0.33, 0.004, 0.205), (0, -0.051, 0.11), material=P.emissive_material("Stack_Screen", theme["screen"], 1.7)),
    ]
    # Screen UI cards
    for i, (w, h, x, z) in enumerate(((0.12, 0.11, -0.08, 0.14), (0.16, 0.05, 0.06, 0.17), (0.16, 0.05, 0.06, 0.1), (0.3, 0.025, 0.0, 0.03))):
        parts.append(bu.box(f"Stack_UI_{i}", (w, 0.002, h), (x, -0.054, z), material=P.emissive_material(f"Stack_UI_{i}", ["#3F7F9E", "#D9E6EE", "#5C9BB8", "#253F4E"][i], 2.0)))
    # Vents either side of the screen.
    parts.append(bu.box("Stack_VentL_Frame", (0.06, 0.03, 0.22), (-0.165, -0.045, 0.11), material=bezel, bevel=0.008))
    parts.append(bu.box("Stack_VentR_Frame", (0.06, 0.03, 0.22), (0.165, -0.045, 0.11), material=bezel, bevel=0.008))
    # HVAC knobs and buttons.
    for i, x in enumerate((-0.12, 0.0, 0.12)):
        parts.append(bu.cylinder(f"Stack_Knob_{i}", 0.026, 0.024, (x, -0.05, -0.06), (math.radians(90), 0, 0), silver if i == 1 else bezel, segments=22, bevel=0.004))
        parts.append(bu.box(f"Stack_KnobMark_{i}", (0.004, 0.004, 0.016), (x, -0.064, -0.05), material=P.emissive_material(f"Stack_KnobMark_{theme['accent']}", theme["accent"], 3.0)))
    for i in range(5):
        parts.append(bu.box(f"Stack_Btn_{i}", (0.03, 0.012, 0.022), (-0.14 + i * 0.07, -0.052, -0.14), material=bezel, bevel=0.004))
    # Hazard button.
    parts.append(bu.box("Stack_Hazard", (0.05, 0.014, 0.024), (0.0, -0.055, -0.19), material=P.emissive_material("Stack_Hazard", "#E5452E", 2.0), bevel=0.004))
    for o in parts:
        o.parent = parent
    return parent


def _steering_wheel(location, rotation=(math.radians(-68), 0, 0)):
    leather = P.M("Wheel_Leather", "#1C1D20", roughness=0.62, sheen=0.25, family="fabric")
    spoke = P.M("Wheel_Spoke", "#3A3E43", roughness=0.4, metallic=0.3)
    badge = P.M("Wheel_Badge", "#B9BEC3", roughness=0.3, metallic=0.7)
    parent = bu.new_empty("Steering", location=location, rotation=rotation, size=0.1)
    parts = [
        bu.torus("Wheel_Rim", 0.185, 0.017, (0, 0, 0), (math.radians(90), 0, 0), leather, major_segments=48, minor_segments=12),
        bu.cylinder("Wheel_Hub", 0.06, 0.05, (0, 0, 0), (math.radians(90), 0, 0), leather, segments=24, bevel=0.012),
        bu.box("Wheel_SpokeL", (0.13, 0.03, 0.035), (-0.1, 0, 0), material=spoke, bevel=0.01),
        bu.box("Wheel_SpokeR", (0.13, 0.03, 0.035), (0.1, 0, 0), material=spoke, bevel=0.01),
        bu.box("Wheel_SpokeB", (0.04, 0.03, 0.13), (0, 0, -0.1), material=spoke, bevel=0.01),
        bu.cylinder("Wheel_Badge", 0.03, 0.056, (0, 0, 0), (math.radians(90), 0, 0), badge, segments=20),
        bu.box("Wheel_StalkL", (0.02, 0.07, 0.02), (-0.09, 0.02, -0.01), material=spoke, bevel=0.006),
        bu.box("Wheel_StalkR", (0.02, 0.07, 0.02), (0.09, 0.02, -0.01), material=spoke, bevel=0.006),
    ]
    for o in parts:
        o.parent = parent
    return parent


def _seat(theme: dict, name: str, location, width: float = 0.5):
    fabric = P.M(f"Seat_{theme['seats']}", theme["seats"], roughness=0.85, sheen=0.35, family="fabric")
    parts = [
        bu.box(f"{name}_Base", (width, 0.5, 0.14), (0, 0, 0.5), material=fabric, bevel=0.045),
        bu.box(f"{name}_Back", (width, 0.14, 0.62), (0, 0.24, 0.85), (math.radians(-12), 0, 0), fabric, bevel=0.05),
        bu.box(f"{name}_Headrest", (width * 0.52, 0.12, 0.2), (0, 0.32, 1.24), (math.radians(-12), 0, 0), fabric, bevel=0.04),
    ]
    for o in parts:
        o.location = tuple(a + b for a, b in zip(o.location, location))
    return bu.join(name, parts)


def _console(location):
    trim = P.M("Console_Trim", "#1A1C1F", roughness=0.45)
    silver = P.M("Console_Silver", "#9DA2A7", roughness=0.3, metallic=0.7)
    parts = [
        bu.box("Console_Body", (0.26, 1.05, 0.34), (0, 0.1, 0.31), material=trim, bevel=0.03),
        bu.box("Console_Top", (0.24, 0.95, 0.03), (0, 0.15, 0.49), material=P.M("Console_Top", "#26292D", roughness=0.45, coat=0.2, family="plastic_matte"), bevel=0.012),
        bu.box("Console_Armrest", (0.24, 0.36, 0.08), (0, -0.28, 0.55), material=P.M("Console_Armrest", "#222528", roughness=0.7, sheen=0.3, family="fabric"), bevel=0.03),
        # Automatic gear selector
        bu.box("Shifter_Gate", (0.08, 0.24, 0.02), (0, 0.4, 0.505), material=silver, bevel=0.008),
        bu.cylinder("Shifter_Stalk", 0.016, 0.13, (0, 0.42, 0.565), material=trim, segments=14),
        bu.sphere("Shifter_Knob", 0.03, (0, 0.42, 0.645), material=P.M("Shifter_Knob", "#1F2124", roughness=0.5), scale=(1, 1, 1.2)),
        # Handbrake / park brake
        bu.box("Handbrake", (0.04, 0.24, 0.04), (0.07, 0.02, 0.52), (math.radians(-8), 0, 0), trim, bevel=0.012),
        # Cup holders (two circular recesses)
        bu.torus("Cupholder_0", 0.04, 0.008, (-0.06, 0.08, 0.515), material=silver, major_segments=20, minor_segments=6),
        bu.torus("Cupholder_1", 0.04, 0.008, (0.06, 0.08, 0.515), material=silver, major_segments=20, minor_segments=6),
    ]
    for o in parts:
        o.location = tuple(a + b for a, b in zip(o.location, location))
    return bu.join("CentreConsole", parts)


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    theme_name = params.get("theme", "patrol")
    theme = THEMES.get(theme_name, THEMES["patrol"])

    dash_mat = P.M(f"Dash_{theme_name}", theme["dash"], roughness=0.62, family="plastic_matte")
    top_mat = P.bump_material(f"DashTop_{theme_name}", theme["dash_top"], roughness=0.72, scale=70.0, strength=0.18, distance=0.002, family="plastic_matte")
    trim_mat = P.M("Dash_Trim", theme["trim"], roughness=0.5, family="plastic_matte")
    accent_mat = P.M("Dash_Accent", theme["accent"], roughness=0.42, metallic=0.25, family="metal_painted")
    headliner = P.M("Headliner", "#C9C6BE", roughness=0.9, sheen=0.2, family="fabric")
    carpet = P.M("CabinCarpet", "#242628", roughness=0.95, family="carpet")

    # Cabin shell: floor, roof headliner, A/B pillars, doors and windscreen.
    bu.box("CabinFloor", (1.9, 3.4, 0.06), (0.0, 0.2, 0.12), material=carpet)
    bu.box("CabinRoof", (1.86, 3.2, 0.05), (0.0, 0.4, 1.62), material=headliner)
    # Side doors + trims
    door_mat = P.M("DoorCard", theme["dash"], roughness=0.65, family="plastic_matte")
    for sx in (-0.94, 0.94):
        bu.box(f"Door_{sx}", (0.07, 3.0, 1.35), (sx, 0.3, 0.82), material=door_mat)
        bu.box(f"DoorArmrest_{sx}", (0.1, 0.7, 0.07), (sx * 0.95, 0.1, 0.92), material=P.M("DoorArmrest", theme["trim"], roughness=0.55), bevel=0.02)
        bu.box(f"WindowSill_{sx}", (0.09, 2.4, 0.05), (sx, 0.3, 1.34), material=trim_mat)
    # Interior mirror and A-pillars
    pillar_mat = P.M("Pillar", theme["trim"], roughness=0.75, family="fabric")
    bu.box("APillarL", (0.09, 0.09, 1.15), (-0.9, 1.05, 1.25), (math.radians(-22), math.radians(12), 0), pillar_mat, bevel=0.02)
    bu.box("APillarR", (0.09, 0.09, 1.15), (0.9, 1.05, 1.25), (math.radians(-22), math.radians(-12), 0), pillar_mat, bevel=0.02)
    bu.box("Mirror_Stem", (0.03, 0.07, 0.1), (0.0, 1.02, 1.5), material=trim_mat)
    bu.box("Mirror_Housing", (0.24, 0.04, 0.075), (0.0, 0.98, 1.43), material=trim_mat, bevel=0.02)
    bu.box("Mirror_Glass", (0.21, 0.004, 0.055), (0.0, 0.958, 1.43), material=P.M("MirrorGlass", "#B8C8D2", roughness=0.04, metallic=0.9, family="metal_brushed"))

    # Windscreen and beyond (bright Australian daylight + car bonnet hint).
    glass = P.M("Windscreen", "#B9D2DE", roughness=0.04, transmission=0.85, alpha=0.22)
    bu.box("WindscreenGlass", (1.72, 0.02, 1.0), (0.0, 1.1, 1.2), (math.radians(-34), 0, 0), glass)
    bu.box("WindscreenTopTrim", (1.78, 0.05, 0.05), (0.0, 0.86, 1.6), material=trim_mat)
    # Exterior backdrop seen through windscreen: sky plane + garden + road.
    bu.plane("ExteriorSky", (16.0, 8.0), (0.0, 9.5, 3.0), (math.radians(90), 0, 0), P.emissive_material("ExtSky", "#9BC7E8", 0.9))
    bu.plane("ExteriorGround", (16.0, 8.0), (0.0, 6.0, -0.15), material=P.M("ExtRoad", "#7C7E80", roughness=0.9, family="asphalt"))
    for i, x in enumerate((-3.2, -1.4, 1.6, 3.4)):
        P.eucalypt(location=(x, 6.8, -0.1), height=5.0 + (i % 2) * 0.8, seed=50 + i, name=f"ExtGum_{i}")
    P.colorbond_fence(scene, x0=-6.0, x1=6.0, y=7.8, height=1.8, colour=P.COLORBOND["basalt"], name="ExtFence")

    # Dashboard: main slab spanning cabin width, top surface at z = 0.95.
    dash_top_z = 0.95
    # Main dash body (front face visible from cabin), shaped with a lower knee panel.
    bu.box("Dash_Main", (1.82, 0.62, 0.33), (0.0, 0.8, 0.8), material=dash_mat, bevel=0.04)
    bu.box("Dash_Top", (1.82, 0.68, 0.07), (0.0, 0.79, dash_top_z - 0.035), material=top_mat, bevel=0.03)
    bu.box("Dash_Knee", (1.82, 0.2, 0.3), (0.0, 0.52, 0.58), material=dash_mat, bevel=0.03)
    # Lower dash accent strip and glovebox (passenger side -X).
    bu.box("Dash_AccentStrip", (1.72, 0.015, 0.022), (0.0, 0.485, 0.78), material=accent_mat)
    bu.box("Glovebox", (0.46, 0.02, 0.14), (-0.55, 0.482, 0.67), material=P.M("Glovebox", theme["dash"], roughness=0.6), bevel=0.012)
    bu.box("GloveboxHandle", (0.14, 0.02, 0.028), (-0.55, 0.468, 0.715), material=accent_mat, bevel=0.006)
    bu.box("PassengerVent", (0.13, 0.03, 0.075), (-0.78, 0.49, 0.86), material=trim_mat, bevel=0.008)
    _air_vent("Vent_CentreL", (-0.27, 0.475, 0.86), size=(0.15, 0.03, 0.085))
    _air_vent("Vent_CentreR", (0.27, 0.475, 0.86), size=(0.15, 0.03, 0.085))
    _air_vent("Vent_DriverL", (0.62, 0.475, 0.88), size=(0.12, 0.03, 0.07))

    # Driver side (RHD, right of image = +X): instrument binnacle and steering wheel.
    _instrument_cluster(theme, location=(0.58, 0.57, 0.99))
    bu.box("Dash_BinnacleHood", (0.46, 0.22, 0.09), (0.58, 0.62, 1.03), material=top_mat, bevel=0.04)
    _steering_wheel(location=(0.58, 0.3, 0.93), rotation=(math.radians(-64), 0, 0))
    bu.cylinder("Steering_Column", 0.045, 0.24, (0.58, 0.44, 0.9), (math.radians(24), 0, 0), trim_mat, segments=18)

    # Centre stack and centre console.
    _centre_stack(theme, location=(0.0, 0.48, 0.82))
    _console(location=(0.0, 0.0, 0.0))

    # Seats (front pair + rear bench hint) and seatbelts.
    _seat(theme, "SeatDriver", (0.42, -0.35, 0.12))
    _seat(theme, "SeatPassenger", (-0.42, -0.35, 0.12))
    _seat(theme, "SeatRear", (0.0, -1.25, 0.12), width=1.5)
    belt = P.M("Seatbelt", "#1E2022", roughness=0.8)
    bu.box("Seatbelt_Driver", (0.035, 0.012, 1.1), (0.72, -0.02, 0.85), (math.radians(-12), math.radians(14), 0), belt)
    bu.box("Seatbelt_Passenger", (0.035, 0.012, 1.1), (-0.72, -0.02, 0.85), (math.radians(-12), math.radians(-14), 0), belt)

    # Small badging text and a dash-top accessory (phone mount) for realism.
    bu.text_object("Dash_Badge", theme["badge"], size=0.022, location=(-0.55, 0.468, 0.75), rotation=(math.radians(90), 0, 0), material=accent_mat, extrude=0.001)

    # Lighting: bright daylight through windscreen, cabin fill, soft top light.
    P.scene_world(scene, colour=(0.05, 0.06, 0.07, 1.0), strength=0.7, hdri="overcast_outdoor", hdri_strength=0.25)
    bu.area_light("WindscreenLight", location=(0.0, 1.0, 1.35), target=(0.0, 0.3, 0.95), energy=260.0, size=1.6, size_y=0.8, color=(0.9, 0.95, 1.0), temperature=6000)
    bu.area_light("CabinFillL", location=(-0.8, -0.9, 1.5), target=(0.0, 0.55, 0.9), energy=45.0, size=1.0, color=(0.86, 0.92, 1.0))
    bu.area_light("CabinFillR", location=(0.8, -0.9, 1.5), target=(0.0, 0.55, 0.9), energy=35.0, size=1.0, color=(1.0, 0.94, 0.86))
    bu.area_light("DashRim", location=(0.0, 0.25, 1.45), target=(0.0, 0.62, 0.96), energy=55.0, size=0.8, color=(1.0, 0.96, 0.9))

    return scene_meta(
        slot=(0.0, 0.62, dash_top_z + 0.001),
        placement="floor",
        camera=P.camera_cfg(
            lens=32.0,
            margin=1.42,
            elevation_offset=2.0,
            angles={
                "three_quarter": (26, 15),
                "front": (0, 14),
                "side": (66, 14),
                "rear": (152, 16),
                "top": (16, 46),
                "detail": (-22, 11),
                "left": (-56, 14),
            },
        ),
        exposure=-0.1,
        description=f"Right-hand-drive {theme['badge']} dashboard ({theme_name}) with vents, centre stack and windscreen",
    )
