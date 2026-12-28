"""Blender material builders for 3D-printed filament and simple scene props.

Requires bpy (runs inside Blender). Preset numbers come from
renders.materials.presets so the same values are shared with the pure-Python
validator.
"""

from __future__ import annotations

from typing import Iterable

import bpy

from renders.materials.presets import (
    PRESETS,
    hex_to_linear_rgba,
    scale_colour,
)

_CACHE: dict[tuple, bpy.types.Material] = {}


def _clear_cache() -> None:
    _CACHE.clear()

def _sock(sockets, identifier: str):
    """Find a socket by identifier (Mix node has duplicate display names)."""
    for socket in sockets:
        if socket.identifier == identifier:
            return socket
    raise KeyError(f"No socket with identifier {identifier!r}")


def _new_material(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (60, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def make_filament_material(
    name: str,
    preset: str,
    colour: str,
    *,
    roughness_scale: float = 1.0,
    bump_scale: float = 1.0,
    final: bool = False,
) -> bpy.types.Material:
    """Build (or reuse) a procedural FDM filament material.

    Layer lines run horizontally in object Z (as printed on the build plate)
    using a Wave texture bump; speckle adds carbon-fibre flecks for petg_cf.
    On the final tier (``final=True``) preset ``final`` overrides add finer
    layer detail, micro-speckle, roughness variation and subsurface/sheen for
    more convincing printed plastic (the STL has no UVs so this stays fully
    object-space procedural).
    """
    key = ("filament", name, preset, colour, round(roughness_scale, 3), round(bump_scale, 3), bool(final))
    if key in _CACHE:
        return _CACHE[key]
    if preset not in PRESETS:
        raise KeyError(f"Unknown filament preset {preset!r}. Valid: {', '.join(PRESETS)}")
    p = dict(PRESETS[preset])
    if final:
        p.update(PRESETS[preset].get("final", {}))
    mat, nt, bsdf = _new_material(name)
    base = hex_to_linear_rgba(colour)

    # Colour variation via low-frequency noise so large prints do not look flat.
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = base
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 2.0
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    _sock(mix.inputs, "Factor_Float").default_value = 1.0
    nt.links.new(rgb.outputs[0], _sock(mix.inputs, "A_Color"))
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    var = float(p.get("colour_variation", 0.0))
    lo = 1.0 - var
    hi = 1.0 + var
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (lo, lo, lo, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (hi, hi, hi, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], _sock(mix.inputs, "B_Color"))
    colour_out = _sock(mix.outputs, "Result_Color")

    # Carbon-fibre / matte speckle.
    speckle = float(p.get("speckle", 0.0))
    if speckle > 0.0:
        fleck = nt.nodes.new("ShaderNodeTexVoronoi")
        fleck.inputs["Scale"].default_value = 900.0
        fleck.inputs["Randomness"].default_value = 1.0
        fleck_ramp = nt.nodes.new("ShaderNodeValToRGB")
        fleck_ramp.color_ramp.elements[0].position = 0.12
        fleck_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
        fleck_ramp.color_ramp.elements[1].position = 0.3
        fleck_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(fleck.outputs["Distance"], fleck_ramp.inputs["Fac"])
        speckle_mix = nt.nodes.new("ShaderNodeMix")
        speckle_mix.data_type = "RGBA"
        speckle_mix.blend_type = "MIX"
        light = scale_colour(base, 2.2)
        _sock(speckle_mix.inputs, "A_Color").default_value = base
        _sock(speckle_mix.inputs, "B_Color").default_value = light
        nt.links.new(colour_out, _sock(speckle_mix.inputs, "A_Color"))
        fac = nt.nodes.new("ShaderNodeMath")
        fac.operation = "MULTIPLY"
        fac.inputs[1].default_value = speckle
        nt.links.new(fleck_ramp.outputs["Color"], fac.inputs[0])
        nt.links.new(fac.outputs[0], _sock(speckle_mix.inputs, "Factor_Float"))
        colour_out = _sock(speckle_mix.outputs, "Result_Color")

    nt.links.new(colour_out, bsdf.inputs["Base Color"])

    # Layer-line bump: horizontal rings stacked in Z (object space).
    bump_strength = float(p.get("layer_bump", 0.0)) * bump_scale
    if bump_strength > 0.0:
        coord = nt.nodes.new("ShaderNodeTexCoord")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Z"
        wave.wave_profile = "SIN"
        wave.inputs["Scale"].default_value = float(p.get("layer_scale", 240.0))
        wave.inputs["Distortion"].default_value = 0.35
        wave.inputs["Detail"].default_value = 1.0
        nt.links.new(coord.outputs["Object"], wave.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = min(1.0, bump_strength)
        bump.inputs["Distance"].default_value = 0.0006
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    base_roughness = min(1.0, max(0.02, float(p["roughness"]) * roughness_scale))
    if final:
        # Roughness variation: micro noise modulates the base roughness so
        # highlights break up like real FDM layers rather than looking CG-smooth.
        rough_var = float(p.get("final_roughness_variation", 0.0))
        if rough_var > 0.0:
            rnoise = nt.nodes.new("ShaderNodeTexNoise")
            rnoise.inputs["Scale"].default_value = float(p.get("final_noise_scale", 240.0))
            rnoise.inputs["Detail"].default_value = 3.0
            rnoise.inputs["Roughness"].default_value = 0.6
            rcoord = nt.nodes.new("ShaderNodeTexCoord")
            nt.links.new(rcoord.outputs["Object"], rnoise.inputs["Vector"])
            rmap = nt.nodes.new("ShaderNodeMapRange")
            rmap.inputs["To Min"].default_value = max(0.02, base_roughness * (1.0 - rough_var))
            rmap.inputs["To Max"].default_value = min(1.0, base_roughness * (1.0 + rough_var))
            nt.links.new(rnoise.outputs["Fac"], rmap.inputs["Value"])
            nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = base_roughness
    else:
        bsdf.inputs["Roughness"].default_value = base_roughness
    bsdf.inputs["Metallic"].default_value = float(p.get("metallic", 0.0))
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = float(p.get("ior", 1.45))
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = float(p.get("specular", 0.5))
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = float(p.get("coat_weight", 0.0))
        bsdf.inputs["Coat Roughness"].default_value = float(p.get("coat_roughness", 0.1))
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = float(p.get("sheen_weight", 0.0))
        bsdf.inputs["Sheen Roughness"].default_value = float(p.get("sheen_roughness", 0.5))
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = float(p.get("transmission", 0.0))
    if final:
        # Translucent PETG/PLA: a touch of subsurface scattering gives thin
        # walls and highlighted edges their characteristic milky glow.
        sss = float(p.get("final_subsurface", 0.0))
        if sss > 0.0 and "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = sss
            if "Subsurface Radius" in bsdf.inputs:
                bsdf.inputs["Subsurface Radius"].default_value = (
                    float(p.get("final_subsurface_radius", 0.0015)),
                    float(p.get("final_subsurface_radius", 0.0015)),
                    float(p.get("final_subsurface_radius", 0.0015)),
                )
            if "Subsurface Scale" in bsdf.inputs:
                bsdf.inputs["Subsurface Scale"].default_value = 0.002
        # Silk/translucent anisotropic highlight tuning.
        aniso = float(p.get("final_anisotropic", 0.0))
        if aniso > 0.0 and "Anisotropic" in bsdf.inputs:
            bsdf.inputs["Anisotropic"].default_value = aniso

    _CACHE[key] = mat
    return mat


def simple_material(
    name: str,
    colour,
    *,
    roughness: float = 0.5,
    metallic: float = 0.0,
    emission: str | tuple | None = None,
    emission_strength: float = 1.0,
    alpha: float = 1.0,
    transmission: float = 0.0,
    ior: float = 1.45,
    coat: float = 0.0,
    sheen: float = 0.0,
    specular: float = 0.5,
) -> bpy.types.Material:
    """Plain Principled material for scene props (accepts hex or linear rgba)."""
    if isinstance(colour, str):
        rgba = hex_to_linear_rgba(colour)
    else:
        rgba = tuple(float(c) for c in colour)
        if len(rgba) == 3:
            rgba = (rgba[0], rgba[1], rgba[2], 1.0)
    key = ("simple", name, tuple(round(c, 4) for c in rgba), round(roughness, 3), round(metallic, 3), emission, round(emission_strength, 3), round(alpha, 3), round(transmission, 3), round(coat, 3), round(sheen, 3))
    if key in _CACHE:
        return _CACHE[key]
    mat, nt, bsdf = _new_material(name)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = float(ior)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = float(specular)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = float(coat)
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = float(sheen)
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = float(transmission)
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = float(alpha)
    if emission is not None:
        if isinstance(emission, str):
            em = hex_to_linear_rgba(emission)
        else:
            em = tuple(float(c) for c in emission)
            if len(em) == 3:
                em = (em[0], em[1], em[2], 1.0)
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = em
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    _CACHE[key] = mat
    return mat


def emissive_material(name: str, colour: str, strength: float = 5.0) -> bpy.types.Material:
    """Pure emission (LEDs, screens, indicator lights)."""
    key = ("emissive", name, colour, round(strength, 3))
    if key in _CACHE:
        return _CACHE[key]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_to_linear_rgba(colour)
    em.inputs["Strength"].default_value = float(strength)
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    _CACHE[key] = mat
    return mat


def make_material(name: str, preset: str, colour: str, **overrides) -> bpy.types.Material:
    """Generic material factory: filament preset or explicit simple material."""
    if preset in PRESETS:
        return make_filament_material(name, preset, colour, **overrides)
    return simple_material(name, colour, **overrides)


def linear_rgb(hex_colour: str) -> tuple[float, float, float]:
    r, g, b, _ = hex_to_linear_rgba(hex_colour)
    return (r, g, b)

