"""Pure-Python filament preset definitions.

Kept free of bpy imports so the manifest validator and unit tests can run with
the system Python, outside Blender.
"""

from __future__ import annotations

import re

# Node parameters consumed by renders.materials.build_filament_material().
# Values are deliberately conservative: 3D printed parts should read as
# injection-moulded/printed plastic, not chrome or glass, unless the preset is
# pla_silk.
PRESETS = {
    "petg": {
        "label": "PETG",
        "description": "Satin-gloss thermoplastic, slightly translucent highlights; the workhorse for functional prints.",
        "roughness": 0.30,
        "metallic": 0.0,
        "coat_weight": 0.22,
        "coat_roughness": 0.12,
        "sheen_weight": 0.05,
        "sheen_roughness": 0.4,
        "specular": 0.5,
        "ior": 1.57,
        "transmission": 0.0,
        "layer_bump": 0.07,
        "layer_scale": 220.0,
        "speckle": 0.0,
        "colour_variation": 0.03,
        "final": {
            "layer_bump": 0.10,
            "layer_scale": 380.0,
            "final_roughness_variation": 0.22,
            "final_noise_scale": 180.0,
            "final_subsurface": 0.06,
            "final_subsurface_radius": 0.0018,
            "coat_weight": 0.26,
            "coat_roughness": 0.09,
            "sheen_weight": 0.06,
        },
    },
    "petg_hs_matte": {
        "label": "PETG-HS Matte",
        "description": "High-speed matte PETG with a soft, low-glare surface and visible layer texture.",
        "roughness": 0.62,
        "metallic": 0.0,
        "coat_weight": 0.0,
        "coat_roughness": 0.3,
        "sheen_weight": 0.18,
        "sheen_roughness": 0.55,
        "specular": 0.38,
        "ior": 1.57,
        "transmission": 0.0,
        "layer_bump": 0.12,
        "layer_scale": 240.0,
        "speckle": 0.0,
        "colour_variation": 0.04,
        "final": {
            "layer_bump": 0.16,
            "layer_scale": 400.0,
            "final_roughness_variation": 0.3,
            "final_noise_scale": 220.0,
            "final_subsurface": 0.03,
            "final_subsurface_radius": 0.0012,
            "sheen_weight": 0.22,
        },
    },
    "petg_cf": {
        "label": "PETG-CF",
        "description": "Carbon-fibre filled PETG: charcoal base with fine speckle and a low-sheen engineering finish.",
        "roughness": 0.46,
        "metallic": 0.0,
        "coat_weight": 0.10,
        "coat_roughness": 0.25,
        "sheen_weight": 0.08,
        "sheen_roughness": 0.5,
        "specular": 0.45,
        "ior": 1.57,
        "transmission": 0.0,
        "layer_bump": 0.10,
        "layer_scale": 260.0,
        "speckle": 0.35,
        "colour_variation": 0.08,
        "final": {
            "layer_bump": 0.13,
            "layer_scale": 420.0,
            "final_roughness_variation": 0.28,
            "final_noise_scale": 300.0,
            "speckle": 0.42,
            "sheen_weight": 0.1,
        },
    },
    "pla": {
        "label": "PLA",
        "description": "Clean, crisp everyday PLA with a soft gloss.",
        "roughness": 0.40,
        "metallic": 0.0,
        "coat_weight": 0.16,
        "coat_roughness": 0.18,
        "sheen_weight": 0.04,
        "sheen_roughness": 0.4,
        "specular": 0.5,
        "ior": 1.46,
        "transmission": 0.0,
        "layer_bump": 0.09,
        "layer_scale": 260.0,
        "speckle": 0.0,
        "colour_variation": 0.03,
        "final": {
            "layer_bump": 0.12,
            "layer_scale": 420.0,
            "final_roughness_variation": 0.2,
            "final_noise_scale": 200.0,
            "final_subsurface": 0.05,
            "final_subsurface_radius": 0.0015,
            "coat_weight": 0.2,
            "coat_roughness": 0.14,
        },
    },
    "pla_silk": {
        "label": "PLA Silk",
        "description": "Tri-colour-style silk PLA with a metallic sheen and bright anisotropic highlights.",
        "roughness": 0.22,
        "metallic": 0.38,
        "coat_weight": 0.5,
        "coat_roughness": 0.08,
        "sheen_weight": 0.25,
        "sheen_roughness": 0.3,
        "specular": 0.65,
        "ior": 1.46,
        "transmission": 0.0,
        "layer_bump": 0.035,
        "layer_scale": 260.0,
        "speckle": 0.0,
        "colour_variation": 0.05,
        "final": {
            "layer_bump": 0.045,
            "layer_scale": 460.0,
            "final_roughness_variation": 0.16,
            "final_noise_scale": 140.0,
            "final_anisotropic": 0.45,
            "coat_weight": 0.55,
            "coat_roughness": 0.06,
            "sheen_weight": 0.3,
            "sheen_roughness": 0.25,
        },
    },
    "tpu": {
        "label": "TPU",
        "description": "Flexible matte TPU with a rubbery, low-gloss surface.",
        "roughness": 0.72,
        "metallic": 0.0,
        "coat_weight": 0.0,
        "coat_roughness": 0.4,
        "sheen_weight": 0.25,
        "sheen_roughness": 0.6,
        "specular": 0.35,
        "ior": 1.50,
        "transmission": 0.0,
        "layer_bump": 0.05,
        "layer_scale": 300.0,
        "speckle": 0.0,
        "colour_variation": 0.035,
        "final": {
            "layer_bump": 0.07,
            "layer_scale": 480.0,
            "final_roughness_variation": 0.26,
            "final_noise_scale": 260.0,
            "final_subsurface": 0.04,
            "final_subsurface_radius": 0.001,
            "sheen_weight": 0.3,
        },
    },
}

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")


def is_hex_colour(value: str) -> bool:
    return isinstance(value, str) and bool(_HEX_RE.match(value.strip()))


def srgb_to_linear(channel: float) -> float:
    """Convert an sRGB 0..1 channel to scene-linear (Blender Principled expects linear)."""
    c = max(0.0, min(1.0, float(channel)))
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    """Parse '#RRGGBB' or '#RGB' to sRGB floats."""
    if not is_hex_colour(value):
        raise ValueError(f"Not a hex colour: {value!r}")
    s = value.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def hex_to_linear_rgba(value: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    r, g, b = hex_to_rgb(value)
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), float(alpha))


def scale_colour(rgba: tuple[float, float, float, float], factor: float) -> tuple[float, float, float, float]:
    """Lighten/darken an sRGB colour by a multiplicative factor (clamped)."""
    r, g, b, a = rgba
    return (min(1.0, max(0.0, r * factor)), min(1.0, max(0.0, g * factor)), min(1.0, max(0.0, b * factor)), a)


def mix_colour(a: tuple[float, float, float, float], b: tuple[float, float, float, float], t: float) -> tuple[float, float, float, float]:
    t = max(0.0, min(1.0, t))
    return tuple(a[i] * (1.0 - t) + b[i] * t for i in range(4))  # type: ignore[return-value]


def validate_presets() -> list[str]:
    errors = []
    required = {"label", "roughness", "metallic", "coat_weight", "layer_bump", "layer_scale"}
    for name, params in PRESETS.items():
        missing = required - params.keys()
        if missing:
            errors.append(f"material preset {name!r} missing keys: {sorted(missing)}")
        if not 0.0 <= params.get("roughness", -1) <= 1.0:
            errors.append(f"material preset {name!r} roughness out of range")
        final = params.get("final")
        if final is not None:
            if not isinstance(final, dict):
                errors.append(f"material preset {name!r}: 'final' overrides must be a mapping")
            else:
                unknown = set(final) - set(params) - {
                    "final_roughness_variation",
                    "final_noise_scale",
                    "final_subsurface",
                    "final_subsurface_radius",
                    "final_anisotropic",
                    "specular",
                    "layer_bump",
                    "layer_scale",
                    "sheen_weight",
                    "sheen_roughness",
                    "speckle",
                }
                known = set(params) | {
                    "final_roughness_variation",
                    "final_noise_scale",
                    "final_subsurface",
                    "final_subsurface_radius",
                    "final_anisotropic",
                }
                if unknown - known:
                    errors.append(f"material preset {name!r}: unknown final override keys {sorted(unknown - known)}")
                for key in ("roughness", "metallic", "coat_weight", "sheen_weight", "layer_bump"):
                    if key in final and not (0.0 <= float(final[key]) <= 1.0):
                        errors.append(f"material preset {name!r}: final.{key} out of range")
    return errors


def final_params(preset: str) -> dict:
    """Merged preset parameters for the final tier (base + final overrides)."""
    base = dict(PRESETS[preset])
    final = base.pop("final", None)
    if isinstance(final, dict):
        base.update(final)
    return base
