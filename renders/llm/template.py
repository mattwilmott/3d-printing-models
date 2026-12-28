"""Deterministic offline fallback for blockout specs and scene recommendations.

Uses only hashlib/random keyed by the description and seed so the same brief
always produces the same plan. Output passes the exact same schema validation
as LLM output, so downstream stages never branch on the source.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from typing import Any, Iterable

from renders.llm.schema import (
    DEFAULT_GROUP_COLOURS,
    DENSITY_OBJECT_RANGE,
    BlockoutSpec,
    SceneBrief,
    ScenePick,
    SceneRecommendation,
    validate_blockout_spec,
    validate_recommendation,
)

KEYWORDS: dict[str, tuple[str, ...]] = {
    "clean": (
        "studio", "clean", "product", "hero", "seamless", "cyclorama", "backdrop",
        "softbox", "showcase", "glossy", "minimal", "gallery",
    ),
    "printer": (
        "printer", "print", "build plate", "pei", "purge", "skirt", "first layer",
        "bambu", "elegoo", "nozzle", "layers", "extruder", "filament",
    ),
    "homelab": (
        "homelab", "server", "rack", "nas", "drive", "pc", "computer", "network",
        "switch", "patch", "htpc", "drive cage", "enclosure",
    ),
    "office": (
        "office", "desk", "monitor", "keyboard", "study", "workspace", "brick",
        "power", "charger", "supply", "cable", "mug", "lamp",
    ),
    "bench": (
        "bench", "workbench", "maker", "workshop", "garage", "tool", "caliper",
        "screwdriver", "vice", "spool", "clamp",
    ),
    "vehicle": (
        "car", "4wd", "ute", "patrol", "forester", "dash", "dashboard", "engine",
        "bay", "bonnet", "windscreen", "driving", "vehicle", "tray",
    ),
    "household": (
        "living", "loungeroom", "lounge", "bathroom", "laundry", "bedroom",
        "kids", "play", "room", "kitchen", "hook", "wall", "home", "house",
        "wardrobe", "shelf",
    ),
    "outdoor": (
        "outdoor", "garden", "yard", "backyard", "deck", "patio", "beach", "pool",
        "golf", "racetrack", "shed", "driveway", "bbq", "lawn", "hills hoist",
        "eucalypt", "barbecue", "seating", "verandah", "porch",
    ),
    "christmas": ("christmas", "xmas", "festive", "santa", "tree", "summer"),
}

# A small category vocabulary used to build groups/objects.
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "backdrop": ("backdrop", "wall", "cyclorama", "screen", "curtain", "hills", "sky", "fence", "painting"),
    "furniture": ("desk", "table", "chair", "sofa", "couch", "bed", "shelf", "cabinet", "bench", "rack", "stand", "counter"),
    "prop": ("lamp", "monitor", "keyboard", "mug", "plant", "box", "bottle", "tool", "book", "cable", "spool", "prop", "clock", "basket"),
    "vegetation": ("tree", "plant", "grass", "lawn", "garden", "bush", "palm", "eucalypt", "fern", "shrub", "hedge"),
    "lighting": ("light", "lamp", "softbox", "window", "neon", "led", "chandelier", "sconce"),
    "structure": ("floor", "ceiling", "wall", "room", "roof", "door", "window", "beam", "column", "pillar", "stair", "frame"),
}

GROUP_ORDER = ("structure", "backdrop", "furniture", "prop", "vegetation", "lighting")

_COLOUR_BY_CATEGORY = DEFAULT_GROUP_COLOURS


def _seed_for(description: str, seed: int | None) -> int:
    digest = hashlib.sha256(f"{description.strip().lower()}|{seed if seed is not None else ''}".encode()).hexdigest()
    return int(digest[:8], 16)


def _detect_tags(text: str) -> set[str]:
    lowered = text.lower()
    found: set[str] = set()
    for tag, words in KEYWORDS.items():
        for word in words:
            if re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", lowered):
                found.add(tag)
                break
    return found


def _detect_categories(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for category in ("structure", "backdrop", "furniture", "prop", "vegetation", "lighting"):
        for word in CATEGORY_KEYWORDS[category]:
            if re.search(rf"(?<![a-z0-9]){re.escape(word)}s?(?![a-z0-9])", lowered):
                found.append(category)
                break
    return found


def _group_count(density: str) -> int:
    lo, hi = DENSITY_OBJECT_RANGE[density]
    return {"Simple": lo + 1, "Medium": lo + 3, "Detailed": hi - 6}[density]


def _object_count_for_density(density: str, rng: random.Random, *, group_index: int) -> int:
    if density == "Simple":
        return rng.randint(2, 4) if group_index == 0 else rng.randint(1, 2)
    if density == "Medium":
        return rng.randint(3, 5) if group_index == 0 else rng.randint(2, 4)
    return rng.randint(5, 7) if group_index == 0 else rng.randint(3, 5)


def _category_for_group(index: int, categories: list[str], rng: random.Random) -> str:
    if index == 0:
        return "structure"
    pool = categories or ["furniture", "prop", "lighting", "backdrop"]
    if index - 1 < len(pool):
        return pool[index - 1]
    weighted = ["prop", "furniture", "prop", "prop", "lighting", "vegetation", "backdrop"]
    return weighted[rng.randrange(len(weighted))]


def _object_names(category: str, count: int, rng: random.Random) -> list[str]:
    names = {
        "structure": ["floor", "back-wall", "side-wall", "ceiling", "beam", "column", "window-frame"],
        "backdrop": ["backdrop", "cyclorama", "curtain", "fence", "sky-card", "screen", "panel"],
        "furniture": ["desk", "table", "chair", "shelf", "cabinet", "bench", "rack", "stand"],
        "prop": ["crate", "lamp", "monitor", "bottle", "toolbox", "book", "cable-coil", "plant-pot"],
        "vegetation": ["tree", "bush", "grass-patch", "planter", "hedge", "fern", "shrub"],
        "lighting": ["key-light", "fill-light", "rim-light", "lamp", "window-light", "sconce"],
    }
    pool = list(names.get(category, names["prop"]))
    rng.shuffle(pool)
    out: list[str] = []
    for i in range(count):
        base = pool[i % len(pool)] if i < len(pool) else f"{pool[i % len(pool)]}-{i // len(pool) + 1}"
        out.append(base)
    return out


def _kind_for(category: str, name: str, rng: random.Random) -> tuple[str, tuple[float, float, float]]:
    if name.startswith(("floor", "back-wall", "side-wall", "backdrop", "sky-card", "grass-patch")):
        return "plane", (6.0 + rng.random() * 2.0, 6.0 + rng.random() * 2.0, 0.02)
    if name in ("tree", "bush", "shrub", "fern"):
        return "sphere", (1.2 + rng.random() * 0.8, 1.2 + rng.random() * 0.8, 1.5 + rng.random() * 1.0)
    if name in ("fence", "panel", "curtain", "screen"):
        return "box", (3.0 + rng.random() * 2.0, 0.1, 1.8 + rng.random() * 0.6)
    if name in ("cable-coil", "plant-pot", "bottle", "lamp", "sconce"):
        return "cylinder", (0.16 + rng.random() * 0.14, 0.16 + rng.random() * 0.14, 0.28 + rng.random() * 0.3)
    if name in ("rack", "shelf", "cabinet", "stand", "monitor", "desk", "table", "bench", "crate", "toolbox", "chair"):
        return "box", (0.9 + rng.random() * 1.1, 0.5 + rng.random() * 0.6, 0.5 + rng.random() * 1.2)
    if name.endswith("light") or name in ("key-light", "fill-light", "rim-light", "window-light"):
        return "plane", (0.8 + rng.random() * 0.8, 0.8 + rng.random() * 0.8, 0.08)
    if category == "structure":
        return "box", (2.5, 0.2, 2.6)
    return "box", (0.35 + rng.random() * 0.5, 0.35 + rng.random() * 0.5, 0.3 + rng.random() * 0.6)


def _ring_location(
    index: int,
    total: int,
    category: str,
    size: tuple[float, float, float],
    rng: random.Random,
    *,
    group_ordinal: int = 0,
) -> tuple[float, float, float]:
    """Place objects on rings around the subject at the origin."""
    if category == "structure" and group_ordinal == 0:
        # First structure object is the floor plane centred under the subject.
        return (0.0, 0.0, 0.01)
    if category in ("structure", "backdrop"):
        # Back/side walls sit on a wide arc behind the subject.
        radius = 2.6 + (index % 2) * 0.4
        return (
            round(radius * (1 if index % 2 == 0 else -1) * 0.85, 3),
            round(radius * (1.0 if index % 3 else 0.75), 3),
            round(max(size[2] * 0.5, 0.05), 3),
        )
    ring_radius = 1.25 + 0.22 * (index % 3) + rng.random() * 0.12
    theta = (2.0 * 3.141592653589793 * index / max(1, total)) + rng.random() * 0.2
    x = round(ring_radius * math.cos(theta) * (1.0 - 0.25 * (index % 2)), 3)
    y = round(ring_radius * math.sin(theta), 3)
    if abs(x) < 0.8 and abs(y) < 0.8:
        x = 0.95 if x >= 0 else -0.95
        if abs(y) < 0.5:
            y = 0.85
    z = round(max(size[2] * 0.5, 0.02), 3)
    return (x, y, z)


def _build_objects(
    category: str,
    group_id: str,
    count: int,
    density: str,
    rng: random.Random,
    *,
    start_index: int = 0,
    total_for_ring: int = 8,
    group_ordinal: int = 0,
) -> list[dict[str, Any]]:
    names = _object_names(category, count, rng)
    objects: list[dict[str, Any]] = []
    for i, name in enumerate(names):
        abs_index = start_index + i
        kind, size = _kind_for(category, name, rng)
        if density == "Detailed" and kind == "box" and category in ("prop", "furniture"):
            # Add a visible detail pass: slightly varied scale and rotation.
            size = (round(size[0] * (0.9 + rng.random() * 0.25), 3),
                    round(size[1] * (0.9 + rng.random() * 0.25), 3),
                    round(size[2] * (0.9 + rng.random() * 0.25), 3))
        location = _ring_location(
            abs_index, total_for_ring, category, size, rng, group_ordinal=group_ordinal
        )
        rotation = (0.0, 0.0, 0.0)
        if category not in ("structure", "backdrop") and kind in ("box", "cylinder"):
            rotation = (0.0, 0.0, round(rng.uniform(-35.0, 35.0), 2))
        colour = None
        if category == "lighting":
            colour = "#F4E3B2"
        elif category == "vegetation":
            colour = rng.choice(["#6E8C4A", "#5A7A3E", "#7E9A56"])
        elif category == "furniture":
            colour = rng.choice(["#9C7A54", "#8A6847", "#B08B62"])
        elif category == "backdrop":
            colour = rng.choice(["#B9BEC6", "#C8CBD0", "#A7B0B8"])
        elif category == "prop":
            colour = rng.choice(["#5E7C8A", "#7A8C9E", "#6C8A7C"])
        objects.append(
            {
                "id": f"{group_id}-{i + 1}",
                "kind": kind,
                "size": [round(float(v), 3) for v in size],
                "location": [round(float(v), 3) for v in location],
                "rotation": [round(float(v), 2) for v in rotation],
                "colour": colour,
                "category": category,
                "material_family": None,
            }
        )
    return objects


def template_blockout(brief: SceneBrief | dict[str, Any]) -> BlockoutSpec:
    """Build a deterministic BlockoutSpec from a brief without any network call."""
    if not isinstance(brief, SceneBrief):
        from renders.llm.schema import validate_brief

        brief = validate_brief(brief)
    seed = _seed_for(brief.description, brief.seed)
    rng = random.Random(seed)
    density = brief.density
    tags = _detect_tags(brief.description)
    categories = _detect_categories(brief.description)
    group_target = _group_count(density)

    ordered_categories: list[str] = ["structure"]
    if "clean" in tags or "homelab" not in tags and "outdoor" not in tags and "household" not in tags:
        ordered_categories.append("backdrop")
    for cat in categories:
        if cat not in ordered_categories:
            ordered_categories.append(cat)
    for cat in ("furniture", "prop", "vegetation", "lighting"):
        if len(ordered_categories) < group_target and cat not in ordered_categories:
            ordered_categories.append(cat)
    ordered_categories = ordered_categories[:group_target]

    groups: list[dict[str, Any]] = []
    occupancy = 0
    for gi, category in enumerate(ordered_categories):
        if gi == 0:
            # Subject group is always reserved for the 3D-printed model at origin.
            gid = "subject"
            groups.append(
                {
                    "id": gid,
                    "label": "Subject (model placeholder)",
                    "category": "subject",
                    "colour": _COLOUR_BY_CATEGORY["subject"],
                    "objects": [
                        {
                            "id": "subject-placeholder",
                            "kind": "box",
                            "size": [0.35, 0.35, 0.35],
                            "location": [0.0, 0.0, 0.175],
                            "rotation": [0.0, 0.0, 0.0],
                            "colour": _COLOUR_BY_CATEGORY["subject"],
                            "category": "subject",
                            "material_family": None,
                        }
                    ],
                }
            )
            continue
        gid = f"{category}-{gi}"
        base = gid
        suffix = 1
        while any(g["id"] == gid for g in groups):
            gid = f"{base}-{suffix}"
            suffix += 1
        count = _object_count_for_density(density, rng, group_index=gi)
        count = max(1, min(count, 6 if density == "Detailed" else 5))
        objs = _build_objects(
            category, gid, count, density, rng, start_index=occupancy, total_for_ring=8, group_ordinal=gi
        )
        occupancy += count
        groups.append(
            {
                "id": gid,
                "label": gid.replace("-", " ").title(),
                "category": category,
                "colour": _COLOUR_BY_CATEGORY.get(category, _COLOUR_BY_CATEGORY["prop"]),
                "objects": objs,
            }
        )
    if not groups:
        groups.append(
            {
                "id": "subject",
                "label": "Subject",
                "category": "subject",
                "colour": _COLOUR_BY_CATEGORY["subject"],
                "objects": [
                    {
                        "id": "subject-placeholder",
                        "kind": "box",
                        "size": [0.35, 0.35, 0.35],
                        "location": [0.0, 0.0, 0.175],
                        "rotation": [0.0, 0.0, 0.0],
                        "category": "subject",
                    }
                ],
            }
        )

    # Compute camera target from approximate bounds (excluding flat floor planes).
    zs = []
    ys = []
    for group in groups:
        for obj in group["objects"]:
            if obj["kind"] == "plane" and obj["location"][2] < 0.05:
                continue
            zs.append(obj["location"][2])
            ys.append(obj["location"][1])
    camera = {
        "lens_mm": 50.0 + rng.choice([0.0, 5.0, -5.0]),
        "azimuth_deg": round(35.0 + rng.uniform(-10.0, 10.0), 2),
        "elevation_deg": round(22.0 + rng.uniform(-4.0, 6.0), 2),
        "margin": 1.25,
        "target": [0.0, round(sum(ys) / len(ys), 3) if ys else 0.0, round(sum(zs) / len(zs) + 0.5, 3) if zs else 1.0],
    }
    lights = [
        {
            "type": "sun",
            "name": "BlockoutSun",
            "energy": 3.2,
            "colour": [1.0, 0.96, 0.9],
            "elevation_deg": 46.0,
            "azimuth_deg": 140.0,
        }
    ]

    raw = {
        "title": brief.title or brief.description.split(".")[0][:80],
        "description": brief.description,
        "density": density,
        "seed": seed,
        "source": "template",
        "model": brief.subject_model,
        "style": brief.style,
        "environment": brief.environment,
        "colour": brief.colour,
        "camera_enabled": brief.camera,
        "lights_enabled": brief.lights,
        "groups": groups,
        "camera": camera,
        "lights": lights,
        "placements": list(brief.explicit_placements),
        "notes": [
            f"offline template fallback (seed {seed})",
            f"detected tags: {', '.join(sorted(tags)) or 'none'}",
        ],
    }
    spec = validate_blockout_spec(raw)
    return spec


# ---------------------------------------------------------------------------
# Scene recommendation heuristic
# ---------------------------------------------------------------------------

# Model-category keywords used to score scenes.
MODEL_TAGS: dict[str, tuple[str, ...]] = {
    "nas": ("nas", "drive", "enclosure", "caddy", "cage", "5-drive", "storage"),
    "electronics": ("fan", "blower", "brick", "power", "charger", "supply", "adapter", "electronics", "psu"),
    "mount": ("hook", "mount", "bracket", "holder", "wall", "hanger", "clip", "rack", "rail"),
    "tool": ("tool", "jig", "holder", "stand", "organiser", "box", "case", "tray"),
    "decor": ("decor", "planter", "pot", "lamp", "vase", "ornament", "figurine", "sign"),
}

SCENE_TAGS: dict[str, tuple[str, ...]] = {
    "studio_clean": ("product", "hero", "all"),
    "floating": ("product", "hero", "all"),
    "build_plate": ("printer", "print", "all"),
    "printer_interior_bambulab_p2s": ("printer", "print", "bambu"),
    "printer_interior_elegoo_centauri_carbon": ("printer", "print", "elegoo"),
    "lifelike_bench": ("maker", "workshop", "tool", "electronics", "mount"),
    "homelab_pc": ("nas", "server", "drive", "enclosure", "electronics", "homelab"),
    "home_office": ("office", "desk", "electronics", "power", "brick", "mount"),
    "office": ("office", "desk", "electronics", "power"),
    "server_room": ("nas", "server", "drive", "enclosure", "homelab"),
    "engine_bay": ("vehicle", "car", "4wd", "tool", "electronics"),
    "car_dashboard_patrol": ("vehicle", "car", "4wd", "mount", "electronics"),
    "car_dashboard_forester": ("vehicle", "car", "4wd", "mount", "electronics"),
    "loungeroom": ("mount", "hook", "decor", "household"),
    "bathroom": ("mount", "hook", "household"),
    "laundry": ("mount", "hook", "household", "tool"),
    "bedroom": ("mount", "decor", "household"),
    "kids_bedroom": ("mount", "decor", "household"),
    "play_room": ("mount", "decor", "household", "tool"),
    "garage": ("mount", "hook", "tool", "maker", "workshop", "vehicle"),
    "outdoor_backyard": ("outdoor", "decor", "mount"),
    "outdoor_beach": ("outdoor", "decor"),
    "outdoor_golf_course": ("outdoor", "decor", "vehicle"),
    "outdoor_racetrack": ("outdoor", "vehicle"),
    "outdoor_pool": ("outdoor", "decor", "mount"),
    "outdoor_garden_shed": ("outdoor", "mount", "tool", "maker"),
    "outdoor_seating_area": ("outdoor", "decor", "mount"),
    "outdoor_driveway": ("outdoor", "vehicle", "mount"),
}

# Assets suggested per scene category for the heuristic.
SCENE_ASSETS: dict[str, tuple[str, ...]] = {
    "clean": ("studio_cyclorama", "studio_pedestal", "studio_softbox"),
    "printer": ("studio_pedestal",),
    "lifelike": ("server_rack", "pc_case", "desk", "monitor", "cable_tray", "plant", "shelf", "workbench"),
    "household": ("shelf", "plant", "wall_shelf"),
    "outdoor": ("outdoor_table", "outdoor_chair", "drone", "planter_box"),
}


def model_tags(model: dict[str, Any]) -> set[str]:
    text = " ".join(
        str(v)
        for v in (
            model.get("id", ""),
            model.get("name", ""),
            model.get("description", ""),
            " ".join(str(c) for c in (model.get("categories") or [])),
        )
    ).lower()
    tags = set(str(c).lower() for c in (model.get("categories") or []))
    for tag, words in MODEL_TAGS.items():
        if any(word in text for word in words):
            tags.add(tag)
    if not tags:
        tags.add("decor")
    return tags


def _scene_priority(scene: str, model: dict[str, Any], tags: set[str]) -> tuple[int, int]:
    scene_tags = set(SCENE_TAGS.get(scene, ()))
    score = len(tags & scene_tags)
    if scene in ("studio_clean", "floating"):
        score += 1  # every model deserves a clean product shot
    if scene in ("build_plate",):
        score += 1
    if scene.startswith("printer_interior"):
        printers = [str(p).lower() for p in (model.get("printers") or [])]
        if "bambu" in scene and "bambulab_p2s" not in printers:
            score -= 3
        elif "elegoo" in scene and "elegoo_centauri_carbon" not in printers:
            score -= 3
    # Avoid near-duplicate printer scenes in the top picks.
    return (-score, len(scene))


def recommend_template(
    models: Iterable[dict[str, Any]],
    *,
    known_scenes: Iterable[str] = (),
    known_assets: Iterable[str] = (),
    known_angles: Iterable[str] = (),
    model: str | None = None,
    max_scenes: int = 6,
) -> SceneRecommendation:
    """Deterministic offline compatibility heuristic for scene selection."""
    models_list = [m for m in models if not model or model == "all" or m.get("id") == model]
    if not models_list:
        raise ValueError(f"no model matches {model!r}")
    entry = models_list[0]
    model_id = str(entry.get("id") or model or "model")
    scenes_catalogue = list(known_scenes) if known_scenes else list(SCENE_TAGS.keys())
    assets_set = set(known_assets) if known_assets else set()
    angles_set = set(known_angles) if known_angles else set()
    tags = model_tags(entry)
    allowed = set(str(s) for s in (entry.get("scenes") or [])) or set(scenes_catalogue)
    candidates = [s for s in scenes_catalogue if s in allowed]
    candidates.sort(key=lambda s: _scene_priority(s, entry, tags))

    picks: list[ScenePick] = []
    chosen_styles: set[str] = set()
    for scene in candidates:
        if len(picks) >= max_scenes:
            break
        tags_for_scene = set(SCENE_TAGS.get(scene, ()))
        overlap = sorted(tags & tags_for_scene)
        style = "clean" if scene in ("studio_clean", "floating") else (
            "printer" if scene == "build_plate" or scene.startswith("printer_interior") else None
        )
        # Keep at most two scenes per style for visual variety.
        if style and list(chosen_styles).count(style) >= 2:
            continue
        if style:
            chosen_styles.add(style)
        if overlap:
            rationale = f"Matches {model_id} ({', '.join(overlap)}) and shows it in context."
        else:
            rationale = f"Provides a complementary view of {model_id} for a well-rounded gallery."
        assets = [a for a in SCENE_ASSETS.get(style or "", ()) if not assets_set or a in assets_set]
        if scene in ("homelab_pc", "server_room"):
            assets = [a for a in ("server_rack", "pc_case", "cable_tray", "monitor") if not assets_set or a in assets_set]
        elif scene.startswith("outdoor"):
            assets = [a for a in ("outdoor_table", "outdoor_chair", "drone") if not assets_set or a in assets_set]
        elif scene in ("home_office", "office"):
            assets = [a for a in ("desk", "monitor", "plant", "shelf") if not assets_set or a in assets_set]
        elif scene in ("loungeroom", "laundry", "garage", "bathroom", "bedroom", "kids_bedroom"):
            assets = [a for a in ("shelf", "plant", "wall_shelf") if not assets_set or a in assets_set]
        angles = ["hero", "three_quarter"] if scene in ("studio_clean", "floating") else ["three_quarter"]
        if angles_set:
            angles = [a for a in angles if a in angles_set] or ["three_quarter"]
        placement = {
            "location": [0.0, 0.0, 0.0],
            "rotation_deg": [0.0, 0.0, 0.0],
            "scale": 1.0,
        }
        picks.append(
            ScenePick(
                scene=scene,
                style=style,
                rationale=rationale,
                priority=len(picks) + 1,
                angles=angles,
                assets=assets,
                placement=placement,
            )
        )
    raw = {
        "model": model_id,
        "source": "heuristic",
        "model_used": None,
        "summary": f"Compatibility heuristic for {model_id} (tags: {', '.join(sorted(tags))}).",
        "scenes": [p.to_dict() for p in picks],
        "notes": ["offline heuristic fallback; set LLM_MODEL or --llm-model for LLM recommendations"],
    }
    return validate_recommendation(
        raw,
        known_scenes=scenes_catalogue if known_scenes else None,
        known_assets=assets_set if assets_set else None,
        known_angles=angles_set if angles_set else None,
        model=model_id,
    )
