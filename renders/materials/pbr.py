"""PBR material library for final-tier renders.

Two layers:

* Pure-Python helpers (no bpy): load and validate the PBR/HDRI manifests,
  resolve family maps, decide whether PBR is active for a render tier, and
  expose preset/HDRI metadata for tests and validation.
* Blender node builders: build image-based PBR materials (albedo, normal,
  roughness, AO, optional metal) using Box projection so un-UV'd primitives
  work, and build HDRI world environments.

Assets are vendored CC0 files under renders/assets/pbr/ and renders/assets/hdri/
(see renders/assets/CREDITS.md and the manifest.yaml files). PBR is used on the
final tier only; preview tier stays fast and procedural. Any missing asset or
manifest degrades gracefully with a warning instead of failing the render.
"""

from __future__ import annotations

import hashlib
import warnings
from pathlib import Path
from typing import Any

try:  # PyYAML is available in the system Python and Blender's bundled Python.
    import yaml
except Exception:  # pragma: no cover - Blender always ships yaml
    yaml = None  # type: ignore[assignment]

# Families the manifest validator expects every manifest to cover.
REQUIRED_FAMILIES = (
    "plastic",
    "plastic_matte",
    "wood",
    "plaster_paint",
    "tile",
    "metal_brushed",
    "metal_painted",
    "fabric",
    "carpet",
    "concrete",
    "rubber",
    "grass",
    "sand",
    "bark",
    "leaves",
    "gravel",
    "asphalt",
    "brick",
    "brushed_metal",
    "painted_metal_powder",
    "dark_wood",
    "white_plaster",
    "woven_fabric",
    "office_carpet",
    "garage_floor",
    "laminate_floor",
)

# Asset size budget (bytes) for the vendored PBR + HDRI sets.
TOTAL_SIZE_BUDGET_BYTES = 128 * 1024 * 1024
MAP_KEYS = ("albedo", "normal", "roughness", "ao", "metal")

_DEFAULT_ASSETS_ROOT = Path(__file__).resolve().parents[1] / "assets"


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


class AssetManifestError(ValueError):
    pass


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise AssetManifestError(f"asset manifest not found: {path}")
    if yaml is None:
        raise AssetManifestError("PyYAML is required to read asset manifests")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise AssetManifestError(f"cannot parse {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise AssetManifestError(f"{path}: manifest root must be a mapping")
    return data


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_assets_root(assets_root: str | Path | None) -> Path:
    if assets_root is None:
        return _DEFAULT_ASSETS_ROOT
    p = Path(assets_root)
    if not p.is_absolute():
        p = _repo_root() / p
    return p


def load_pbr_manifest(assets_root: str | Path | None = None) -> dict[str, Any]:
    """Load renders/assets/pbr/manifest.yaml into a normalised dict.

    Returns {"root", "manifest_path", "defaults", "families"} where each
    family mapping has its maps resolved to {"file","path","bytes","sha256"}.
    """
    root = _resolve_assets_root(assets_root)
    pbr_root = root / "pbr"
    manifest_path = pbr_root / "manifest.yaml"
    data = _load_yaml(manifest_path)
    families_raw = data.get("families") or {}
    if not isinstance(families_raw, dict):
        raise AssetManifestError(f"{manifest_path}: 'families' must be a mapping")
    families: dict[str, dict[str, Any]] = {}
    for fam, entry in families_raw.items():
        if not isinstance(entry, dict):
            continue
        maps: dict[str, dict[str, Any]] = {}
        maps_raw = entry.get("maps") or {}
        for map_key, map_entry in maps_raw.items():
            if map_key not in MAP_KEYS or not isinstance(map_entry, dict):
                continue
            file_name = map_entry.get("file") or f"{map_key}.jpg"
            path = pbr_root / fam / file_name
            maps[map_key] = {
                "file": file_name,
                "path": path,
                "exists": path.is_file(),
                "bytes": int(map_entry.get("bytes", 0) or 0),
                "sha256": map_entry.get("sha256", ""),
            }
        families[fam] = {
            "label": entry.get("label", fam),
            "description": entry.get("description", ""),
            "source": entry.get("source", ""),
            "source_url": entry.get("source_url", ""),
            "license": entry.get("license", ""),
            "authors": list(entry.get("authors") or []),
            "resolution": entry.get("resolution", data.get("defaults", {}).get("resolution", "1k")),
            "tintable": bool(entry.get("tintable", True)),
            "scale_hint": float(entry.get("scale_hint", 1.0)),
            "mean_luminance": entry.get("mean_luminance"),
            "normalise_tint": bool(entry.get("normalise_tint", True)),
            "maps": maps,
        }
    return {
        "root": pbr_root,
        "manifest_path": manifest_path,
        "defaults": dict(data.get("defaults") or {}),
        "families": families,
    }


def load_hdri_manifest(assets_root: str | Path | None = None) -> dict[str, Any]:
    """Load renders/assets/hdri/manifest.yaml with resolved HDRI paths."""
    root = _resolve_assets_root(assets_root)
    hdri_root = root / "hdri"
    manifest_path = hdri_root / "manifest.yaml"
    data = _load_yaml(manifest_path)
    raw = data.get("hdris") or {}
    if not isinstance(raw, dict):
        raise AssetManifestError(f"{manifest_path}: 'hdris' must be a mapping")
    hdris: dict[str, dict[str, Any]] = {}
    for key, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        file_name = entry.get("file") or f"{key}.hdr"
        path = hdri_root / file_name
        hdris[key] = {
            "name": entry.get("name", key),
            "category": entry.get("category", ""),
            "file": file_name,
            "path": path,
            "exists": path.is_file(),
            "bytes": int(entry.get("bytes", 0) or 0),
            "sha256": entry.get("sha256", ""),
            "source": entry.get("source", ""),
            "source_url": entry.get("source_url", ""),
            "license": entry.get("license", ""),
            "authors": list(entry.get("authors") or []),
            "resolution": entry.get("resolution", ""),
        }
    return {
        "root": hdri_root,
        "manifest_path": manifest_path,
        "defaults": dict(data.get("defaults") or {}),
        "hdris": hdris,
    }


def validate_asset_manifests(assets_root: str | Path | None = None, *, verify_hashes: bool = True) -> dict[str, Any]:
    """Validate vendored PBR/HDRI manifests, referenced files, hashes and budget.

    Returns {"ok", "errors", "warnings", "total_bytes", "families", "hdris",
    "assets_root"}. Never raises for missing manifests: missing assets are
    reported as errors (and are treated as "PBR unavailable" by the renderer).
    """
    root = _resolve_assets_root(assets_root)
    errors: list[str] = []
    warnings: list[str] = []
    total_bytes = 0
    families_report: dict[str, Any] = {}
    hdris_report: dict[str, Any] = {}

    try:
        pbr = load_pbr_manifest(root)
    except AssetManifestError as exc:
        errors.append(str(exc))
        pbr = {"families": {}, "root": root / "pbr"}
    for fam in REQUIRED_FAMILIES:
        if fam not in pbr["families"]:
            errors.append(f"PBR manifest missing required family {fam!r}")
        elif fam == "plastic_matte" and "plastic" in pbr["families"]:
            pass
    for fam, entry in sorted(pbr["families"].items()):
        maps_report = {}
        if "albedo" not in entry["maps"]:
            errors.append(f"PBR family {fam!r}: missing albedo map")
        for map_key, info in sorted(entry["maps"].items()):
            path: Path = info["path"]
            if not path.is_file():
                errors.append(f"PBR family {fam!r}: {map_key} map missing: {path}")
                maps_report[map_key] = {"file": info["file"], "exists": False}
                continue
            actual = path.stat().st_size
            total_bytes += actual
            digest = None
            if verify_hashes and info.get("sha256"):
                digest = sha256_file(path)
                if digest.lower() != str(info["sha256"]).lower():
                    errors.append(f"PBR family {fam!r}: {map_key} map sha256 mismatch for {info['file']}")
            if info.get("bytes") and int(info["bytes"]) != actual:
                errors.append(
                    f"PBR family {fam!r}: {map_key} map size mismatch for {info['file']} "
                    f"(manifest {info['bytes']} != actual {actual})"
                )
            if info.get("sha256") and not digest and verify_hashes:
                pass
            maps_report[map_key] = {"file": info["file"], "exists": True, "bytes": actual, "sha256": info.get("sha256", "")}
        if not entry.get("license"):
            errors.append(f"PBR family {fam!r}: missing license")
        families_report[fam] = {"label": entry["label"], "license": entry["license"], "maps": maps_report}

    try:
        hdri = load_hdri_manifest(root)
    except AssetManifestError as exc:
        errors.append(str(exc))
        hdri = {"hdris": {}, "root": root / "hdri"}
    if not hdri["hdris"]:
        errors.append("HDRI manifest has no entries")
    for key, entry in sorted(hdri["hdris"].items()):
        path = entry["path"]
        if not path.is_file():
            errors.append(f"HDRI {key!r}: file missing: {path}")
            hdris_report[key] = {"file": entry["file"], "exists": False}
            continue
        actual = path.stat().st_size
        total_bytes += actual
        if entry.get("bytes") and int(entry["bytes"]) != actual:
            errors.append(f"HDRI {key!r}: size mismatch (manifest {entry['bytes']} != actual {actual})")
        if verify_hashes and entry.get("sha256"):
            if sha256_file(path).lower() != str(entry["sha256"]).lower():
                errors.append(f"HDRI {key!r}: sha256 mismatch for {entry['file']}")
        if not entry.get("license"):
            errors.append(f"HDRI {key!r}: missing license")
        hdris_report[key] = {"file": entry["file"], "exists": True, "bytes": actual, "license": entry.get("license", "")}

    if total_bytes > TOTAL_SIZE_BUDGET_BYTES:
        errors.append(
            f"vendored asset size {total_bytes} bytes exceeds budget {TOTAL_SIZE_BUDGET_BYTES} bytes "
            f"({total_bytes / (1024 * 1024):.1f} MB > {TOTAL_SIZE_BUDGET_BYTES / (1024 * 1024):.0f} MB)"
        )
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "total_bytes": total_bytes,
        "assets_root": str(root),
        "families": families_report,
        "hdris": hdris_report,
    }


def pbr_enabled_for_tier(tier: str, manifest_or_config: Any = None) -> bool:
    """Return True when PBR assets should be used for the given render tier.

    Config resolution order (first match wins):
    1. ``manifest.tiers[tier]["pbr"]`` (bool) in renders/config.yaml
    2. ``manifest.defaults["pbr"]``: "final" (default) | "always" | "off" | bool
    3. Built-in default: final -> True, others -> False.
    """
    tier_name = str(tier or "").lower()
    tier_cfg: dict[str, Any] = {}
    defaults: dict[str, Any] = {}
    if manifest_or_config is not None:
        if isinstance(manifest_or_config, dict):
            tier_cfg = (manifest_or_config.get("tiers") or {}).get(tier_name) or {}
            defaults = manifest_or_config.get("defaults") or {}
        else:
            tiers = getattr(manifest_or_config, "tiers", None) or {}
            tier_cfg = tiers.get(tier_name) or {}
            defaults = getattr(manifest_or_config, "defaults", None) or {}
    if isinstance(tier_cfg, dict) and "pbr" in tier_cfg:
        return bool(tier_cfg["pbr"])
    setting = defaults.get("pbr", "final") if isinstance(defaults, dict) else "final"
    if isinstance(setting, bool):
        return setting
    s = str(setting).strip().lower()
    if s in ("off", "false", "no", "none", "disabled"):
        return False
    if s in ("always", "all", "true", "yes", "on"):
        return True
    # "final" (or anything else): final tier only.
    return tier_name == "final"


def assets_available(assets_root: str | Path | None = None) -> tuple[bool, list[str]]:
    """Check that PBR and HDRI manifests and at least one usable family exist."""
    problems: list[str] = []
    root = _resolve_assets_root(assets_root)
    try:
        pbr = load_pbr_manifest(root)
        usable = [f for f, e in pbr["families"].items() if any(m.get("exists") for m in e["maps"].values())]
        if not usable:
            problems.append("no usable PBR families (maps missing)")
    except AssetManifestError as exc:
        problems.append(str(exc))
    try:
        hdri = load_hdri_manifest(root)
        if not any(e.get("exists") for e in hdri["hdris"].values()):
            problems.append("no usable HDRIs (files missing)")
    except AssetManifestError as exc:
        problems.append(str(exc))
    return (not problems, problems)


def resolve_family(manifest: dict[str, Any] | None, family: str) -> dict[str, Any] | None:
    """Pick a usable family entry, falling back from plastic_matte to plastic etc."""
    if not manifest:
        return None
    families = manifest.get("families") or {}
    candidates = [family]
    if family == "plastic_matte":
        candidates.append("plastic")
    if family in ("metal_painted", "metal_brushed") and "metal_painted" not in candidates:
        candidates.append("metal_painted")
    for cand in candidates:
        entry = families.get(cand)
        if entry and any(m.get("exists") for m in (entry.get("maps") or {}).values()):
            return entry
    return None


# ---------------------------------------------------------------------------
# Blender node builders (imported lazily so the pure-Python helpers work
# outside Blender).
# ---------------------------------------------------------------------------

_PBR_CACHE: dict[tuple, Any] = {}


def clear_pbr_cache() -> None:
    _PBR_CACHE.clear()


def _sock(sockets, identifier: str):
    for socket in sockets:
        if socket.identifier == identifier:
            return socket
    raise KeyError(f"No socket with identifier {identifier!r}")


def _load_image(path: Path, *, non_color: bool) -> Any:
    import bpy  # type: ignore

    img = bpy.data.images.get(path.name)
    # Blender deduplicates images by filepath; reuse when already loaded.
    for existing in bpy.data.images:
        if existing.filepath == str(path):
            img = existing
            break
    else:
        img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    return img


def pbr_material(
    name: str,
    family: str,
    colour: str | tuple | None = None,
    *,
    scale: float = 1.0,
    roughness: float | None = None,
    metallic: float = 0.0,
    tint_strength: float = 1.0,
    normal_strength: float = 1.0,
    coat: float = 0.0,
    sheen: float = 0.0,
    specular: float | None = None,
    transmission: float = 0.0,
    ior: float | None = None,
    emission: str | None = None,
    emission_strength: float = 0.0,
    assets_root: str | Path | None = None,
    pbr_manifest: dict[str, Any] | None = None,
    bump_scale: float = 1.0,
):
    """Build (or reuse) an image-based PBR material for a texture family.

    ``colour`` tints the albedo (multiplied after desaturating to luminance so
    tintable families take the requested colour while keeping grain). When the
    family or its maps are missing this returns None so callers can fall back
    to the procedural material.
    """
    import bpy  # type: ignore

    from renders.materials.presets import hex_to_linear_rgba

    if pbr_manifest is None:
        try:
            pbr_manifest = load_pbr_manifest(assets_root)
        except AssetManifestError as exc:
            warnings.warn(f"PBR unavailable: {exc}", RuntimeWarning, stacklevel=2)
            return None
    entry = resolve_family(pbr_manifest, family)
    if entry is None:
        warnings.warn(f"PBR family {family!r} unavailable; falling back to procedural material", RuntimeWarning, stacklevel=2)
        return None
    rgba = None
    if isinstance(colour, str):
        rgba = hex_to_linear_rgba(colour)
    elif colour is not None:
        t = tuple(float(c) for c in colour)
        rgba = t if len(t) == 4 else (t[0], t[1], t[2], 1.0)
    key = (
        "pbr", name, family, entry.get("label"), rgba, round(scale, 3),
        None if roughness is None else round(roughness, 3), round(metallic, 3),
        round(tint_strength, 3), round(normal_strength, 3), round(coat, 3), round(sheen, 3),
        None if specular is None else round(specular, 3), round(transmission, 3),
        ior, emission, round(emission_strength, 3), round(bump_scale, 3),
    )
    if key in _PBR_CACHE:
        return _PBR_CACHE[key]

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-960, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-760, 0)
    # Box projection handles primitives without UVs (most props/scenes).
    mapping.vector_type = "TEXTURE"
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    maps = entry["maps"]
    scale_factor = float(entry.get("scale_hint", 1.0)) * float(scale)
    mapping.inputs["Scale"].default_value = (scale_factor, scale_factor, scale_factor)

    def image_node(map_key: str, *, non_color: bool, y: float):
        info = maps.get(map_key)
        if not info or not info.get("exists"):
            return None
        img = _load_image(Path(info["path"]), non_color=non_color)
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.label = f"{family}:{map_key}"
        node.location = (-520, y)
        # Box projection works without UV maps; blend for soft seams.
        try:
            node.projection = "BOX"
            node.projection_blend = 0.3
        except Exception:
            pass
        nt.links.new(mapping.outputs["Vector"], node.inputs["Vector"])
        return node

    albedo = image_node("albedo", non_color=False, y=320)
    if albedo is None:
        warnings.warn(f"PBR family {family!r}: albedo missing; falling back to procedural material", RuntimeWarning, stacklevel=2)
        bpy.data.materials.remove(mat)
        return None

    colour_out = albedo.outputs["Color"]

    # Tintable families: multiply the albedo luminance detail (normalised
    # around 1.0) with the requested colour so the colour drives hue/brightness
    # while the texture keeps its grain. Non-tintable families use albedo raw.
    if rgba is not None and entry.get("tintable", True) and float(tint_strength) > 0.0:
        lum = nt.nodes.new("ShaderNodeRGBToBW")
        lum.location = (-260, 360)
        nt.links.new(albedo.outputs["Color"], lum.inputs["Color"])
        mean_srgb = float(entry.get("mean_luminance", 0.5) or 0.5)
        mean_lin = max(0.05, mean_srgb ** 2.2)
        std_srgb = float(entry.get("luminance_std", 0.05) or 0.05)
        contrast = max(0.10, min(0.45, 2.5 * std_srgb / max(0.05, mean_srgb)))
        grain = nt.nodes.new("ShaderNodeMapRange")
        grain.location = (-60, 360)
        grain.clamp = True
        grain.inputs["From Min"].default_value = max(0.0, mean_lin - 2.5 * (mean_lin * contrast))
        grain.inputs["From Max"].default_value = min(1.0, mean_lin + 2.5 * (mean_lin * contrast))
        grain.inputs["To Min"].default_value = 1.0 - contrast
        grain.inputs["To Max"].default_value = 1.0 + contrast
        nt.links.new(lum.outputs["Val"], grain.inputs["Value"])
        tint_rgb = nt.nodes.new("ShaderNodeRGB")
        tint_rgb.location = (-60, 140)
        tint_rgb.outputs[0].default_value = rgba
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.location = (140, 260)
        _sock(mul.inputs, "Factor_Float").default_value = 1.0
        nt.links.new(tint_rgb.outputs[0], _sock(mul.inputs, "A_Color"))
        nt.links.new(grain.outputs["Result"], _sock(mul.inputs, "B_Color"))
        colour_out = _sock(mul.outputs, "Result_Color")

    # AO multiply into base colour (strengthened slightly for contact shading).
    ao = image_node("ao", non_color=True, y=80)
    if ao is not None:
        ao_mix = nt.nodes.new("ShaderNodeMix")
        ao_mix.data_type = "RGBA"
        ao_mix.blend_type = "MULTIPLY"
        ao_mix.location = (60, 300)
        _sock(ao_mix.inputs, "Factor_Float").default_value = 0.85
        nt.links.new(colour_out, _sock(ao_mix.inputs, "A_Color"))
        nt.links.new(ao.outputs["Color"], _sock(ao_mix.inputs, "B_Color"))
        colour_out = _sock(ao_mix.outputs, "Result_Color")

    nt.links.new(colour_out, bsdf.inputs["Base Color"])

    rough = image_node("roughness", non_color=True, y=-160)
    if rough is not None:
        if roughness is not None:
            rmap = nt.nodes.new("ShaderNodeMapRange")
            rmap.location = (-260, -160)
            rmap.inputs["To Min"].default_value = max(0.02, float(roughness) * 0.6)
            rmap.inputs["To Max"].default_value = min(1.0, float(roughness) * 1.4)
            nt.links.new(rough.outputs["Color"], rmap.inputs["Value"])
            nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    elif roughness is not None:
        bsdf.inputs["Roughness"].default_value = float(roughness)

    metal = image_node("metal", non_color=True, y=-400)
    if metal is not None:
        nt.links.new(metal.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = float(metallic)

    normal_tex = image_node("normal", non_color=True, y=-640)
    if normal_tex is not None:
        nnode = nt.nodes.new("ShaderNodeNormalMap")
        nnode.location = (-260, -640)
        nnode.inputs["Strength"].default_value = max(0.0, float(normal_strength) * float(bump_scale))
        nt.links.new(normal_tex.outputs["Color"], nnode.inputs["Color"])
        nt.links.new(nnode.outputs["Normal"], bsdf.inputs["Normal"])

    if ior is not None and "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = float(ior)
    if specular is not None and "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = float(specular)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = float(coat)
        bsdf.inputs["Coat Roughness"].default_value = 0.1
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = float(sheen)
        bsdf.inputs["Sheen Roughness"].default_value = 0.5
    if transmission and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = float(transmission)
    if emission is not None:
        from renders.materials.presets import hex_to_linear_rgba as _hex

        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = _hex(emission)
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)

    _PBR_CACHE[key] = mat
    return mat


def pbr_available(assets_root: str | Path | None = None) -> tuple[bool, dict[str, Any] | None]:
    """Return (available, pbr_manifest) without raising."""
    ok, _problems = assets_available(assets_root)
    if not ok:
        return False, None
    try:
        return True, load_pbr_manifest(assets_root)
    except AssetManifestError:
        return False, None
