"""Australian beach scene: sand, surf, summer sun, towel, esky and umbrella."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def _sand_material():
    mat = bpy.data.materials.new("BeachSand")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = P._linear("#E3D3A8")
    bsdf.inputs["Roughness"].default_value = 0.92
    coord = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 60.0
    tex.inputs["Detail"].default_value = 5.0
    tex.inputs["Roughness"].default_value = 0.7
    nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = P._linear("#D8C493")
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = P._linear("#EFE2BD")
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.012
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _beach_surf(scene: bpy.types.Scene):
    """Ocean plane, breaking surf foam and headland silhouettes."""
    water = P.bump_material("SeaWater", "#2A8FA6", roughness=0.12, metallic=0.0, scale=9.0, strength=0.18, wave=False, noise_detail=4.0, distance=0.03)
    bsdf = next(n for n in water.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Transmission Weight"].default_value = 0.25
    bsdf.inputs["IOR"].default_value = 1.33
    bu.plane("Ocean", (70.0, 40.0), (0.0, 28.0, -0.08), material=water)
    # Foam line where the break washes up the sand.
    foam = P.bump_material("SurfFoam", "#F2F5F3", roughness=0.7, scale=16.0, strength=0.3, wave=False, noise_detail=5.0, distance=0.02)
    bu.box("SurfFoamBand", (60.0, 3.4, 0.06), (0.0, 8.4, 0.0), material=foam, bevel=0.03)
    bu.box("WetSand", (60.0, 4.0, 0.03), (0.0, 5.9, -0.005), material=P.M("WetSand", "#BFA878", roughness=0.35, family="sand"), bevel=0.01)
    # Distant headland and coastal bluff silhouettes.
    rock = P.M("Headland", "#7E8672", roughness=0.95, family="concrete")
    for name, loc, size in (
        ("HeadlandLeft", (-22.0, 46.0, 4.0), (26.0, 9.0, 9.0)),
        ("HeadlandRight", (23.0, 52.0, 3.0), (20.0, 8.0, 7.0)),
        ("HeadlandBack", (4.0, 58.0, 2.0), (32.0, 8.0, 5.0)),
    ):
        bu.box(name, size, loc, material=rock, bevel=2.2)
    # A few offshore wave crests.
    crest = P.M("WaveCrest", "#DDEFF2", roughness=0.5)
    for i, (x, y, w) in enumerate(((-9.0, 14.0, 7.0), (4.0, 17.0, 9.0), (14.0, 13.0, 5.0), (-16.0, 20.0, 6.0))):
        bu.box(f"WaveCrest_{i}", (w, 0.5, 0.16), (x, y, 0.05), material=crest, bevel=0.08)


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    env = P.sun_and_sky(scene, "midday", sun_scale=0.8, sky_scale=0.62)

    # Foreground beach sand gently rising toward the dunes behind.
    bu.plane("BeachSand", (60.0, 20.0), (0.0, -1.0, 0.0), material=_sand_material())
    # Dune bank with marram-style tussock grass behind the camera line.
    bu.box("DuneBank", (60.0, 4.5, 1.4), (0.0, -9.6, 0.35), (math.radians(-7), 0, 0), P.bump_material("DuneSand", "#D6C38E", roughness=0.95, scale=32.0, strength=0.6, wave=False, distance=0.02, family="sand"), bevel=0.5)
    P.grass_plane(scene, size=(30.0, 7.0), location=(0.0, -12.5, 0.9), colour="#9AA66A", name="DuneGrass")
    _beach_surf(scene)

    # Summer beach kit arranged around the model slot: towel, umbrella, esky, thongs.
    towel_x, towel_y = 0.0, 0.35
    P.beach_towel(location=(towel_x, towel_y, 0.013), rotation=(0, 0, math.radians(6)), colour_a="#1F7A8C", colour_b="#F2E8CF", name="BeachTowel")
    P.beach_umbrella(location=(1.45, 0.95, 0.0), rotation=(math.radians(8), math.radians(-6), 0), name="BeachUmbrella", colour="#E76F51")
    P.esky(location=(-1.35, 0.65, 0.0), rotation=(0, 0, math.radians(18)), colour="#2F7DB5")
    P.esky(location=(-1.42, 0.14, 0.0), rotation=(0, 0, math.radians(-8)), colour="#D94F3D", name="EskyDrinks")
    # Board and beach bag.
    board = P.M("SurfboardFibreglass", "#F1EBDD", roughness=0.25, coat=0.7)
    stripe = P.M("SurfboardStripe", "#1F7A8C", roughness=0.3)
    bu.box("Surfboard", (0.52, 2.2, 0.07), (-2.5, 0.6, 0.12), (0, math.radians(4), math.radians(12)), board, bevel=0.15)
    bu.box("SurfboardStripe", (0.1, 2.1, 0.075), (-2.5, 0.6, 0.122), (0, math.radians(4), math.radians(12)), stripe, bevel=0.01)
    bu.box("BeachBag", (0.48, 0.22, 0.3), (2.35, -0.35, 0.15), (0, 0, math.radians(-24)), P.M("BeachBag", "#E9B949", roughness=0.8, family="fabric"), bevel=0.06)
    # Pair of thongs.
    for i, sx in enumerate((-0.42, -0.25)):
        bu.box(f"Thong_{i}", (0.09, 0.25, 0.018), (towel_x + sx, towel_y - 0.95, 0.01), (0, 0, math.radians(8 + i * 4)), P.M(f"Thong_{i}", "#2A9D8F" if i == 0 else "#2A9D8F", roughness=0.7, family="rubber"), bevel=0.02)
        bu.cylinder(f"ThongStrap_{i}", 0.008, 0.1, (towel_x + sx, towel_y - 0.9, 0.028), (0, 0, 0), P.M("ThongStrap", "#F4F1EA", roughness=0.7, family="rubber"), segments=8)

    # Beach umbrella on the towel side without shadowing the product too hard.
    P.plant_pot(location=(2.9, 1.7, 0.0), scale=1.1, pot_colour="#C97B5A", name="BeachSpinifex", seed=7)

    # Cool bounce fill from the sand.
    bu.area_light("SandBounce", location=(-1.5, -2.2, 2.0), target=(0.0, 0.4, 0.5), energy=180.0, size=3.0, color=(1.0, 0.95, 0.86), temperature=5600)

    return scene_meta(
        slot=(towel_x, towel_y, 0.02),
        placement="floor",
        wall=(0.0, -3.2, 1.35),
        camera=P.camera_cfg(lens=46.0, margin=1.42, elevation_offset=5.0),
        exposure=env["exposure"] - 0.85,
        description="Australian beach with sand, surf, summer sun, towel, esky and surfboard",
    )
