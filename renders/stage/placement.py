"""Deterministic prop library loader, validator and placement planner.

Reads ``renders/assets/props/manifest.yaml`` (procedural CC0 GLB props) and
chooses/places library props around a subject without collisions. Pure-Python
at import time; the Blender import helpers lazily import ``bpy``.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = REPO_ROOT / "renders" / "assets" / "props" / "manifest.yaml"
DEFAULT_PROPS_ROOT = REPO_ROOT / "renders" / "assets" / "props"

DEFAULT_PLACEMENT: dict[str, Any] = {
    "default_z": 0.0,
    "wall_mount": False,
    "collision_radius_m": 0.25,
    "scale": 1.0,
}
REQUIRED_PROP_KEYS = ("id", "name", "category", "files")


class PropManifestError(ValueError):
    """Raised when the props manifest is malformed or references missing files."""


def _as_list3(value: Any, default: Sequence[float] = (0.0, 0.0, 0.0)) -> list[float]:
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return [float(v) for v in value]
        except (TypeError, ValueError):
            pass
    return [float(v) for v in default]


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path: str | Path) -> str:
    return _file_sha256(Path(path))


def load_props_manifest(path: str | Path | None = None) -> dict[str, Any]:
    manifest_path = Path(path) if path else DEFAULT_MANIFEST
    if not manifest_path.is_file():
        raise PropManifestError(f"props manifest not found: {manifest_path}")
    try:
        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PropManifestError(f"props manifest YAML error: {exc}") from exc
    if not isinstance(data, dict):
        raise PropManifestError("props manifest root must be a mapping")
    return data


def _prop_root(manifest_path: Path | None = None) -> Path:
    return (manifest_path.parent if manifest_path else DEFAULT_MANIFEST.parent)


def load_asset_catalogue(
    path: str | Path | None = None,
    *,
    include_bounds: bool = True,
) -> list[dict[str, Any]]:
    """Return normalised prop entries (id, name, category, tags, file, ...)."""
    manifest_path = Path(path) if path else DEFAULT_MANIFEST
    data = load_props_manifest(manifest_path)
    defaults = dict(DEFAULT_PLACEMENT)
    defaults.update(data.get("defaults") or {})
    root = _prop_root(manifest_path)
    catalogue: list[dict[str, Any]] = []
    for raw in data.get("props") or []:
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        files = raw.get("files") or []
        first = files[0] if files else {}
        if isinstance(first, str):
            first = {"path": first, "format": Path(first).suffix.lstrip(".") or "glb"}
        file_rel = str(first.get("path", f"{raw['id']}.glb"))
        placement = dict(DEFAULT_PLACEMENT)
        placement.update(raw.get("placement") or {})
        entry: dict[str, Any] = {
            "id": str(raw["id"]),
            "name": str(raw.get("name", raw["id"])),
            "category": str(raw.get("category", "prop")),
            "tags": [str(t) for t in (raw.get("tags") or [])],
            "description": str(raw.get("description", "")),
            "file": file_rel,
            "path": str((root / file_rel).resolve()),
            "format": str(first.get("format", "glb")),
            "files": [dict(f) if isinstance(f, dict) else {"path": str(f)} for f in files],
            "placement": placement,
            "materials": list(raw.get("materials") or []),
            "licence": raw.get("licence", defaults.get("licence", "CC0-1.0")),
            "source": raw.get("source", defaults.get("source", "")),
        }
        if include_bounds:
            bounds = raw.get("bounds") or {}
            entry["bounds"] = {
                "min_m": _as_list3(bounds.get("min_m")),
                "max_m": _as_list3(bounds.get("max_m")),
                "size_m": _as_list3(bounds.get("size_m"), _as_list3(bounds.get("max_m"))),
            }
        catalogue.append(entry)
    return catalogue


def validate_props_manifest(
    path: str | Path | None = None,
    *,
    check_files: bool = True,
    check_hashes: bool = True,
    check_bounds: bool = True,
) -> dict[str, Any]:
    """Validate the props manifest; returns ``{ok, errors, warnings, props, bytes}``."""
    manifest_path = Path(path) if path else DEFAULT_MANIFEST
    errors: list[str] = []
    warnings: list[str] = []
    total_bytes = 0
    props: list[dict[str, Any]] = []
    try:
        data = load_props_manifest(manifest_path)
    except PropManifestError as exc:
        return {"ok": False, "errors": [str(exc)], "warnings": [], "props": 0, "bytes": 0}
    root = _prop_root(manifest_path)
    raw_props = data.get("props")
    if not isinstance(raw_props, list) or not raw_props:
        errors.append("props manifest requires a non-empty 'props' list")
        raw_props = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_props):
        if not isinstance(raw, dict):
            errors.append(f"props[{index}] must be a mapping")
            continue
        prop_id = raw.get("id")
        if not isinstance(prop_id, str) or not prop_id.strip():
            errors.append(f"props[{index}] missing id")
            continue
        label = f"props[{prop_id}]"
        if prop_id in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(prop_id)
        for key in REQUIRED_PROP_KEYS:
            if key not in raw or raw[key] in (None, "", []):
                errors.append(f"{label}: missing required key {key!r}")
        props.append(raw)
        files = raw.get("files") or []
        if not isinstance(files, list) or not files:
            errors.append(f"{label}: 'files' must be a non-empty list")
            continue
        for entry in files:
            if isinstance(entry, str):
                entry = {"path": entry}
            if not isinstance(entry, dict) or not entry.get("path"):
                errors.append(f"{label}: invalid file entry {entry!r}")
                continue
            rel = str(entry["path"])
            file_path = root / rel
            if check_files and not file_path.is_file():
                errors.append(f"{label}: file not found {rel}")
                continue
            if file_path.is_file():
                size = file_path.stat().st_size
                total_bytes += size
                if "bytes" in entry and int(entry["bytes"]) != size:
                    errors.append(f"{label}: {rel} size mismatch (manifest {entry['bytes']} != {size})")
                if check_hashes and entry.get("sha256"):
                    digest = _file_sha256(file_path)
                    if digest != str(entry["sha256"]).lower():
                        errors.append(f"{label}: {rel} sha256 mismatch")
        bounds = raw.get("bounds")
        if bounds is not None:
            if not isinstance(bounds, dict):
                errors.append(f"{label}: bounds must be a mapping")
            else:
                min_m = _as_list3(bounds.get("min_m"), (0.0, 0.0, 0.0))
                max_m = _as_list3(bounds.get("max_m"), (0.0, 0.0, 0.0))
                size_m = _as_list3(bounds.get("size_m"), (0.0, 0.0, 0.0))
                if check_bounds:
                    if any(max_m[i] < min_m[i] for i in range(3)):
                        errors.append(f"{label}: bounds max < min")
                    for i in range(3):
                        actual = max_m[i] - min_m[i]
                        if abs(actual - size_m[i]) > 0.01:
                            errors.append(f"{label}: bounds size_m[{i}]={size_m[i]} != max-min {actual:.3f}")
        placement = raw.get("placement") or {}
        if not isinstance(placement, dict):
            errors.append(f"{label}: placement must be a mapping")
        else:
            radius = placement.get("collision_radius_m")
            if radius is not None and (not isinstance(radius, (int, float)) or radius < 0):
                errors.append(f"{label}: collision_radius_m must be >= 0")
            scale = placement.get("scale", 1.0)
            if not isinstance(scale, (int, float)) or scale <= 0:
                errors.append(f"{label}: scale must be > 0")
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "props": len(props),
        "bytes": total_bytes,
    }


def _norm_tags(values: Iterable[Any] | None) -> set[str]:
    return {str(v).strip().lower() for v in (values or []) if str(v).strip()}


def select_assets(
    *,
    categories: Iterable[str] | None = None,
    tags: Iterable[str] | None = None,
    ids: Iterable[str] | None = None,
    exclude_ids: Iterable[str] | None = None,
    catalogue: Sequence[dict[str, Any]] | None = None,
    seed: int = 0,
    max_count: int | None = None,
) -> list[dict[str, Any]]:
    """Deterministically select library props matching categories/tags/ids.

    Explicit ``ids`` are returned in order (filtered to known props). Otherwise
    props matching any requested category/tag are ranked by overlap count and
    then by a stable seed-based hash so output is reproducible.
    """
    cat_list = list(catalogue) if catalogue is not None else load_asset_catalogue()
    by_id = {p["id"]: p for p in cat_list}
    excluded = _norm_tags(exclude_ids)
    if ids:
        chosen: list[dict[str, Any]] = []
        for prop_id in ids:
            pid = str(prop_id)
            if pid in by_id and pid not in excluded and by_id[pid] not in chosen:
                chosen.append(by_id[pid])
        return chosen[:max_count] if max_count is not None else chosen

    wanted_cats = _norm_tags(categories)
    wanted_tags = _norm_tags(tags)
    scored: list[tuple[int, str, dict[str, Any]]] = []
    for prop in cat_list:
        if prop["id"] in excluded:
            continue
        cat = prop.get("category", "").lower()
        prop_tags = _norm_tags(prop.get("tags"))
        score = 0
        if wanted_cats and cat in wanted_cats:
            score += 2
        score += len(wanted_tags & prop_tags)
        if not wanted_cats and not wanted_tags:
            score = 1
        if score <= 0:
            continue
        tie = hashlib.sha256(f"{seed}:{prop['id']}".encode()).hexdigest()[:8]
        scored.append((-score, tie, prop))
    scored.sort(key=lambda item: (item[0], item[1], item[2]["id"]))
    result = [item[2] for item in scored]
    return result[:max_count] if max_count is not None else result


def _footprint(prop: dict[str, Any]) -> tuple[float, float, float]:
    bounds = prop.get("bounds") or {}
    size = _as_list3(bounds.get("size_m"), (0.4, 0.4, 0.4))
    placement = prop.get("placement") or {}
    scale = float(placement.get("scale", 1.0) or 1.0)
    radius = float(placement.get("collision_radius_m", 0.0) or 0.0)
    if radius <= 0:
        radius = 0.5 * max(size[0], size[1]) * scale
    return size[0] * scale, size[1] * scale, radius


def plan_placements(
    chosen: Sequence[dict[str, Any]],
    *,
    subject_radius: float = 0.6,
    subject_center: Sequence[float] = (0.0, 0.0, 0.0),
    camera_azimuth_deg: float = 38.0,
    seed: int = 0,
    wall_y: float | None = None,
    floor_z: float = 0.0,
    explicit_placements: Sequence[dict[str, Any]] | None = None,
    platform_pairs: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Plan non-colliding placement transforms for props around a subject.

    Wall-mounted props (``placement.wall_mount``) are pinned to the back wall
    at ``wall_y`` (default ``subject_radius + 1.2``) and placed at
    ``placement.default_z``. Floor props are distributed on a ring outside the
    subject exclusion radius, away from the camera direction, and each has a
    clearance radius derived from its footprint or ``collision_radius_m``.
    Explicit placements (``{asset, location, rotation_deg, scale}``) always win
    and reserve their space. ``platform_pairs`` maps prop id -> platform prop
    id; a prop listed there is stacked on top of the platform's height.
    """
    chosen_list = []
    for prop in chosen:
        entry = dict(prop)
        entry["placement"] = dict(DEFAULT_PLACEMENT)
        entry["placement"].update(prop.get("placement") or {})
        chosen_list.append(entry)
    explicit = [dict(e) for e in (explicit_placements or []) if isinstance(e, dict) and e.get("asset")]
    by_id = {p["id"]: p for p in chosen_list}
    # Include explicit-only props (looked up by caller if available).
    used: set[str] = set()
    placements: list[dict[str, Any]] = []
    occupied: list[tuple[float, float, float]] = []

    cx, cy, _cz = (float(subject_center[0]), float(subject_center[1]), float(subject_center[2]))
    cam_az = math.radians(camera_azimuth_deg)
    cam_dir_deg = math.degrees(math.atan2(math.sin(cam_az), -math.cos(cam_az)))

    for entry in explicit:
        asset_id = str(entry["asset"])
        prop = by_id.get(asset_id) or {}
        loc = _as_list3(entry.get("location"), (cx, cy, floor_z))
        rot_deg = _as_list3(entry.get("rotation_deg"), (0.0, 0.0, 0.0))
        scale = float(entry.get("scale", (prop.get("placement") or {}).get("scale", 1.0) or 1.0))
        _, _, radius = _footprint(prop) if prop else (0.4, 0.4, 0.25)
        placements.append(
            {
                "asset": asset_id,
                "prop_id": asset_id,
                "location": [round(loc[0], 4), round(loc[1], 4), round(loc[2], 4)],
                "rotation": [math.radians(a) for a in rot_deg],
                "rotation_deg": [round(a, 3) for a in rot_deg],
                "scale": round(scale, 4),
                "wall_mount": bool((prop.get("placement") or {}).get("wall_mount", False)),
                "source": "explicit",
                "clearance_m": round(radius, 4),
            }
        )
        occupied.append((loc[0], loc[1], radius))
        used.add(asset_id)

    # Platforms first so stacked props know the height to sit on.
    def _order(prop: dict[str, Any]) -> tuple[int, str]:
        placement = prop.get("placement") or {}
        is_platform = prop["id"] in set((platform_pairs or {}).values())
        is_wall = bool(placement.get("wall_mount", False))
        return (0 if is_platform else 1 if not is_wall else 2, prop["id"])

    candidates = [p for p in chosen_list if p["id"] not in used]
    candidates.sort(key=_order)
    ring_index = 0
    platform_heights: dict[str, float] = {}
    wall_slots: dict[float, int] = {}
    default_wall = wall_y if wall_y is not None else subject_radius + 1.2

    for prop in candidates:
        placement_cfg = prop.get("placement") or {}
        pid = prop["id"]
        size = prop.get("bounds", {}).get("size_m") or [0.4, 0.4, 0.4]
        scale = float(placement_cfg.get("scale", 1.0) or 1.0)
        rot_deg = [0.0, 0.0, 0.0]
        if placement_cfg.get("wall_mount"):
            wy = float(placement_cfg.get("wall_y", default_wall))
            # Alternate left/right of the subject along the wall, deterministic by seed.
            slot = wall_slots.get(wy, 0)
            wall_slots[wy] = slot + 1
            sign = -1.0 if (slot + int(seed)) % 2 == 0 else 1.0
            offset = subject_radius + 0.55 + (slot // 2) * 0.75
            x = cx + sign * offset
            z = floor_z + float(placement_cfg.get("default_z", 0.0) or 0.0)
            loc = [x, wy, z]
        else:
            _target_y = None
            if platform_pairs and pid in platform_pairs:
                plat_id = platform_pairs[pid]
                plat_height = platform_heights.get(plat_id)
                if plat_height is not None:
                    plat_place = next((p for p in placements if p["asset"] == plat_id), None)
                    if plat_place:
                        loc = [plat_place["location"][0], plat_place["location"][1], plat_place["location"][2] + plat_height]
                    else:
                        loc = [cx, cy, floor_z]
                else:
                    loc = [cx, cy, floor_z]
            else:
                loc = _place_ring(
                    ring_index,
                    subject_radius=subject_radius,
                    subject_center=(cx, cy, floor_z),
                    camera_deg=cam_dir_deg,
                    seed=seed,
                    prop=prop,
                    occupied=occupied,
                )
                ring_index += 1
        _, _, radius = _footprint(prop)
        placements.append(
            {
                "asset": pid,
                "prop_id": pid,
                "location": [round(loc[0], 4), round(loc[1], 4), round(loc[2], 4)],
                "rotation": [math.radians(a) for a in rot_deg],
                "rotation_deg": rot_deg,
                "scale": round(scale, 4),
                "wall_mount": bool(placement_cfg.get("wall_mount", False)),
                "source": "planned",
                "clearance_m": round(radius, 4),
            }
        )
        if not placement_cfg.get("wall_mount"):
            occupied.append((loc[0], loc[1], radius))
        platform_heights[pid] = float(size[2])
    return placements


def _place_ring(
    index: int,
    *,
    subject_radius: float,
    subject_center: tuple[float, float, float],
    camera_deg: float,
    seed: int,
    prop: dict[str, Any],
    occupied: Sequence[tuple[float, float, float]],
) -> list[float]:
    """Place prop ``index`` on a ring around the subject, away from the camera."""
    _, _, radius = _footprint(prop)
    base_radius = subject_radius + radius + 0.35
    # Start beside/behind the subject and spread around the rear ~240 degrees.
    start_deg = camera_deg + 70.0 + (seed % 17)
    for ring in range(4):
        ring_radius = base_radius + ring * (0.55 + radius)
        slots = max(1, min(8, int(2.0 * math.pi * ring_radius / max(radius * 2.2, 0.4))))
        for slot in range(slots):
            angle_deg = start_deg + (slot + index * 0.37) * (300.0 / slots)
            angle_deg = angle_deg % 360.0
            rad = math.radians(angle_deg)
            x = subject_center[0] + ring_radius * math.sin(rad)
            y = subject_center[1] - ring_radius * math.cos(rad)
            if all(math.hypot(x - ox, y - oy) >= (radius + orad + 0.05) for ox, oy, orad in occupied):
                if math.hypot(x - subject_center[0], y - subject_center[1]) >= subject_radius + radius:
                    return [x, y, subject_center[2]]
    # Fallback: push straight back from the subject along -camera direction.
    rad = math.radians(camera_deg + 180.0)
    dist = base_radius + 0.4 * (index + 1)
    return [
        subject_center[0] + dist * math.sin(rad),
        subject_center[1] - dist * math.cos(rad),
        subject_center[2],
    ]


def placement_for_scene(
    scene_name: str,
    *,
    style: str | None = None,
    catalogue: Sequence[dict[str, Any]] | None = None,
    subject_radius: float = 0.6,
    camera_azimuth_deg: float = 38.0,
    seed: int = 0,
    max_props: int = 4,
    wall_y: float | None = None,
    explicit_placements: Sequence[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Convenience: select + place props suited to a canonical scene name."""
    cat_list = list(catalogue) if catalogue is not None else load_asset_catalogue()
    mapping = scene_prop_query(scene_name, style)
    chosen = select_assets(
        ids=mapping.get("ids"),
        categories=mapping.get("categories"),
        tags=mapping.get("tags"),
        catalogue=cat_list,
        seed=seed,
        max_count=mapping.get("max_props", max_props),
    )
    # Big platforms first so they reserve space; props stack on them when paired.
    platforms = [p for p in chosen if p["category"] == "furniture" and p["id"] in ("desk", "workbench", "outdoor_table", "coffee_table")]
    ordered = platforms + [p for p in chosen if p not in platforms]
    for prop in ordered:
        if prop.get("placement") is None:
            prop["placement"] = dict(DEFAULT_PLACEMENT)
    pairs: dict[str, str] = {}
    if any(p["id"] == "desk" for p in ordered) and any(p["id"] == "monitor" for p in ordered):
        pairs["monitor"] = "desk"
    if any(p["id"] == "outdoor_table" for p in ordered):
        for p in ordered:
            if p["id"] in ("filament_spool", "toolbox", "drone"):
                pairs[p["id"]] = "outdoor_table"
    return plan_placements(
        ordered,
        subject_radius=subject_radius,
        camera_azimuth_deg=camera_azimuth_deg,
        seed=seed,
        wall_y=wall_y,
        explicit_placements=explicit_placements,
        platform_pairs=pairs,
    )


SCENE_PROP_QUERIES: dict[str, dict[str, Any]] = {
    "studio_clean": {"ids": ["studio_softbox"], "max_props": 2},
    "floating": {"ids": ["studio_pedestal"], "max_props": 1},
    "build_plate": {"categories": ["workshop"], "tags": ["workshop", "toolbox"], "max_props": 2},
    "homelab_pc": {"categories": ["homelab", "office"], "tags": ["homelab", "rack", "server", "pc"], "max_props": 5},
    "server_room": {"categories": ["homelab"], "tags": ["rack", "server", "homelab"], "max_props": 5},
    "home_office": {"categories": ["office"], "tags": ["desk", "monitor", "office"], "max_props": 5},
    "office": {"categories": ["office"], "tags": ["desk", "monitor", "office"], "max_props": 5},
    "lifelike_bench": {"categories": ["workshop"], "tags": ["workbench", "workshop"], "max_props": 4},
    "garage": {"categories": ["workshop"], "tags": ["workshop", "tool", "bench"], "max_props": 5},
    "loungeroom": {"categories": ["household"], "tags": ["sofa", "lounge", "coffee"], "max_props": 4},
    "bedroom": {"categories": ["household"], "tags": ["bed", "bedroom"], "max_props": 4},
    "laundry": {"categories": ["household"], "tags": ["laundry"], "max_props": 3},
    "bathroom": {"categories": ["household"], "tags": ["bathroom"], "max_props": 3},
    "kids_bedroom": {"categories": ["household"], "tags": ["kids", "toy"], "max_props": 4},
    "play_room": {"categories": ["household"], "tags": ["kids", "toy"], "max_props": 4},
    "outdoor_backyard": {"categories": ["outdoor"], "tags": ["outdoor", "garden", "table"], "max_props": 5},
    "outdoor_seating_area": {"categories": ["outdoor"], "tags": ["outdoor", "table", "chair"], "max_props": 5},
    "outdoor_beach": {"categories": ["outdoor"], "tags": ["outdoor", "beach"], "max_props": 3},
    "outdoor_golf_course": {"categories": ["outdoor"], "tags": ["outdoor", "golf"], "max_props": 3},
    "outdoor_racetrack": {"categories": ["outdoor"], "tags": ["outdoor", "track"], "max_props": 3},
    "outdoor_pool": {"categories": ["outdoor"], "tags": ["outdoor", "pool"], "max_props": 3},
    "outdoor_garden_shed": {"categories": ["outdoor", "workshop"], "tags": ["outdoor", "shed", "tool"], "max_props": 4},
    "outdoor_driveway": {"categories": ["outdoor"], "tags": ["outdoor", "driveway", "car"], "max_props": 4},
    "engine_bay": {"categories": ["workshop"], "tags": ["workshop", "tool"], "max_props": 3},
    "car_dashboard": {"categories": ["outdoor"], "tags": ["car", "driveway"], "max_props": 2},
}


def scene_prop_query(scene_name: str, style: str | None = None) -> dict[str, Any]:
    if scene_name in SCENE_PROP_QUERIES:
        return dict(SCENE_PROP_QUERIES[scene_name])
    if style and style in SCENE_PROP_QUERIES:
        return dict(SCENE_PROP_QUERIES[style])
    style_defaults = {
        "clean": {"categories": ["studio"], "max_props": 2},
        "printer": {"categories": ["workshop"], "max_props": 2},
        "lifelike": {"categories": ["office", "homelab"], "max_props": 3},
        "household": {"categories": ["household"], "max_props": 3},
        "outdoor": {"categories": ["outdoor"], "max_props": 3},
    }
    return dict(style_defaults.get(style or "", {"categories": [], "tags": [], "max_props": 2}))


# ---------------------------------------------------------------------------
# Blender helpers (lazy bpy)
# ---------------------------------------------------------------------------


def import_prop(
    prop: dict[str, Any] | str,
    *,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation: Sequence[float] = (0.0, 0.0, 0.0),
    scale: float | Sequence[float] = 1.0,
    collection: Any | None = None,
    name: str | None = None,
) -> list[Any]:
    """Import a library prop GLB into the current Blender scene; returns objects."""
    import bpy  # noqa: F401  (lazy: keeps module importable without Blender)

    if isinstance(prop, str):
        catalog = {p["id"]: p for p in load_asset_catalogue()}
        if prop not in catalog:
            raise PropManifestError(f"unknown prop id: {prop}")
        prop = catalog[prop]
    path = prop.get("path") or prop.get("file")
    if not path or not Path(str(path)).is_file():
        raise PropManifestError(f"prop file missing: {prop.get('id')} -> {path}")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [o for o in bpy.data.objects if o not in before]
    roots = [o for o in imported if o.parent is None]
    scale_vec = (float(scale), float(scale), float(scale)) if isinstance(scale, (int, float)) else tuple(float(v) for v in scale)
    for obj in roots:
        obj.location = (float(location[0]) + obj.location.x, float(location[1]) + obj.location.y, float(location[2]) + obj.location.z)
        obj.rotation_euler = (float(rotation[0]), float(rotation[1]), float(rotation[2]))
        obj.scale = scale_vec
        if name:
            obj.name = name
        if collection is not None and obj.name not in collection.objects:
            for coll in list(obj.users_collection):
                coll.objects.unlink(obj)
            collection.objects.link(obj)
    return imported


def apply_placements(
    placements: Sequence[dict[str, Any]],
    *,
    props_root: str | Path | None = None,
    collection: Any | None = None,
    catalogue: Sequence[dict[str, Any]] | None = None,
) -> list[Any]:
    """Import every planned placement into Blender; returns imported objects."""
    root = Path(props_root) if props_root else DEFAULT_PROPS_ROOT
    catalog = {p["id"]: p for p in (catalogue or load_asset_catalogue())}
    imported: list[Any] = []
    for placement in placements:
        asset_id = str(placement.get("asset") or placement.get("prop_id") or "")
        prop = catalog.get(asset_id)
        if prop is None:
            continue
        local = dict(prop)
        local["path"] = str(root / prop["file"])
        if not Path(local["path"]).is_file():
            continue
        rot = placement.get("rotation")
        if rot is None:
            rot = [math.radians(a) for a in (placement.get("rotation_deg") or (0.0, 0.0, 0.0))]
        imported.extend(
            import_prop(
                local,
                location=placement.get("location") or (0.0, 0.0, 0.0),
                rotation=rot,
                scale=float(placement.get("scale", 1.0) or 1.0),
                collection=collection,
                name=f"Prop_{asset_id}",
            )
        )
    return imported
