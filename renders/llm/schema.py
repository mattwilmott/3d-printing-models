"""Strict schema, defaults and validation for scene briefs and blockout specs.

Pure Python (no bpy, no network) so tests, validators and the template
fallback all share one definition of a valid ``SceneBrief`` / ``BlockoutSpec``
and a valid ``SceneRecommendation``.

A *brief* is the user-authored YAML input (description, reference images,
density, toggles).  A *blockout spec* is the generated, validated scene plan
(groups of primitives, palette, camera bounds, light plan) that the Blender
blockout stage turns into graybox geometry.  A *scene recommendation* is the
LLM (or offline heuristic) answer to "which scenes and library props suit this
model, and where?".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

DENSITIES = ("Simple", "Medium", "Detailed")
DENSITY_OBJECT_RANGE = {
    "Simple": (3, 5),
    "Medium": (6, 10),
    "Detailed": (10, 20),
}
DENSITY_ALIASES = {
    "simple": "Simple",
    "low": "Simple",
    "basic": "Simple",
    "medium": "Medium",
    "med": "Medium",
    "normal": "Medium",
    "detailed": "Detailed",
    "detail": "Detailed",
    "high": "Detailed",
}

PRIMITIVES = ("box", "cylinder", "plane", "sphere", "cone", "torus")
GROUPS_MAX = 40
OBJECTS_MAX = 80
DEFAULT_GROUP_COLOURS = {
    "structure": "#8A8F98",
    "backdrop": "#B9BEC6",
    "furniture": "#9C7A54",
    "prop": "#5E7C8A",
    "subject": "#D9782D",
    "lighting": "#E8D8A0",
    "vegetation": "#6E8C4A",
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,47}$")


class SchemaError(ValueError):
    """Raised when a brief, blockout spec or recommendation is invalid."""


# ---------------------------------------------------------------------------
# Scene brief
# ---------------------------------------------------------------------------


@dataclass
class SceneBrief:
    description: str
    reference_images: list[str] = field(default_factory=list)
    density: str = "Medium"
    llm_model: str | None = None
    colour: bool = True  # true -> colours on (the YAML key is `colour`, alias `colours`)
    camera: bool = True
    lights: bool = True
    seed: int | None = None
    style: str | None = None
    subject_model: str | None = None
    subject_part: str | None = None
    angles: list[str] = field(default_factory=list)
    clips: list[dict[str, Any]] = field(default_factory=list)
    environment: str | None = None
    explicit_placements: list[dict[str, Any]] = field(default_factory=list)
    title: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "reference_images": list(self.reference_images),
            "density": self.density,
            "llm_model": self.llm_model,
            "colour": self.colour,
            "camera": self.camera,
            "lights": self.lights,
            "seed": self.seed,
            "style": self.style,
            "subject_model": self.subject_model,
            "subject_part": self.subject_part,
            "angles": list(self.angles),
            "clips": list(self.clips),
            "environment": self.environment,
            "placements": list(self.explicit_placements),
        }

    @property
    def lights_on(self) -> bool:
        return self.lights

    @property
    def colours_on(self) -> bool:
        return self.colour


def normalise_density(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return "Medium"
    key = str(value).strip().lower()
    if key in DENSITIES:
        return key
    if key in DENSITY_ALIASES:
        return DENSITY_ALIASES[key]
    raise SchemaError(f"density must be one of {', '.join(DENSITIES)} (or low/medium/high), got {value!r}")


def _as_bool(value: Any, name: str, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("true", "yes", "on", "1", "enabled"):
        return True
    if text in ("false", "no", "off", "0", "disabled"):
        return False
    raise SchemaError(f"{name} must be true or false, got {value!r}")


def validate_brief(data: dict[str, Any]) -> SceneBrief:
    """Validate a raw brief mapping (from YAML) and return a ``SceneBrief``."""
    if not isinstance(data, dict):
        raise SchemaError("brief root must be a mapping")
    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        raise SchemaError("brief requires a non-empty 'description'")

    refs_raw = data.get("reference_images")
    if refs_raw is None:
        refs: list[str] = []
    elif isinstance(refs_raw, str):
        refs = [refs_raw.strip()] if refs_raw.strip() else []
    elif isinstance(refs_raw, (list, tuple)):
        refs = []
        for item in refs_raw:
            if isinstance(item, dict):
                item = item.get("path")
            if not isinstance(item, str) or not item.strip():
                raise SchemaError(f"reference_images entries must be paths, got {item!r}")
            refs.append(item.strip())
    else:
        raise SchemaError("reference_images must be a list of paths")

    angles_raw = data.get("angles")
    if angles_raw is None:
        angles: list[str] = []
    elif isinstance(angles_raw, str):
        angles = [angles_raw.strip()] if angles_raw.strip() else []
    elif isinstance(angles_raw, (list, tuple)):
        angles = [str(a).strip() for a in angles_raw if str(a).strip()]
    else:
        raise SchemaError("angles must be a list of angle names")

    clips_raw = data.get("clips") or []
    if not isinstance(clips_raw, (list, tuple)):
        raise SchemaError("clips must be a list")
    clips: list[dict[str, Any]] = []
    for index, entry in enumerate(clips_raw):
        if isinstance(entry, str):
            entry = {"name": entry}
        if not isinstance(entry, dict):
            raise SchemaError(f"clips[{index}] must be a mapping")
        clip: dict[str, Any] = dict(entry)
        frames = clip.get("frames", clip.get("frame_count", 48))
        try:
            frames = int(frames)
        except (TypeError, ValueError) as exc:
            raise SchemaError(f"clips[{index}].frames must be an integer") from exc
        if not 1 <= frames <= 2400:
            raise SchemaError(f"clips[{index}].frames must be 1..2400, got {frames}")
        fps = clip.get("fps", 24)
        if not isinstance(fps, (int, float)) or not 1 <= float(fps) <= 120:
            raise SchemaError(f"clips[{index}].fps must be 1..120, got {fps!r}")
        clip["frames"] = frames
        clip["fps"] = int(fps) if float(fps).is_integer() else float(fps)
        clip.setdefault("name", f"clip-{index + 1}")
        clip.setdefault("motion", "turntable")
        clip.setdefault("angle", "three_quarter")
        clip.setdefault("resolution", None)
        clip.setdefault("samples", None)
        clips.append(clip)

    placements_raw = data.get("placements") or data.get("explicit_placements") or []
    if not isinstance(placements_raw, (list, tuple)):
        raise SchemaError("placements must be a list")
    placements: list[dict[str, Any]] = []
    for index, entry in enumerate(placements_raw):
        if not isinstance(entry, dict) or not entry.get("asset"):
            raise SchemaError(f"placements[{index}] must be a mapping with an 'asset' id")
        placements.append(dict(entry))

    seed = data.get("seed")
    if seed is not None:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise SchemaError(f"seed must be an integer, got {seed!r}")
        if not 0 <= seed <= 2**32 - 1:
            raise SchemaError("seed must be 0..4294967295")

    title = data.get("title")
    if title is not None and not isinstance(title, str):
        raise SchemaError("title must be a string")

    llm_model = data.get("llm_model")
    if llm_model is not None:
        if not isinstance(llm_model, str) or not llm_model.strip():
            raise SchemaError("llm_model must be a non-empty string when set")
        llm_model = llm_model.strip()

    colour = _as_bool(
        data.get("colour", data.get("colours", data.get("color"))),
        "colour",
        True,
    )
    camera = _as_bool(data.get("camera"), "camera", True)
    lights = _as_bool(data.get("lights"), "lights", True)

    style = data.get("style")
    if style is not None and (not isinstance(style, str) or not style.strip()):
        raise SchemaError("style must be a non-empty string when set")

    environment = data.get("environment")
    if environment is not None and (not isinstance(environment, str) or not environment.strip()):
        raise SchemaError("environment must be a non-empty string when set")

    return SceneBrief(
        title=title.strip() if isinstance(title, str) else None,
        description=description.strip(),
        reference_images=refs,
        density=normalise_density(data.get("density")),
        llm_model=llm_model,
        colour=colour,
        camera=camera,
        lights=lights,
        seed=seed,
        style=style.strip() if isinstance(style, str) else None,
        subject_model=str(data["subject_model"]).strip() if data.get("subject_model") else None,
        subject_part=str(data["subject_part"]).strip() if data.get("subject_part") else None,
        angles=angles,
        clips=clips,
        environment=environment.strip() if isinstance(environment, str) else None,
        explicit_placements=placements,
        raw=dict(data),
    )


# ---------------------------------------------------------------------------
# Blockout spec
# ---------------------------------------------------------------------------


@dataclass
class BlockoutObject:
    id: str
    kind: str
    size: tuple[float, float, float]
    location: tuple[float, float, float]
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    colour: str | None = None
    category: str = "prop"
    material_family: str | None = None
    asset: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "size": list(self.size),
            "location": list(self.location),
            "rotation": list(self.rotation),
            "colour": self.colour,
            "category": self.category,
            "material_family": self.material_family,
            "asset": self.asset,
        }


@dataclass
class BlockoutGroup:
    id: str
    label: str
    category: str
    colour: str
    objects: list[BlockoutObject] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "category": self.category,
            "colour": self.colour,
            "objects": [o.to_dict() for o in self.objects],
        }


@dataclass
class BlockoutSpec:
    title: str
    description: str
    density: str
    seed: int
    groups: list[BlockoutGroup] = field(default_factory=list)
    camera: dict[str, Any] = field(default_factory=dict)
    lights: list[dict[str, Any]] = field(default_factory=list)
    colour: bool = True
    camera_enabled: bool = True
    lights_enabled: bool = True
    source: str = "template"
    model: str | None = None
    style: str | None = None
    environment: str | None = None
    placements: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def object_count(self) -> int:
        return sum(len(g.objects) for g in self.groups)

    def palette(self) -> dict[str, str]:
        return {g.id: g.colour for g in self.groups}

    def bounds(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Axis-aligned bounds (min, max) over all object centres and sizes."""
        if not self.groups or self.object_count == 0:
            return ((-1.0, -1.0, 0.0), (1.0, 1.0, 2.0))
        lo = [float("inf")] * 3
        hi = [float("-inf")] * 3
        for group in self.groups:
            for obj in group.objects:
                for axis in range(3):
                    half = abs(obj.size[axis]) * 0.5
                    centre = obj.location[axis]
                    lo[axis] = min(lo[axis], centre - half)
                    hi[axis] = max(hi[axis], centre + half)
        return (tuple(lo), tuple(hi))  # type: ignore[return-value]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "title": self.title,
            "description": self.description,
            "density": self.density,
            "seed": self.seed,
            "source": self.source,
            "model": self.model,
            "style": self.style,
            "environment": self.environment,
            "colour": self.colour,
            "camera_enabled": self.camera_enabled,
            "lights_enabled": self.lights_enabled,
            "groups": [g.to_dict() for g in self.groups],
            "camera": dict(self.camera),
            "lights": [dict(light) for light in self.lights],
            "placements": [dict(p) for p in self.placements],
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlockoutSpec":
        """Rebuild a spec from :meth:`to_dict` (or blockout plan) output."""
        if not isinstance(data, dict):
            raise SchemaError("BlockoutSpec.from_dict expects a mapping")
        raw = data.get("spec") if isinstance(data.get("spec"), dict) else data
        groups_raw = raw.get("groups") or []
        groups: list[BlockoutGroup] = []
        for group_raw in groups_raw:
            if not isinstance(group_raw, dict):
                continue
            objs: list[BlockoutObject] = []
            for obj_raw in group_raw.get("objects") or []:
                if not isinstance(obj_raw, dict):
                    continue
                objs.append(
                    BlockoutObject(
                        id=str(obj_raw.get("id", "obj")),
                        kind=str(obj_raw.get("kind", "box")),
                        size=[float(v) for v in obj_raw.get("size", [1.0, 1.0, 1.0])],
                        location=[float(v) for v in obj_raw.get("location", [0.0, 0.0, 0.0])],
                        rotation=[float(v) for v in obj_raw.get("rotation", [0.0, 0.0, 0.0])],
                        colour=str(obj_raw.get("colour", "#9AA0A6")),
                        category=obj_raw.get("category"),
                        material_family=obj_raw.get("material_family"),
                        asset=obj_raw.get("asset"),
                    )
                )
            groups.append(
                BlockoutGroup(
                    id=str(group_raw.get("id", "group")),
                    label=str(group_raw.get("label", group_raw.get("id", "Group"))),
                    category=group_raw.get("category"),
                    colour=group_raw.get("colour"),
                    objects=objs,
                )
            )
        return cls(
            title=str(raw.get("title", "blockout")),
            description=str(raw.get("description", "")),
            density=str(raw.get("density", "Medium")),
            seed=int(raw.get("seed", 0)),
            groups=groups,
            camera=dict(raw.get("camera") or {}),
            lights=[dict(light) for light in (raw.get("lights") or []) if isinstance(light, dict)],
            colour=bool(raw.get("colour", True)),
            camera_enabled=bool(raw.get("camera_enabled", True)),
            lights_enabled=bool(raw.get("lights_enabled", True)),
            source=str(raw.get("source", "template")),
            model=raw.get("model"),
            style=raw.get("style"),
            environment=raw.get("environment"),
            placements=[dict(p) for p in (raw.get("placements") or []) if isinstance(p, dict)],
            notes=list(raw.get("notes") or []),
        )


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(f"{name} must be a number, got {value!r}")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise SchemaError(f"{name} must be finite, got {value!r}")
    return number


def _vec3(value: Any, name: str, *, positive: bool = False) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise SchemaError(f"{name} must be [x, y, z], got {value!r}")
    out = tuple(_finite_number(v, name) for v in value)
    if positive and any(v <= 0 for v in out):
        raise SchemaError(f"{name} must be positive, got {value!r}")
    return out  # type: ignore[return-value]


def _colour(value: Any, name: str, *, allow_none: bool = True) -> str | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or not _HEX_RE.match(value.strip()):
        raise SchemaError(f"{name} must be #RRGGBB, got {value!r}")
    return value.strip().upper()


def validate_blockout_spec(data: dict[str, Any], *, max_objects: int | None = None) -> BlockoutSpec:
    """Validate an LLM/template blockout spec and return a ``BlockoutSpec``."""
    if not isinstance(data, dict):
        raise SchemaError("blockout spec root must be a mapping")
    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        raise SchemaError("blockout spec requires 'description'")
    density = normalise_density(data.get("density"))
    seed_raw = data.get("seed", 0)
    if isinstance(seed_raw, bool) or not isinstance(seed_raw, int):
        raise SchemaError("blockout spec seed must be an integer")
    groups_raw = data.get("groups")
    if not isinstance(groups_raw, list) or not groups_raw:
        raise SchemaError("blockout spec requires a non-empty 'groups' list")
    if len(groups_raw) > GROUPS_MAX:
        raise SchemaError(f"blockout spec has too many groups ({len(groups_raw)} > {GROUPS_MAX})")

    groups: list[BlockoutGroup] = []
    seen_group_ids: set[str] = set()
    seen_obj_ids: set[str] = set()
    total_objects = 0
    for gi, g in enumerate(groups_raw):
        if not isinstance(g, dict):
            raise SchemaError(f"groups[{gi}] must be a mapping")
        gid = str(g.get("id") or g.get("name") or f"group-{gi + 1}").strip().lower()
        gid = re.sub(r"[^a-z0-9_-]+", "-", gid).strip("-") or f"group-{gi + 1}"
        if not _ID_RE.match(gid):
            raise SchemaError(f"groups[{gi}].id {gid!r} must be lowercase letters, digits, '-' or '_'")
        if gid in seen_group_ids:
            raise SchemaError(f"duplicate group id {gid!r}")
        seen_group_ids.add(gid)
        category = str(g.get("category") or "prop").strip().lower() or "prop"
        colour = _colour(g.get("colour"), f"groups[{gi}].colour", allow_none=True)
        if colour is None:
            colour = DEFAULT_GROUP_COLOURS.get(category, DEFAULT_GROUP_COLOURS["prop"])
        objects_raw = g.get("objects")
        if not isinstance(objects_raw, list) or not objects_raw:
            raise SchemaError(f"group {gid!r}: 'objects' must be a non-empty list")
        objects: list[BlockoutObject] = []
        for oi, o in enumerate(objects_raw):
            if not isinstance(o, dict):
                raise SchemaError(f"group {gid!r} objects[{oi}] must be a mapping")
            oid = str(o.get("id") or o.get("name") or f"{gid}-{oi + 1}").strip().lower()
            oid = re.sub(r"[^a-z0-9_-]+", "-", oid).strip("-") or f"{gid}-{oi + 1}"
            if not _ID_RE.match(oid):
                raise SchemaError(f"group {gid!r} objects[{oi}].id {oid!r} is invalid")
            if oid in seen_obj_ids:
                raise SchemaError(f"duplicate object id {oid!r}")
            seen_obj_ids.add(oid)
            kind = str(o.get("kind") or o.get("primitive") or "box").strip().lower()
            if kind not in PRIMITIVES:
                raise SchemaError(
                    f"object {oid!r}: kind {kind!r} must be one of {', '.join(PRIMITIVES)}"
                )
            size = _vec3(o.get("size") or o.get("scale") or [1.0, 1.0, 1.0], f"object {oid!r} size", positive=True)
            location = _vec3(o.get("location") or o.get("position") or [0.0, 0.0, 0.0], f"object {oid!r} location")
            rotation = _vec3(o.get("rotation") or [0.0, 0.0, 0.0], f"object {oid!r} rotation")
            obj_colour = _colour(o.get("colour"), f"object {oid!r} colour", allow_none=True)
            obj_category = str(o.get("category") or category).strip().lower() or category
            family = o.get("material_family")
            if family is not None and (not isinstance(family, str) or not family.strip()):
                raise SchemaError(f"object {oid!r}: material_family must be a string")
            asset = o.get("asset")
            if asset is not None and (not isinstance(asset, str) or not asset.strip()):
                raise SchemaError(f"object {oid!r}: asset must be a string id")
            objects.append(
                BlockoutObject(
                    id=oid,
                    kind=kind,
                    size=size,
                    location=location,
                    rotation=rotation,
                    colour=obj_colour,
                    category=obj_category,
                    material_family=family.strip() if isinstance(family, str) else None,
                    asset=asset.strip() if isinstance(asset, str) else None,
                )
            )
            total_objects += 1
        groups.append(
            BlockoutGroup(
                id=gid,
                label=str(g.get("label") or gid.replace("-", " ").title()),
                category=category,
                colour=colour,
                objects=objects,
            )
        )

    limit = max_objects if max_objects is not None else OBJECTS_MAX
    if total_objects > limit:
        raise SchemaError(f"blockout spec has too many objects ({total_objects} > {limit})")

    camera_raw = data.get("camera") or {}
    if not isinstance(camera_raw, dict):
        raise SchemaError("camera must be a mapping")
    camera = {
        "lens_mm": _finite_number(camera_raw.get("lens_mm", 50.0), "camera.lens_mm"),
        "azimuth_deg": _finite_number(camera_raw.get("azimuth_deg", 38.0), "camera.azimuth_deg"),
        "elevation_deg": _finite_number(camera_raw.get("elevation_deg", 24.0), "camera.elevation_deg"),
        "margin": _finite_number(camera_raw.get("margin", 1.2), "camera.margin"),
        "target": list(_vec3(camera_raw.get("target", [0.0, 0.0, 1.0]), "camera.target")),
    }
    if camera["lens_mm"] <= 0:
        raise SchemaError("camera.lens_mm must be positive")
    if camera["margin"] <= 0:
        raise SchemaError("camera.margin must be positive")

    lights_raw = data.get("lights") or []
    if not isinstance(lights_raw, list):
        raise SchemaError("lights must be a list")
    lights: list[dict[str, Any]] = []
    for li, light in enumerate(lights_raw):
        if not isinstance(light, dict):
            raise SchemaError(f"lights[{li}] must be a mapping")
        ltype = str(light.get("type") or "sun").strip().lower()
        if ltype not in ("sun", "area", "point"):
            raise SchemaError(f"lights[{li}].type must be sun|area|point, got {ltype!r}")
        entry = {
            "type": ltype,
            "name": str(light.get("name") or f"BlockoutLight{li + 1}"),
            "energy": _finite_number(light.get("energy", 3.0 if ltype == "sun" else 100.0), f"lights[{li}].energy"),
            "colour": list(_vec3(light.get("colour", [1.0, 0.96, 0.9]), f"lights[{li}].colour")),
        }
        if ltype == "sun":
            entry["elevation_deg"] = _finite_number(light.get("elevation_deg", 45.0), f"lights[{li}].elevation_deg")
            entry["azimuth_deg"] = _finite_number(light.get("azimuth_deg", 140.0), f"lights[{li}].azimuth_deg")
        else:
            entry["location"] = list(_vec3(light.get("location", [2.0, -2.0, 3.0]), f"lights[{li}].location"))
        if entry["energy"] < 0:
            raise SchemaError(f"lights[{li}].energy must be >= 0")
        lights.append(entry)

    def _bool(key: str, default: bool = True) -> bool:
        value = data.get(key, default)
        if not isinstance(value, bool):
            raise SchemaError(f"{key} must be true or false")
        return value

    placements_raw = data.get("placements") or []
    if not isinstance(placements_raw, list):
        raise SchemaError("placements must be a list")
    placements = [dict(p) for p in placements_raw if isinstance(p, dict)]

    return BlockoutSpec(
        title=str(data.get("title") or description.split(".")[0][:80]),
        description=description.strip(),
        density=density,
        seed=seed_raw,
        groups=groups,
        camera=camera,
        lights=lights,
        colour=_bool("colour", True),
        camera_enabled=_bool("camera_enabled", True),
        lights_enabled=_bool("lights_enabled", True),
        source=str(data.get("source") or "llm"),
        model=str(data["model"]) if data.get("model") else None,
        style=str(data["style"]) if data.get("style") else None,
        environment=str(data["environment"]) if data.get("environment") else None,
        placements=placements,
        notes=[str(n) for n in (data.get("notes") or [])],
    )


# ---------------------------------------------------------------------------
# Scene recommendation (LLM-driven scene/prop selection for a model)
# ---------------------------------------------------------------------------


@dataclass
class ScenePick:
    scene: str
    rationale: str
    placement: dict[str, Any] = field(default_factory=dict)
    priority: int = 1
    style: str | None = None
    angles: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene": self.scene,
            "style": self.style,
            "rationale": self.rationale,
            "priority": self.priority,
            "angles": list(self.angles),
            "assets": list(self.assets),
            "placement": dict(self.placement),
        }


@dataclass
class SceneRecommendation:
    model: str
    summary: str = ""
    scenes: list[ScenePick] = field(default_factory=list)
    source: str = "heuristic"
    model_used: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "model": self.model,
            "source": self.source,
            "model_used": self.model_used,
            "summary": self.summary,
            "scenes": [s.to_dict() for s in self.scenes],
            "notes": list(self.notes),
        }

    def scene_plan(self) -> list[dict[str, Any]]:
        """Per-model ``scene_plan`` output consumable by render_model.py."""
        plan = []
        for pick in self.scenes:
            entry = {
                "scene": pick.scene,
                "style": pick.style,
                "angles": list(pick.angles),
                "assets": list(pick.assets),
                "rationale": pick.rationale,
                "priority": pick.priority,
                "placement": dict(pick.placement),
            }
            plan.append(entry)
        return plan


def validate_recommendation(
    data: dict[str, Any],
    *,
    known_scenes: set[str] | tuple[str, ...] | list[str] | None = None,
    known_assets: set[str] | tuple[str, ...] | list[str] | None = None,
    known_angles: set[str] | tuple[str, ...] | list[str] | None = None,
    model: str | None = None,
) -> SceneRecommendation:
    """Validate an LLM/heuristic scene recommendation payload."""
    if not isinstance(data, dict):
        raise SchemaError("recommendation root must be a mapping")
    model_id = str(data.get("model") or model or "").strip()
    if not model_id:
        raise SchemaError("recommendation requires 'model'")
    scenes_raw = data.get("scenes", data.get("scene_plan"))
    if not isinstance(scenes_raw, list):
        raise SchemaError("recommendation requires a 'scenes' list")
    scenes_set = set(known_scenes) if known_scenes is not None else None
    assets_set = set(known_assets) if known_assets is not None else None
    angles_set = set(known_angles) if known_angles is not None else None

    picks: list[ScenePick] = []
    seen: set[str] = set()
    for index, entry in enumerate(scenes_raw):
        if not isinstance(entry, dict):
            raise SchemaError(f"scenes[{index}] must be a mapping")
        scene = str(entry.get("scene") or "").strip()
        if not scene:
            raise SchemaError(f"scenes[{index}].scene is required")
        if scene in seen:
            raise SchemaError(f"duplicate scene {scene!r} in recommendation")
        seen.add(scene)
        if scenes_set is not None and scene not in scenes_set:
            raise SchemaError(f"recommendation scene {scene!r} is not in the scene catalogue")
        rationale = entry.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            raise SchemaError(f"scenes[{index}] ({scene}): rationale is required")
        placement = entry.get("placement") or {}
        if not isinstance(placement, dict):
            raise SchemaError(f"scenes[{index}] ({scene}): placement must be a mapping")
        for key in ("location", "rotation_deg", "target"):
            if key in placement:
                _vec3(placement[key], f"scenes[{index}].placement.{key}")
        priority = entry.get("priority", index + 1)
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise SchemaError(f"scenes[{index}] ({scene}): priority must be an integer")
        angles_raw = entry.get("angles") or []
        if isinstance(angles_raw, str):
            angles_raw = [angles_raw]
        if not isinstance(angles_raw, list):
            raise SchemaError(f"scenes[{index}] ({scene}): angles must be a list")
        angles = [str(a).strip() for a in angles_raw if str(a).strip()]
        if angles_set is not None:
            unknown = [a for a in angles if a not in angles_set]
            if unknown:
                raise SchemaError(f"scenes[{index}] ({scene}): unknown angles {unknown}")
        assets_raw = entry.get("assets") or entry.get("objects") or []
        if isinstance(assets_raw, str):
            assets_raw = [assets_raw]
        if not isinstance(assets_raw, list):
            raise SchemaError(f"scenes[{index}] ({scene}): assets must be a list")
        assets: list[str] = []
        for item in assets_raw:
            if isinstance(item, dict):
                item = item.get("id") or item.get("asset")
            if not isinstance(item, str) or not item.strip():
                raise SchemaError(f"scenes[{index}] ({scene}): assets entries must be asset ids")
            assets.append(item.strip())
        if assets_set is not None:
            unknown = [a for a in assets if a not in assets_set]
            if unknown:
                raise SchemaError(f"scenes[{index}] ({scene}): unknown assets {unknown}")
        style = entry.get("style")
        if style is not None and (not isinstance(style, str) or not style.strip()):
            raise SchemaError(f"scenes[{index}] ({scene}): style must be a string")
        picks.append(
            ScenePick(
                scene=scene,
                style=style.strip() if isinstance(style, str) else None,
                rationale=rationale.strip(),
                priority=priority,
                angles=angles,
                assets=assets,
                placement=dict(placement),
            )
        )
    picks.sort(key=lambda p: (p.priority, p.scene))
    return SceneRecommendation(
        model=model_id,
        summary=str(data.get("summary") or ""),
        scenes=picks,
        source=str(data.get("source") or "llm"),
        model_used=str(data["model_used"]) if data.get("model_used") else None,
        notes=[str(n) for n in (data.get("notes") or [])],
    )
