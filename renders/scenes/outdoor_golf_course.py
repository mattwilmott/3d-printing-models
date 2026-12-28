"""Australian golf course green: putting surface, bunker, flag and gum trees."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _green_material():
    mat = bpy.data.materials.new("PuttingGreen")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = P._linear("#5E8F3F")
    bsdf.inputs["Roughness"].default_value = 0.82
    coord = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 260.0
    wave.inputs["Distortion"].default_value = 1.6
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(coord.outputs["Object"], wave.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = P._linear("#4E7D34")
    ramp.color_ramp.elements[1].color = P._linear("#6C9C48")
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.3
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _bunker(centre=(2.6, 2.3, 0.03), rx: float = 1.9, ry: float = 1.05):
    sand = P.bump_material("BunkerSand", "#E7DAB6", roughness=0.95, scale=55.0, strength=0.5, wave=False, noise_detail=4.0, distance=0.01, family="sand")
    lip = P.M("BunkerLip", "#6E7F48", roughness=0.9, family="grass")
    bn = bu.new_empty("Bunker", location=centre, size=0.3)
    base = bu.cylinder("BunkerSand", 1.0, 0.05, (0, 0, 0), material=sand, segments=40, bevel=0.03)
    base.scale = (rx, ry, 1.0)
    base.parent = bn
    # Raised turf lip segments around the bunker.
    for i in range(14):
        a = 2 * math.pi * i / 14
        lip_obj = bu.sphere(f"BunkerLip_{i}", 0.32, (math.cos(a) * rx * 0.95, math.sin(a) * ry * 0.95, -0.02), material=lip, segments=12, rings=8, scale=(1.1, 1.0, 0.34))
        lip_obj.parent = bn
    return bn


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "afternoon", sun_scale=0.95, sky_scale=1.0)

    # Fairway surrounds and the closely mown putting green in the foreground.
    P.grass_plane(scene, size=(60.0, 50.0), location=(0.0, 8.0, 0.0), colour="#748F4D", name="Fairway")
    bu.plane("PuttingGreenSurface", (8.5, 6.2), (0.0, 0.6, 0.012), material=_green_material())
    # Collar fringe around the green.
    collar = P.M("GreenCollar", "#557A3C", roughness=0.88, family="grass")
    bu.box("GreenCollarBack", (9.2, 0.4, 0.03), (0.0, 3.75, 0.008), material=collar, bevel=0.015)
    bu.box("GreenCollarFront", (9.2, 0.35, 0.03), (0.0, -2.55, 0.008), material=collar, bevel=0.015)

    # Flag pin slightly back-right of the model slot, with a red flag.
    pin_x, pin_y = 2.55, 2.35
    bu.cylinder("FlagPin", 0.014, 1.9, (pin_x, pin_y, 0.95), material=P.M("FlagPin", "#EDEDE5", roughness=0.35, metallic=0.4), segments=12)
    bu.cylinder("FlagPinCup", 0.055, 0.015, (pin_x, pin_y, 0.02), material=P.M("Cup", "#1E1F20", roughness=0.6), segments=18)
    flag_mat = P.M("FlagFabric", "#C8322B", roughness=0.75, sheen=0.3, family="fabric")
    flag = bu.plane("Flag", (0.62, 0.42), (pin_x + 0.32, pin_y, 1.68), (math.radians(90), 0, math.radians(6)), flag_mat)

    _bunker()

    # Golf bag with trolley and a couple of balls on the green.
    bag_mat = P.M("GolfBag", "#2A4E6B", roughness=0.7, family="fabric")
    trim_mat = P.M("GolfBagTrim", "#E6E1D5", roughness=0.65, family="fabric")
    bu.cylinder("GolfBag", 0.15, 0.85, (-2.7, -0.4, 0.46), rotation=(math.radians(6), 0, 0), material=bag_mat, segments=24, bevel=0.03)
    bu.cylinder("GolfBagTop", 0.16, 0.06, (-2.7, -0.45, 0.9), rotation=(math.radians(6), 0, 0), material=trim_mat, segments=24, bevel=0.02)
    bu.box("GolfBagStrap", (0.04, 0.3, 0.05), (-2.57, -0.32, 0.62), material=trim_mat, bevel=0.01)
    steel = P.M("ClubSteel", "#C0C4C7", roughness=0.25, metallic=0.9, family="metal_brushed")
    grip = P.M("ClubGrip", "#1F2225", roughness=0.7)
    for i in range(5):
        ang = math.radians(-18 + i * 9)
        bx = -2.84 + i * 0.075
        bu.cylinder(f"GolfClubShaft_{i}", 0.008, 1.0, (bx, -0.46, 1.16), rotation=(math.radians(6), ang, 0), material=steel, segments=8)
        bu.cylinder(f"GolfClubGrip_{i}", 0.016, 0.22, (bx - math.sin(ang) * 0.35, -0.5, 1.45), rotation=(math.radians(6), ang, 0), material=grip, segments=10)
    for i, (x, y) in enumerate(((-0.55, -0.3), (-0.2, 0.15), (0.45, 1.55))):
        bu.sphere(f"GolfBall_{i}", 0.022, (x, y, 0.034), material=P.M("GolfBall", "#F6F5EF", roughness=0.35), segments=14, rings=8)
    # Putter lying on the green.
    bu.cylinder("PutterShaft", 0.007, 0.85, (1.05, -0.85, 0.03), rotation=(0, math.radians(86), math.radians(24)), material=steel, segments=8)
    bu.box("PutterHead", (0.12, 0.05, 0.025), (0.66, -1.02, 0.028), rotation=(0, 0, math.radians(24)), material=steel, bevel=0.008)

    # Clubhouse roofline and tall eucalypts framing the course.
    clubhouse = P.M("ClubhouseRender", P.COLORBOND["surfmist"], roughness=0.75, family="plaster_paint")
    roof = P.M("ClubhouseRoof", P.COLORBOND["deep_ocean"], roughness=0.5, metallic=0.3, family="metal_painted")
    bu.box("Clubhouse", (12.0, 6.0, 3.4), (-10.0, 22.0, 1.7), material=clubhouse)
    bu.box("ClubhouseRoof", (13.0, 7.0, 0.4), (-10.0, 22.0, 3.6), material=roof, bevel=0.05)
    for i, (x, y, h, s) in enumerate(((-10.5, 9.5, 9.5, 3), (-6.5, 16.0, 11.0, 7), (8.0, 13.0, 10.0, 5), (12.5, 19.0, 12.0, 13), (0.5, 24.0, 9.0, 17))):
        P.eucalypt(location=(x, y, 0.0), height=h, seed=s, name=f"CourseGum_{i}", spread=h * 0.36)

    # Low Australian flora bushland fringe.
    for i, (x, y, r) in enumerate(((-5.6, 4.5, 0.55), (-4.4, 6.2, 0.7), (5.4, 6.8, 0.65), (6.4, 4.2, 0.5))):
        bu.sphere(f"Bush_{i}", r, (x, y, r * 0.55), material=P.M(f"CourseBush_{i}", ["#5D7843", "#6B8350", "#4F6C3B"][i % 3], roughness=0.88, family="leaves"), segments=16, rings=10, scale=(1.15, 0.95, 0.75))

    bu.area_light("GreenFill", location=(-2.0, -2.2, 2.4), target=(0.0, 0.5, 0.4), energy=140.0, size=2.4, color=(0.94, 0.97, 1.0), temperature=6200)

    return scene_meta(
        slot=(0.0, 0.45, 0.015),
        placement="floor",
        wall=(0.0, -4.0, 1.4),
        camera=P.camera_cfg(lens=50.0, margin=1.42, elevation_offset=8.0),
        exposure=env["exposure"],
        description="Australian golf course putting green with bunker, flag pin, golf bag and gum trees",
    )
