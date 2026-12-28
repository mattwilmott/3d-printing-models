"""Prompt builders for scene briefs, blockout specs and scene recommendations.

Pure Python so prompt structure is unit-testable without litellm or Blender.
Prompts include the scene catalogue and asset-library catalogue so the LLM can
pick scenes and library props that actually exist in the repository.
"""

from __future__ import annotations

from typing import Any, Iterable

from renders.llm.schema import DENSITIES, DENSITY_OBJECT_RANGE, SceneBrief

BLOCKOUT_SYSTEM_PROMPT = """\
You are a 3D pre-visualisation assistant for a Blender render pipeline that \
showcases 3D-printed models. Given a scene brief, return a single JSON object \
describing a graybox blockout plan. Reply with JSON only: no prose, no code fences.

Rules:
- Output keys: title, description, density, groups, camera, lights, notes.
- groups: list of {id, label, category, colour, objects}. Categories are one of \
structure, backdrop, furniture, prop, subject, lighting, vegetation.
- Each object: {id, kind, size: [x,y,z] metres, location: [x,y,z] metres, \
rotation: [rx,ry,rz] degrees, category, colour: "#RRGGBB"}. kind is one of \
box, cylinder, plane, sphere, cone, torus. Object ids must be unique lowercase \
slugs (a-z, 0-9, '-', '_').
- Density is Simple (3-5 groups), Medium (6-10 groups) or Detailed (10-20 groups \
plus props). Stay within the density's group and object budget.
- The subject (the 3D-printed model) sits on the ground plane at the origin \
(x=0, y=0, z=0); reserve a subject group for it and place other furniture \
around it rather than on top of it. Units are metres, Z is up.
- camera: {lens_mm, azimuth_deg, elevation_deg, margin, target: [x,y,z]}.
- lights: list of {type: sun|area|point, name, energy, colour: [r,g,b]}; a sun \
takes elevation_deg and azimuth_deg, area/point take location: [x,y,z]. A single \
warm-neutral sun is fine.
- Scenes must suit Australian homes and outdoors (metric units, 240V GPOs, \
RHD vehicles, Colorbond/weatherboard, Southern Hemisphere seasons, summer \
Christmas) when the brief describes a place.
- Only reference asset ids that appear in the provided asset library catalogue \
when setting object.asset.
"""

RECOMMENDATION_SYSTEM_PROMPT = """\
You are a 3D art director choosing the best render scenes for 3D-printed models. \
Given the model inventory, printer compatibility, scene catalogue and asset \
library catalogue, pick the scenes that best showcase each model and list which \
library props to place in each scene and where. Reply with JSON only.

Rules:
- Output keys: model, summary, scenes.
- scenes: ordered list (highest priority first) of {scene, style, rationale, \
priority, angles, assets, placement}. scene must be a name from the scene \
catalogue. angles must be from: three_quarter, front, side, rear, top, detail, \
hero. assets must be ids from the asset library catalogue. placement is \
{location: [x,y,z] metres, rotation_deg: [rx,ry,rz], scale} relative to the \
subject at the origin.
- rationale is one or two sentences explaining why the model suits the scene.
- Prefer a mix: clean product shots, a printer scene when the model fits a \
printer build plate, and lifelike/household/outdoor scenes that match the \
model's purpose (e.g. NAS enclosure -> homelab_pc/server_room, wall hook -> \
garage/loungeroom/laundry, power brick -> home_office/lifelike_bench).
- Australian context (240V GPOs, RHD, metric, Colorbond, summer Christmas) \
is already built into the scene catalogue; do not invent new scenes.
"""


def _format_model_inventory(models: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for model in models:
        lines.append(f"- {model.get('id')} ({model.get('name', model.get('id'))})")
        if model.get("description"):
            lines.append(f"  description: {model['description']}")
        if model.get("material"):
            lines.append(f"  filament: {model['material']} {model.get('colour', '')}".rstrip())
        if model.get("printers"):
            lines.append(f"  printers: {', '.join(str(p) for p in model['printers'])}")
        if model.get("dimensions_mm"):
            dims = model["dimensions_mm"]
            lines.append(f"  dimensions_mm: {dims}")
        if model.get("categories"):
            lines.append(f"  categories: {', '.join(str(c) for c in model['categories'])}")
        for part in model.get("parts") or []:
            lines.append(f"  - part {part.get('id')}: {part.get('file', '')} {part.get('dimensions_mm', '')}".rstrip())
    return "\n".join(lines) or "- (no models supplied)"


def _format_scene_catalogue(scenes: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for scene in scenes:
        desc = scene.get("description", "")
        params = scene.get("params") or {}
        extra = f" params={params}" if params else ""
        lines.append(f"- {scene.get('name')} [{scene.get('style')}]: {desc}{extra}")
    return "\n".join(lines) or "- (no scenes supplied)"


def _format_asset_catalogue(assets: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for asset in assets:
        tags = ", ".join(str(t) for t in (asset.get("tags") or []))
        bounds = asset.get("bounds") or {}
        dims = bounds.get("size_m") if isinstance(bounds, dict) else bounds
        size_text = f" size_m={dims}" if dims else ""
        lines.append(
            f"- {asset.get('id')} [{asset.get('category', 'prop')}] "
            f"({tags}){size_text}: {asset.get('description', '')}".rstrip()
        )
    return "\n".join(lines) or "- (no assets supplied)"


def _format_references(reference_images: Iterable[Any]) -> str:
    lines: list[str] = []
    for index, ref in enumerate(reference_images):
        if isinstance(ref, dict):
            path = ref.get("path", "")
            desc = ref.get("description", "")
            lines.append(f"- {index + 1}. {path}" + (f" — {desc}" if desc else ""))
        else:
            lines.append(f"- {index + 1}. {ref}")
    return "\n".join(lines)


def blockout_user_prompt(
    brief: SceneBrief | dict[str, Any],
    *,
    asset_catalogue: Iterable[dict[str, Any]] = (),
    scene_catalogue: Iterable[dict[str, Any]] = (),
) -> str:
    """Build the user prompt asking for a BlockoutSpec JSON object."""
    if not isinstance(brief, SceneBrief):
        from renders.llm.schema import validate_brief

        brief = validate_brief(brief)
    lo_groups, hi_groups = DENSITY_OBJECT_RANGE[brief.density]
    parts: list[str] = [
        "Create a graybox blockout plan for the following scene brief.",
        "",
        f"Description: {brief.description}",
        f"Density: {brief.density} ({lo_groups}-{hi_groups} groups)",
        f"Colour palette enabled: {'yes' if brief.colour else 'no'}",
        f"Camera enabled: {'yes' if brief.camera else 'no'}",
        f"Lights enabled: {'yes' if brief.lights else 'no'}",
    ]
    if brief.style:
        parts.append(f"Preferred style: {brief.style}")
    if brief.environment:
        parts.append(f"Environment target: {brief.environment}")
    if brief.angles:
        parts.append(f"Planned camera angles: {', '.join(brief.angles)}")
    if brief.explicit_placements:
        parts.append("Explicit asset placements requested:")
        for p in brief.explicit_placements:
            parts.append(f"  - {p}")
    if brief.reference_images:
        parts.append("")
        parts.append("Reference images (describe-only; no image bytes attached):")
        parts.append(_format_references(brief.reference_images))
    if brief.colour:
        parts.append("")
        parts.append("Suggested group colour palette (override per category as needed):")
        parts.append(
            "structure #8A8F98, backdrop #B9BEC6, furniture #9C7A54, prop #5E7C8A, "
            "subject #D9782D, lighting #E8D8A0, vegetation #6E8C4A"
        )
    scenes = list(scene_catalogue)
    if scenes:
        parts.append("")
        parts.append("Scene catalogue (for context; use a matching style):")
        parts.append(_format_scene_catalogue(scenes))
    assets = list(asset_catalogue)
    if assets:
        parts.append("")
        parts.append("Asset library catalogue (valid object.asset ids):")
        parts.append(_format_asset_catalogue(assets))
    parts.append("")
    parts.append(f"Return a BlockoutSpec JSON object for density {brief.density}. JSON only.")
    return "\n".join(parts)


def recommendation_user_prompt(
    models: Iterable[dict[str, Any]],
    *,
    scenes: Iterable[dict[str, Any]],
    assets: Iterable[dict[str, Any]] = (),
    model: str | None = None,
) -> str:
    """Build the user prompt asking which scenes and props suit a model."""
    parts = ["Recommend render scenes and library props for the following model(s).", ""]
    if model:
        parts.append(f"Target model: {model}")
    parts.append("Model inventory:")
    parts.append(_format_model_inventory(models))
    parts.append("")
    parts.append("Scene catalogue (choose scene names only from this list):")
    parts.append(_format_scene_catalogue(scenes))
    parts.append("")
    parts.append("Asset library catalogue (choose assets only from this list):")
    parts.append(_format_asset_catalogue(assets))
    parts.append("")
    parts.append(
        "Return a recommendation JSON object with keys model, summary, scenes. "
        "Include 2-6 scenes ordered by priority, each with scene, style, rationale, "
        "priority, angles, assets and a placement hint. JSON only."
    )
    return "\n".join(parts)


def split_response(text: str) -> tuple[str | None, str]:
    """Split a provider response into (system_prompt, user_prompt) when possible."""
    if isinstance(text, str):
        return None, text
    return None, str(text)


__all__ = [
    "BLOCKOUT_SYSTEM_PROMPT",
    "DENSITIES",
    "RECOMMENDATION_SYSTEM_PROMPT",
    "blockout_user_prompt",
    "recommendation_user_prompt",
    "split_response",
]
