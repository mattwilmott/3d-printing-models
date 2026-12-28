"""Brief YAML -> validated BlockoutSpec and model -> scene recommendations.

Pure Python (no bpy) so it runs under system Python, in tests and in CLI.
Offline by default: when no ``llm_model`` / ``LLM_MODEL`` is configured (or
when litellm is unavailable) it falls back to the deterministic template /
compatibility heuristic. Both paths validate against the same schema.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable

import yaml

from renders.llm import client, prompt, template
from renders.llm.schema import (
    BlockoutSpec,
    SceneBrief,
    SceneRecommendation,
    SchemaError,
    validate_blockout_spec,
    validate_brief,
    validate_recommendation,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_brief(path: str | Path | None = None, *, brief_text: str | None = None) -> SceneBrief:
    """Load and validate a brief YAML file (or inline YAML text)."""
    if brief_text is None:
        if path is None:
            raise SchemaError("a brief path or brief YAML text is required")
        p = Path(path)
        if not p.is_file():
            raise SchemaError(f"brief not found: {p}")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise SchemaError(f"brief YAML error in {p}: {exc}") from exc
    else:
        try:
            data = yaml.safe_load(brief_text)
        except yaml.YAMLError as exc:
            raise SchemaError(f"brief YAML error: {exc}") from exc
    return validate_brief(data)


def scene_catalogue() -> list[dict[str, Any]]:
    from renders.scenes.registry import SCENES

    return [
        {
            "name": spec.name,
            "style": spec.style,
            "description": spec.description,
            "params": dict(spec.params),
        }
        for spec in SCENES.values()
    ]


def asset_catalogue() -> list[dict[str, Any]]:
    """Best-effort props manifest catalogue; empty when the stage has no props yet."""
    try:
        from renders.stage import placement

        return placement.load_asset_catalogue()
    except Exception:
        return []


def _completion_fn_override(completion_fn: Callable[..., str] | None):
    return completion_fn


def generate_blockout(
    brief: SceneBrief | dict[str, Any] | str | Path,
    *,
    llm_model: str | None = None,
    density: str | None = None,
    use_llm: bool | None = None,
    completion_fn: Callable[..., str] | None = None,
    env_file: str | Path | None = None,
    max_retries: int = 2,
    assets: Iterable[dict[str, Any]] | None = None,
    scenes: Iterable[dict[str, Any]] | None = None,
    config: dict[str, Any] | None = None,
) -> BlockoutSpec:
    """Generate a validated BlockoutSpec from a brief.

    ``use_llm`` defaults to True only when a model is configured (argument,
    LLM_MODEL env or .env) and litellm is importable; otherwise the template
    fallback is used silently. Explicit ``use_llm=True`` raises LLMConfigError
    if no model is configured.
    """
    if isinstance(brief, Path):
        brief = load_brief(brief)
    elif isinstance(brief, str):
        candidate = Path(brief)
        if brief.lstrip().startswith(("description:", "{")) or "\n" in brief:
            brief = load_brief(brief_text=brief)
        elif candidate.suffix.lower() in (".yaml", ".yml", ".json") or (len(brief) < 260 and candidate.is_file()):
            brief = load_brief(candidate)
        else:
            brief = validate_brief({"description": brief})
    elif isinstance(brief, dict):
        brief = validate_brief(brief)
    if density is not None:
        from dataclasses import replace

        from renders.llm.schema import normalise_density

        brief = replace(brief, density=normalise_density(density))

    explicit_model = bool(llm_model)
    if config is not None:
        llm_cfg = (config.get("pipeline") or {}).get("llm") or {}
        if use_llm is None:
            if llm_cfg.get("enabled") is False:
                use_llm = False
            elif llm_cfg.get("enabled") is True:
                use_llm = True
        if not llm_model and llm_cfg.get("model"):
            llm_model = str(llm_cfg["model"])
        if "max_retries" in llm_cfg and llm_cfg["max_retries"] is not None:
            max_retries = int(llm_cfg["max_retries"])
    # Passing an explicit model id (CLI --llm-model or argument) opts in to the
    # LLM even when pipeline.llm.enabled is false, and fails loudly if unkeyed.
    if use_llm is None and explicit_model:
        use_llm = True

    model_override = llm_model or brief.llm_model
    settings = client.resolve_settings(model=model_override, env_file=env_file)
    configured = bool(settings.model and settings.api_key) or completion_fn is not None
    if use_llm is False:
        configured = False
    elif use_llm is True and not configured:
        raise client.LLMConfigError(
            "LLM generation requested but no model/API key is configured. Set LLM_MODEL and "
            "LLM_API_KEY (or a provider key) in the environment or repo-root .env; see .env.example."
        )

    if not configured:
        return template.template_blockout(brief)

    assets_list = list(assets) if assets is not None else asset_catalogue()
    scenes_list = list(scenes) if scenes is not None else scene_catalogue()
    user_prompt = prompt.blockout_user_prompt(brief, asset_catalogue=assets_list, scene_catalogue=scenes_list)

    def _validate(payload: Any) -> BlockoutSpec:
        if isinstance(payload, dict):
            payload = dict(payload)
            payload.setdefault("description", brief.description)
            payload.setdefault("density", brief.density)
            payload.setdefault("source", "llm")
            payload.setdefault("model", brief.subject_model)
            payload.setdefault("style", brief.style)
            payload.setdefault("environment", brief.environment)
            payload.setdefault("colour", brief.colour)
            payload.setdefault("camera_enabled", brief.camera)
            payload.setdefault("lights_enabled", brief.lights)
            if payload.get("groups"):
                known_assets = {a["id"] for a in assets_list if isinstance(a, dict) and a.get("id")}
                if known_assets:
                    for group in payload["groups"]:
                        for obj in group.get("objects") or []:
                            asset = obj.get("asset") if isinstance(obj, dict) else None
                            if asset and asset not in known_assets:
                                obj["asset"] = None
        return validate_blockout_spec(payload)

    try:
        spec, used_settings, _used_model = client.complete_json(
            prompt.BLOCKOUT_SYSTEM_PROMPT,
            user_prompt,
            validator=_validate,
            model=settings.model,
            api_key=settings.api_key,
            base_url=settings.base_url,
            env_file=env_file,
            max_retries=max_retries,
            completion_fn=completion_fn,
            settings=settings,
        )
        # Incorporate brief toggles regardless of what the model returned.
        spec.colour = brief.colour
        spec.camera_enabled = brief.camera
        spec.lights_enabled = brief.lights
        spec.source = "llm"
        spec.model = brief.subject_model
        spec.style = brief.style
        spec.environment = brief.environment
        spec.notes.append(f"generated by {used_settings.model}")
        return spec
    except client.LLMConfigError:
        if use_llm:
            raise
        return _fallback_blockout(brief, "LLM unavailable; used template fallback")
    except client.LLMResponseError as exc:
        if use_llm:
            raise
        fallback = template.template_blockout(brief)
        fallback.notes.append(f"LLM response invalid ({exc}); used template fallback")
        return fallback


def _fallback_blockout(brief: SceneBrief, note: str) -> BlockoutSpec:
    spec = template.template_blockout(brief)
    spec.environment = brief.environment
    spec.notes.append(note)
    return spec


def recommend_scenes(
    model: str = "all",
    *,
    manifest: Any | None = None,
    manifest_path: str | Path | None = None,
    llm_model: str | None = None,
    use_llm: bool | None = None,
    completion_fn: Callable[..., str] | None = None,
    env_file: str | Path | None = None,
    max_retries: int = 2,
    scenes: Iterable[dict[str, Any]] | None = None,
    assets: Iterable[dict[str, Any]] | None = None,
    config: dict[str, Any] | None = None,
) -> list[SceneRecommendation]:
    """Recommend scenes/assets for one model or every model in the manifest."""
    from renders.scripts.manifest import load_manifest

    if manifest is None:
        path = Path(manifest_path) if manifest_path else REPO_ROOT / "renders" / "config.yaml"
        manifest = load_manifest(path, repo_root=REPO_ROOT)
    explicit_model = bool(llm_model)
    if config is not None:
        llm_cfg = (config.get("pipeline") or {}).get("llm") or {}
        if use_llm is None:
            if llm_cfg.get("enabled") is False:
                use_llm = False
            elif llm_cfg.get("enabled") is True:
                use_llm = True
        if not llm_model and llm_cfg.get("model"):
            llm_model = str(llm_cfg["model"])
        if "max_retries" in llm_cfg and llm_cfg["max_retries"] is not None:
            max_retries = int(llm_cfg["max_retries"])
    if use_llm is None and explicit_model:
        use_llm = True
    models = manifest.models
    if model != "all":
        try:
            selected = [manifest.model(model)]
        except KeyError as exc:
            raise SchemaError(str(exc)) from exc
    else:
        selected = list(models)

    scenes_list = list(scenes) if scenes is not None else scene_catalogue()
    assets_list = list(assets) if assets is not None else asset_catalogue()
    known_scenes = [s["name"] for s in scenes_list]
    known_assets = [a["id"] for a in assets_list if isinstance(a, dict) and a.get("id")]
    known_angles = sorted({a for m in models for a in m.angles} | {"hero", "three_quarter", "front", "side", "rear", "top", "detail"})

    results: list[SceneRecommendation] = []
    for entry in selected:
        inventory = _model_inventory(entry, manifest)
        settings = client.resolve_settings(model=llm_model, env_file=env_file)
        configured = bool(settings.model and settings.api_key) or completion_fn is not None
        if use_llm is False:
            configured = False
        if not configured:
            rec = template.recommend_template(
                [inventory],
                known_scenes=known_scenes,
                known_assets=known_assets,
                known_angles=known_angles,
                model=entry.id,
            )
            results.append(rec)
            continue
        user_prompt = prompt.recommendation_user_prompt(
            [inventory], scenes=scenes_list, assets=assets_list, model=entry.id
        )

        def _validate(payload: Any, _inventory=inventory, _entry=entry) -> SceneRecommendation:
            if isinstance(payload, dict):
                payload = dict(payload)
                payload.setdefault("model", _entry.id)
                payload.setdefault("source", "llm")
                scenes_raw = payload.get("scenes")
                if isinstance(scenes_raw, list):
                    known = set(known_assets)
                    for item in scenes_raw:
                        if not isinstance(item, dict):
                            continue
                        if isinstance(item.get("assets"), list):
                            item["assets"] = [a for a in item["assets"] if isinstance(a, str) and a in known]
            return validate_recommendation(
                payload,
                known_scenes=known_scenes,
                known_assets=known_assets,
                known_angles=known_angles,
                model=_entry.id,
            )

        try:
            rec, used_settings, used_model = client.complete_json(
                prompt.RECOMMENDATION_SYSTEM_PROMPT,
                user_prompt,
                validator=_validate,
                model=settings.model,
                api_key=settings.api_key,
                base_url=settings.base_url,
                env_file=env_file,
                max_retries=max_retries,
                completion_fn=completion_fn,
                settings=settings,
            )
            rec.source = "llm"
            rec.model_used = used_model
            results.append(rec)
        except client.LLMConfigError:
            if use_llm:
                raise
            results.append(
                template.recommend_template(
                    [inventory],
                    known_scenes=known_scenes,
                    known_assets=known_assets,
                    known_angles=known_angles,
                    model=entry.id,
                )
            )
        except client.LLMResponseError as exc:
            if use_llm:
                raise
            fallback = template.recommend_template(
                [inventory],
                known_scenes=known_scenes,
                known_assets=known_assets,
                known_angles=known_angles,
                model=entry.id,
            )
            fallback.notes.append(f"LLM response invalid ({exc}); used heuristic fallback")
            results.append(fallback)
    return results


def _model_inventory(entry: Any, manifest: Any) -> dict[str, Any]:
    """Build the model inventory sent to the LLM (parts, dimensions, printers)."""
    from renders.scripts.stl import parse_stl

    parts: list[dict[str, Any]] = []
    primary_dims: list[float] | None = None
    for part in entry.parts:
        info: dict[str, Any] = {"id": part.id, "name": part.name, "file": part.file, "primary": bool(part.primary)}
        try:
            path = entry.resolve_path(part, manifest.models_root)
            if path.is_file():
                stats = parse_stl(path)
                dims = [round(v * 1000.0, 1) for v in stats.size]
                info["dimensions_mm"] = dims
                if part.primary:
                    primary_dims = dims
        except Exception:
            pass
        parts.append(info)
    if primary_dims is None and parts:
        primary_dims = parts[0].get("dimensions_mm")
    return {
        "id": entry.id,
        "name": entry.name,
        "description": entry.description,
        "material": entry.material,
        "colour": entry.colour,
        "printers": list(entry.printers),
        "scenes": list(entry.scenes),
        "parts": parts,
        "dimensions_mm": primary_dims,
    }


def write_recommendations(
    recommendations: Iterable[SceneRecommendation],
    output: str | Path,
    *,
    per_model_dir: str | Path | None = None,
) -> Path:
    """Write recommendations JSON (single model -> object, all -> mapping)."""
    import json

    recs = list(recommendations)
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    if len(recs) == 1:
        payload: Any = recs[0].to_dict()
    else:
        payload = {
            "schema_version": 1,
            "models": {r.model: r.to_dict() for r in recs},
            "scene_plans": {r.model: r.scene_plan() for r in recs},
        }
    if path.suffix in (".yaml", ".yml"):
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if per_model_dir:
        out_dir = Path(per_model_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for rec in recs:
            target = out_dir / f"{rec.model}.scene_plan.json"
            target.write_text(json.dumps(rec.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path


def load_scene_plan(path: str | Path, model: str | None = None) -> list[dict[str, Any]]:
    """Load a scene_plan (JSON or YAML) produced by ``write_recommendations``."""
    import json

    p = Path(path)
    text = p.read_text(encoding="utf-8")
    data = json.loads(text) if p.suffix == ".json" or text.lstrip().startswith(("{", "[")) else yaml.safe_load(text)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "scenes" in data and isinstance(data["scenes"], list):
            return [
                {
                    "scene": s.get("scene"),
                    "style": s.get("style"),
                    "angles": s.get("angles") or [],
                    "rationale": s.get("rationale", ""),
                    "assets": s.get("assets") or [],
                    "placement": s.get("placement") or {},
                }
                for s in data["scenes"]
            ]
        if "scene_plans" in data and isinstance(data["scene_plans"], dict):
            if model and model in data["scene_plans"]:
                return list(data["scene_plans"][model])
            if model and model in (data.get("models") or {}):
                return load_scene_plan_from_rec(data["models"][model])
            if len(data["scene_plans"]) == 1:
                return list(next(iter(data["scene_plans"].values())))
        if model and model in (data.get("models") or {}):
            return load_scene_plan_from_rec(data["models"][model])
    raise SchemaError(f"could not read a scene plan from {p}")


def load_scene_plan_from_rec(rec: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "scene": s.get("scene"),
            "style": s.get("style"),
            "angles": s.get("angles") or [],
            "rationale": s.get("rationale", ""),
            "assets": s.get("assets") or [],
            "placement": s.get("placement") or {},
        }
        for s in rec.get("scenes", [])
    ]


__all__ = [
    "asset_catalogue",
    "generate_blockout",
    "load_brief",
    "load_scene_plan",
    "recommend_scenes",
    "scene_catalogue",
    "write_recommendations",
]
