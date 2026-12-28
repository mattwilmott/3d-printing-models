#!/usr/bin/env python3
"""Local film production stages (no Scenario API, no network).

Subcommands (run in order for a project; out-of-order calls fail with a clear
error):

    prepare-shot -> build-shot -> build-timeline -> render-capture ->
    upload-capture -> prepare-composition -> request-price -> generate ->
    prepare-review -> build-review-scene -> export-video -> render-video ->
    export-case-study -> save-case-study

Stages that need Blender (``build-shot``, ``build-timeline``,
``render-capture``, ``generate``, ``build-review-scene``, ``render-video``) are
run under ``blender -b --factory-startup -P renders/scripts/film.py -- ...``.
Pure-Python subcommands may also be invoked directly with ``python3``.

Outputs live under ``renders/out/film/<project>/`` and the local capture
library under ``renders/out/film/captures/``. Nothing is uploaded or purchased:
``request-price`` returns a local estimate with ``spend: 0``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_CONFIG = REPO_ROOT / "renders" / "config.yaml"
DEFAULT_OUT = REPO_ROOT / "renders" / "out"

SUBCOMMANDS = (
    "prepare-shot",
    "build-shot",
    "build-timeline",
    "render-capture",
    "upload-capture",
    "prepare-composition",
    "request-price",
    "generate",
    "prepare-review",
    "build-review-scene",
    "export-video",
    "render-video",
    "export-case-study",
    "save-case-study",
)


def _raw_args(argv: list[str] | None = None) -> list[str]:
    argv = sys.argv if argv is None else argv
    if "--" in argv:
        return argv[argv.index("--") + 1 :]
    return argv[1:]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="film.py", description=__doc__.split("\n\n")[0])
    p.add_argument("subcommand", choices=SUBCOMMANDS, help="Film stage to run")
    p.add_argument("--project", default=None, help="Film project id (default: config film.project or 'demo')")
    p.add_argument("--shot", default=None, help="Shot id (default: all shots for project stages, first shot for shot stages)")
    p.add_argument("--shots", default=None, help="Comma-separated shot ids to include in project stages")
    p.add_argument("--film", "--shots-file", dest="film_file", default=None, help="Path to film/shot YAML (overrides config)")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="Output root (default renders/out)")
    p.add_argument("--manifest", default=str(DEFAULT_CONFIG), help="Renders config.yaml path")
    p.add_argument("--filament", default=None, help=argparse.SUPPRESS)
    p.add_argument("--llm-model", default=None, help="Override LLM model for shot brief generation")
    p.add_argument("--offline", action="store_true", help="Force template generation (never call an LLM)")
    p.add_argument("--env-file", default=None, help="Path to .env for LLM credentials")
    p.add_argument("--tier", choices=["preview", "final"], default=None)
    p.add_argument("--frames", type=int, default=None, help="Override frames for capture/generate")
    p.add_argument("--fps", type=float, default=None)
    p.add_argument("--resolution", default=None, help="Override WxH for capture/generate")
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--previs", action="store_true", help="Generate a low-tier previs master instead of final")
    p.add_argument("--name", default=None, help="Override output clip/capture filename")
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--json", action="store_true", help="Emit JSON result to stdout")
    return p


def _load_config(manifest_path: str) -> dict[str, Any]:
    from renders.scripts.manifest import load_manifest

    manifest = load_manifest(manifest_path)
    return manifest.raw or {}


def _project_id(args: argparse.Namespace, config: dict[str, Any]) -> str:
    if args.project:
        return str(args.project)
    film_cfg = config.get("film") or {}
    return str(film_cfg.get("project") or "demo")


def _film_yaml_path(args: argparse.Namespace, config: dict[str, Any], project_id: str) -> Path | None:
    if args.film_file:
        return Path(args.film_file)
    film_cfg = config.get("film") or {}
    projects = film_cfg.get("projects") or {}
    entry = projects.get(project_id) or {}
    shots_file = entry.get("shots_file")
    if shots_file:
        p = Path(shots_file)
        return p if p.is_absolute() else REPO_ROOT / p
    return None


def _load_project(args: argparse.Namespace, config: dict[str, Any]) -> Any:
    from renders.film.project import load_film_yaml, validate_film_yaml

    project_id = _project_id(args, config)
    yaml_path = _film_yaml_path(args, config, project_id)
    if yaml_path is not None and yaml_path.is_file():
        project = load_film_yaml(yaml_path, project_id=project_id)
    else:
        film_cfg = config.get("film") or {}
        projects = film_cfg.get("projects") or {}
        entry = projects.get(project_id)
        if not entry:
            raise SystemExit(f"error: no film YAML found for project {project_id!r} (pass --film)")
        shots = entry.get("shots") or [
            {"id": "shot1", "description": entry.get("description") or entry.get("title") or project_id, "frames": int(entry.get("frames", 24))}
        ]
        defaults = film_cfg.get("defaults") or {}
        data = {
            "project": project_id,
            "title": entry.get("title", project_id),
            "fps": entry.get("fps", defaults.get("fps", 24)),
            "resolution": entry.get("resolution", defaults.get("resolution", [1280, 720])),
            "samples": entry.get("samples", defaults.get("samples", 16)),
            "tier": entry.get("tier", defaults.get("tier", "preview")),
            "shots": shots,
        }
        project = validate_film_yaml(data, project_id=project_id)
        project.source_path = None
    # CLI overrides applied to shots (in memory only).
    for shot in project.shots:
        if args.tier:
            shot.tier = args.tier
        if args.frames is not None:
            shot.frames = int(args.frames)
        if args.fps is not None:
            shot.fps = float(args.fps)
        if args.samples is not None:
            shot.samples = int(args.samples)
        if args.resolution:
            from renders.scripts.camera import parse_resolution

            shot.resolution = list(parse_resolution(args.resolution))
    return project


def _select_shots(project: Any, args: argparse.Namespace) -> list[Any]:
    if args.shot:
        return [project.shot(args.shot)]
    if args.shots:
        ids = [t.strip() for t in str(args.shots).split(",") if t.strip()]
        return [project.shot(i) for i in ids]
    return list(project.shots)


def _paths(args: argparse.Namespace, project_id: str) -> Any:
    from renders.film.state import FilmPaths

    return FilmPaths.for_project(args.out, project_id)


def _require_bpy(command: str) -> None:
    try:
        import bpy  # noqa: F401
    except Exception:
        raise SystemExit(
            f"error: '{command}' needs Blender; run with: blender -b --factory-startup -P renders/scripts/film.py -- {command} ..."
        )


def _ensure_ocio(argv: list[str] | None) -> None:
    from renders.scripts import render_model as rm

    rm._ensure_ocio(_raw_args(argv))


def _git_commit() -> str:
    from renders.scripts import render_model as rm

    try:
        return rm._git_commit()
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Stage implementations
# ---------------------------------------------------------------------------


def cmd_prepare_shot(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand
    from renders.llm.generate import generate_blockout, load_brief

    require_subcommand(state, "prepare-shot")
    shots = _select_shots(project, args)
    prepared: list[dict[str, Any]] = []
    for shot in shots:
        yaml_brief: dict[str, Any] = {}
        if shot.brief:
            brief_path = Path(shot.brief)
            if not brief_path.is_absolute():
                brief_path = REPO_ROOT / brief_path
            if brief_path.is_file():
                yaml_brief = dict(load_brief(brief_path).to_dict())
            else:
                yaml_brief = {"description": shot.description or shot.id}
        else:
            yaml_brief = {"description": shot.description or shot.title or shot.id}
        if shot.density:
            yaml_brief["density"] = shot.density
        if "seed" not in yaml_brief:
            yaml_brief["seed"] = int(shot.seed)
        # Scene/model hints: feed the shot description with scene metadata.
        description = str(yaml_brief.get("description") or shot.description or shot.title or shot.id)
        if shot.scene:
            description = f"{description} (scene: {shot.scene})"
        yaml_brief["description"] = description
        spec = generate_blockout(
            yaml_brief,
            llm_model=args.llm_model,
            density=shot.density,
            use_llm=False if args.offline else (True if args.llm_model else None),
            env_file=args.env_file,
            config=config,
        )
        if shot.model:
            spec.model = shot.model
        if shot.style:
            spec.style = shot.style
        payload = {
            "schema_version": 1,
            "shot": shot.to_dict(),
            "project_id": project.project_id,
            "spec": spec.to_dict(),
            "source": spec.source,
            "prepared_at": _now(),
        }
        dest = paths.shot_json(shot.id)
        _write_json(dest, payload)
        mark_stage(paths, state, "shot_prepared", subcommand="prepare-shot", shot_id=shot.id, details={"shot_json": dest.name, "objects": spec.object_count, "groups": len(spec.groups)})
        prepared.append({"shot": shot.id, "shot_json": str(dest), "objects": spec.object_count, "groups": len(spec.groups), "source": spec.source})
    result = {"stage": "shot_prepared", "project": project.project_id, "prepared": prepared}
    if args.shot and prepared:
        result["shot"] = args.shot
    return result


def cmd_build_shot(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import require_subcommand

    require_subcommand(state, "build-shot")
    from renders.film import pipeline as fp
    from renders.film.state import mark_stage

    shots = _select_shots(project, args)
    built: list[dict[str, Any]] = []
    for shot in shots:
        spec_path = paths.shot_json(shot.id)
        if not spec_path.is_file():
            raise SystemExit(f"error: shot {shot.id!r} not prepared (missing {spec_path}); run prepare-shot first")
        blend_path = paths.shot_blend(shot.id)
        info = fp.build_shot_blend(spec_path, blend_path)
        mark_stage(paths, state, "shot_built", subcommand="build-shot", shot_id=shot.id, details={"blend": blend_path.name, "objects": info.get("objects", 0)})
        built.append({"shot": shot.id, "blend": str(blend_path), "objects": info.get("objects", 0), "groups": info.get("groups", 0)})
    return {"stage": "shot_built", "project": project.project_id, "shots": built}


def cmd_build_timeline(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import require_subcommand

    require_subcommand(state, "build-timeline")
    from renders.film import pipeline as fp
    from renders.film.state import mark_stage

    shots = _select_shots(project, args)
    items: list[dict[str, Any]] = []
    for shot in shots:
        blend_path = paths.shot_blend(shot.id)
        if not blend_path.is_file():
            raise SystemExit(f"error: shot {shot.id!r} not built (missing {blend_path}); run build-shot first")
        items.append({"kind": "scene", "blend_path": str(blend_path), "scene_name": "Scene", "label": shot.id, "duration_frames": int(shot.frames)})
    info = fp.build_sequence_blend(items, paths.timeline_blend, fps=project.fps, resolution=tuple(project.resolution), title=project.title or project.project_id)
    timeline_payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "title": project.title,
        "fps": project.fps,
        "resolution": project.resolution,
        "frame_start": info["frame_start"],
        "frame_end": info["frame_end"],
        "total_frames": info["total_frames"],
        "strips": info["strips"],
        "shots": [s.to_dict() for s in shots],
        "blend": paths.timeline_blend.name,
        "built_at": _now(),
    }
    _write_json(paths.timeline_json, timeline_payload)
    mark_stage(paths, state, "timeline_built", subcommand="build-timeline", details={"timeline": paths.timeline_json.name, "frames": info["total_frames"], "shots": [s.id for s in shots]})
    return {"stage": "timeline_built", "project": project.project_id, "timeline": str(paths.timeline_json), "blend": str(paths.timeline_blend), "total_frames": info["total_frames"], "strips": info["strips"]}


def cmd_render_capture(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "render-capture")
    from renders.film import pipeline as fp
    from renders.scripts.manifest import load_manifest
    from renders.stage import clips as clips_mod
    from renders.stage.clip_render import render_clip
    from renders.stage.clips import ClipSpec

    manifest = load_manifest(args.manifest)
    shots = _select_shots(project, args)
    captured: list[dict[str, Any]] = []
    for shot in shots:
        shot_out = paths.captures_dir / shot.id
        shot_out.mkdir(parents=True, exist_ok=True)
        clip_name = args.name or f"{shot.id}-{shot.frames}f-{int(round(shot.fps))}fps.mp4"
        movie_path = shot_out / clip_name
        if args.skip_existing and movie_path.is_file() and movie_path.stat().st_size > 0:
            probe = clips_mod.probe_video(movie_path)
            mark_stage(paths, state, "capture_rendered", subcommand="render-capture", shot_id=shot.id, details={"movie": movie_path.name, "frames": shot.frames, "skipped": True})
            captured.append({"shot": shot.id, "movie": str(movie_path), "frames": shot.frames, "fps": shot.fps, "skipped": True, "video": probe})
            continue
        if shot.model and shot.scene:
            # Real pipeline model + environment: share the 360/clip setup.
            resolved = manifest.model(shot.model)
            part = resolved.primary_part()
            scene_name = shot.scene
            spec = ClipSpec(
                name=clip_name.rsplit(".", 1)[0],
                frames=shot.frames,
                fps=shot.fps,
                motion=shot.motion,
                angle=shot.angle,
                resolution=tuple(shot.resolution),
                samples=shot.samples,
                seed=shot.seed,
                extra={"shot": shot.id, "project": project.project_id},
            )
            info = render_clip(
                spec,
                model_id=resolved.id,
                part_id=part.id,
                scene_name=scene_name,
                manifest=manifest,
                out_root=paths.root / "scene-captures",
                commit=_git_commit(),
                tier=shot.tier,
                scene_params={
                    "model_id": resolved.id,
                    "part_id": part.id,
                    "material": part.material or resolved.material,
                    "colour": part.colour or resolved.colour,
                },
                encode=True,
                skip_existing=False,
                keep_frames=False,
            )
            src_movie = Path(info["video"])
            shutil.copy2(src_movie, movie_path)
            probe = info.get("video_probe") or clips_mod.probe_video(movie_path)
            sidecar_src = src_movie.with_suffix(".json")
            sidecar_dest = movie_path.with_suffix(".json")
            sidecar = json.loads(sidecar_src.read_text(encoding="utf-8")) if sidecar_src.is_file() else {}
            sidecar.update(
                {
                    "schema_version": 1,
                    "shot": shot.id,
                    "project_id": project.project_id,
                    "movie": movie_path.name,
                    "frames": shot.frames,
                    "fps": shot.fps,
                    "duration_seconds": round(shot.duration, 4),
                    "resolution": shot.resolution,
                    "samples": shot.samples,
                    "tier": shot.tier,
                    "motion": shot.motion,
                    "angle": shot.angle,
                    "commit": _git_commit(),
                    "video": probe,
                    "rendered_at": _now(),
                }
            )
            _write_json(sidecar_dest, sidecar)
            mark_stage(paths, state, "capture_rendered", subcommand="render-capture", shot_id=shot.id, details={"movie": movie_path.name, "frames": shot.frames, "probe_ok": bool(probe.get("ok")), "pipeline": True})
            captured.append({"shot": shot.id, "movie": str(movie_path), "frames": shot.frames, "fps": shot.fps, "video": probe, "sidecar": str(sidecar_dest), "pipeline": True})
            continue
        # Graybox shot: render the prepared shot spec.
        spec_path = paths.shot_json(shot.id)
        if not spec_path.is_file():
            raise SystemExit(f"error: shot {shot.id!r} not prepared; run prepare-shot first")
        spec_payload = json.loads(spec_path.read_text(encoding="utf-8"))
        info = fp.render_capture_scene(
            spec_payload,
            frames=shot.frames,
            fps=shot.fps,
            resolution=tuple(shot.resolution),
            samples=shot.samples,
            out_dir=shot_out,
            name=clip_name,
        )
        probe = clips_mod.encode_video(
            Path(info["frames_dir"]) / "frame_%04d.png",
            shot.fps,
            movie_path,
            start_number=1,
        )
        capture_meta = {
            "schema_version": 1,
            "shot": shot.id,
            "project_id": project.project_id,
            "movie": movie_path.name,
            "frames": shot.frames,
            "fps": shot.fps,
            "duration_seconds": round(shot.duration, 4),
            "resolution": shot.resolution,
            "samples": shot.samples,
            "tier": shot.tier,
            "motion": shot.motion,
            "angle": shot.angle,
            "commit": _git_commit(),
            "video": probe,
            "rendered_at": _now(),
        }
        _write_json(movie_path.with_suffix(".json"), capture_meta)
        mark_stage(paths, state, "capture_rendered", subcommand="render-capture", shot_id=shot.id, details={"movie": movie_path.name, "frames": shot.frames, "probe_ok": bool(probe.get("ok"))})
        captured.append({"shot": shot.id, "movie": str(movie_path), "frames": shot.frames, "fps": shot.fps, "video": probe, "sidecar": str(movie_path.with_suffix(".json"))})
    return {"stage": "capture_rendered", "project": project.project_id, "captures": captured}


def cmd_upload_capture(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.case_study import sha256_file
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "upload-capture")
    shots = _select_shots(project, args)
    library = paths.captures_library
    library.mkdir(parents=True, exist_ok=True)
    index_path = paths.captures_index
    index: dict[str, Any] = {"schema_version": 1, "captures": [], "updated_at": None}
    if index_path.is_file():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8"))
        except ValueError:
            index = {"schema_version": 1, "captures": [], "updated_at": None}
    captures = [c for c in index.get("captures", []) if c.get("project") != project.project_id]
    published: list[dict[str, Any]] = []
    for shot in shots:
        src_dir = paths.captures_dir / shot.id
        movie = src_dir / (args.name or f"{shot.id}-{shot.frames}f-{int(round(shot.fps))}fps.mp4")
        if not movie.is_file():
            candidates = sorted(src_dir.glob("*.mp4"))
            if not candidates:
                raise SystemExit(f"error: no rendered capture for shot {shot.id!r} under {src_dir}; run render-capture first")
            movie = candidates[0]
        dest_dir = library / "captures" / project.project_id / shot.id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / movie.name
        shutil.copy2(movie, dest)
        sidecar_src = movie.with_suffix(".json")
        sidecar_dest = dest.with_suffix(".json")
        if sidecar_src.is_file():
            shutil.copy2(sidecar_src, sidecar_dest)
        entry = {
            "id": f"{project.project_id}/{shot.id}/{movie.stem}",
            "project": project.project_id,
            "shot": shot.id,
            "name": movie.name,
            "path": str(dest.relative_to(library)),
            "sidecar": str(sidecar_dest.relative_to(library)) if sidecar_dest.is_file() else None,
            "bytes": dest.stat().st_size,
            "sha256": sha256_file(dest),
            "frames": shot.frames,
            "fps": shot.fps,
            "duration_seconds": round(shot.duration, 4),
            "resolution": shot.resolution,
            "uploaded_at": _now(),
        }
        captures.append(entry)
        published.append(entry)
        mark_stage(paths, state, "capture_uploaded", subcommand="upload-capture", shot_id=shot.id, details={"capture": entry["id"], "library_path": entry["path"]})
    index["captures"] = captures
    index["updated_at"] = _now()
    _write_json(index_path, index)
    return {"stage": "capture_uploaded", "project": project.project_id, "library": str(library), "index": str(index_path), "published": published}


def cmd_prepare_composition(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "prepare-composition")
    shots = _select_shots(project, args)
    clips: list[dict[str, Any]] = []
    for shot in shots:
        src_dir = paths.captures_dir / shot.id
        movie = src_dir / (args.name or f"{shot.id}-{shot.frames}f-{int(round(shot.fps))}fps.mp4")
        if not movie.is_file():
            candidates = sorted(src_dir.glob("*.mp4"))
            if not candidates:
                raise SystemExit(f"error: no capture for shot {shot.id!r}; run render-capture first")
            movie = candidates[0]
        clips.append(
            {
                "shot": shot.id,
                "title": shot.title,
                "path": str(movie),
                "frames": shot.frames,
                "fps": shot.fps,
                "duration_seconds": round(shot.duration, 4),
                "resolution": shot.resolution,
            }
        )
    payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "title": project.title or project.project_id,
        "fps": project.fps,
        "resolution": project.resolution,
        "clips": clips,
        "total_frames": sum(c["frames"] for c in clips),
        "total_duration_seconds": round(sum(c["duration_seconds"] for c in clips), 4),
        "prepared_at": _now(),
    }
    dest = paths.composition_dir / "composition.json"
    _write_json(dest, payload)
    mark_stage(paths, state, "composition_prepared", subcommand="prepare-composition", details={"composition": dest.name, "clips": len(clips)})
    return {"stage": "composition_prepared", "project": project.project_id, "composition": str(dest), "clips": [c["shot"] for c in clips], "total_frames": payload["total_frames"]}


def cmd_request_price(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.estimate import estimate_project
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "request-price")
    comp_path = paths.composition_dir / "composition.json"
    comp = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else None
    shots_src = comp["clips"] if comp else [s.to_dict() for s in _select_shots(project, args)]
    estimate = estimate_project(shots_src, previs=bool(args.previs))
    dest = paths.composition_dir / "price.json"
    estimate["project_id"] = project.project_id
    estimate["priced_at"] = _now()
    _write_json(dest, estimate)
    mark_stage(paths, state, "priced", subcommand="request-price", details={"price": dest.name, "total_cost_aud": estimate["total_cost_aud"], "spend": 0.0})
    return {"stage": "priced", "project": project.project_id, "price": str(dest), "estimate": estimate}


def cmd_generate(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "generate")

    comp_path = paths.composition_dir / "composition.json"
    if not comp_path.is_file():
        raise SystemExit("error: composition not prepared; run prepare-composition first")
    comp = json.loads(comp_path.read_text(encoding="utf-8"))
    clips = comp.get("clips") or []
    if not clips:
        raise SystemExit("error: composition has no clips")
    out_dir = paths.composition_dir
    master = out_dir / ("master-previs.mp4" if args.previs else "master.mp4")
    from renders.film import pipeline as fp

    inputs: list[Path] = []
    for clip in clips:
        src = Path(clip["path"])
        if not src.is_file():
            raise SystemExit(f"error: capture missing for shot {clip['shot']!r}: {src}")
        inputs.append(src)
    try:
        info = fp.concat_clips(inputs, master, fps=float(project.fps))
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"error: {exc}")
    probe = info["probe"]
    if not probe.get("ok"):
        raise SystemExit(f"error: master failed ffprobe validation: {probe}")
    payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "master": str(master),
        "previs": bool(args.previs),
        "tier": "preview" if args.previs else "final",
        "shots": [c["shot"] for c in clips],
        "frames": sum(int(c["frames"]) for c in clips),
        "duration_seconds": round(sum(float(c["duration_seconds"]) for c in clips), 4),
        "video": probe,
        "commit": _git_commit(),
        "generated_at": _now(),
    }
    _write_json(master.with_suffix(".json"), payload)
    mark_stage(paths, state, "generated", subcommand="generate", details={"master": master.name, "previs": bool(args.previs), "probe_ok": bool(probe.get("ok"))})
    return {"stage": "generated", "project": project.project_id, "master": str(master), "previs": bool(args.previs), "video": probe}


def cmd_prepare_review(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "prepare-review")
    comp_path = paths.composition_dir / "composition.json"
    comp = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else {"clips": []}
    master = paths.composition_dir / ("master-previs.mp4" if args.previs else "master.mp4")
    clips = []
    for clip in comp.get("clips", []):
        clips.append({"shot": clip["shot"], "path": clip["path"], "frames": clip["frames"], "fps": clip["fps"], "resolution": clip["resolution"]})
    payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "title": project.title or project.project_id,
        "master": str(master) if master.is_file() else (comp.get("clips") and comp["clips"][0]["path"]),
        "clips": clips,
        "fps": project.fps,
        "resolution": project.resolution,
        "prepared_at": _now(),
    }
    dest = paths.review_dir / "review.json"
    _write_json(dest, payload)
    mark_stage(paths, state, "review_prepared", subcommand="prepare-review", details={"review": dest.name, "clips": len(clips)})
    return {"stage": "review_prepared", "project": project.project_id, "review": str(dest), "master": payload["master"]}


def cmd_build_review_scene(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "build-review-scene")
    from renders.film import pipeline as fp

    review_path = paths.review_dir / "review.json"
    if not review_path.is_file():
        raise SystemExit("error: review not prepared; run prepare-review first")
    review = json.loads(review_path.read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = []
    clips = review.get("clips") or []
    if clips:
        for clip in clips:
            items.append({"kind": "movie", "path": clip["path"], "duration_frames": int(clip["frames"]), "label": clip["shot"]})
    elif review.get("master"):
        items.append({"kind": "movie", "path": review["master"], "duration_frames": int(round(project.fps * 5)), "label": project.project_id})
    if not items:
        raise SystemExit("error: review has no media to assemble")
    blend_path = paths.review_dir / "review.blend"
    info = fp.build_sequence_blend(items, blend_path, fps=project.fps, resolution=tuple(project.resolution), title=project.title or project.project_id)
    _write_json(paths.review_dir / "review-scene.json", info)
    mark_stage(paths, state, "review_built", subcommand="build-review-scene", details={"blend": blend_path.name, "strips": len(info.get("strips", []))})
    return {"stage": "review_built", "project": project.project_id, "blend": str(blend_path), "total_frames": info.get("total_frames"), "strips": info.get("strips")}


def cmd_export_video(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.case_study import sha256_file
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "export-video")
    review_path = paths.review_dir / "review.json"
    review = json.loads(review_path.read_text(encoding="utf-8")) if review_path.is_file() else {}
    master = None
    for candidate in (paths.composition_dir / ("master-previs.mp4" if args.previs else "master.mp4"), paths.composition_dir / "master.mp4"):
        if candidate.is_file():
            master = candidate
            break
    if master is None and review.get("master"):
        candidate = Path(review["master"])
        if candidate.is_file():
            master = candidate
    if master is None:
        raise SystemExit("error: no master video to export; run generate first")
    export_dir = paths.export_dir
    export_dir.mkdir(parents=True, exist_ok=True)
    dest = export_dir / f"{project.project_id}-master.mp4"
    shutil.copy2(master, dest)
    payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "export": dest.name,
        "source_master": master.name,
        "bytes": dest.stat().st_size,
        "sha256": sha256_file(dest),
        "previs": bool(args.previs),
        "exported_at": _now(),
    }
    _write_json(export_dir / "export.json", payload)
    mark_stage(paths, state, "video_exported", subcommand="export-video", details={"export": dest.name, "sha256": payload["sha256"]})
    return {"stage": "video_exported", "project": project.project_id, "video": str(dest), "export": payload}


def cmd_render_video(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "render-video")
    from renders.stage import clips as clips_mod

    review_blend = paths.review_dir / "review.blend"
    if not review_blend.is_file():
        raise SystemExit("error: review scene not built; run build-review-scene first")
    # Render via Blender's own VSE directly to MP4.
    from renders.film import pipeline as fp

    info = fp.render_review_scene(review_blend, paths.review_dir, base_name=f"{project.project_id}-review")
    if not info.get("ok"):
        raise SystemExit(f"error: review video render failed: {info.get('error')}")
    movie = Path(info["movie"])
    probe = clips_mod.probe_video(movie)
    payload = {
        "schema_version": 1,
        "project_id": project.project_id,
        "video": movie.name,
        "bytes": movie.stat().st_size,
        "video_probe": probe,
        "commit": _git_commit(),
        "rendered_at": _now(),
    }
    _write_json(movie.with_suffix(".json"), payload)
    mark_stage(paths, state, "video_rendered", subcommand="render-video", details={"video": movie.name, "probe_ok": bool(probe.get("ok"))})
    return {"stage": "video_rendered", "project": project.project_id, "video": str(movie), "probe": probe}


def cmd_export_case_study(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.case_study import export_case_study
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "export-case-study")
    media: list[Path] = []
    review_dir = paths.review_dir
    for pattern in ("*.mp4", "*.png", "*.jpg"):
        media.extend(sorted(review_dir.glob(pattern)))
    export_dir = paths.export_dir
    if export_dir.is_dir():
        media.extend(sorted(export_dir.glob("*.mp4")))
    master = paths.composition_dir / "master.mp4"
    if master.is_file():
        media.append(master)
    price_path = paths.composition_dir / "price.json"
    estimate = json.loads(price_path.read_text(encoding="utf-8")) if price_path.is_file() else None
    timeline_path = paths.timeline_json
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.is_file() else None
    info = export_case_study(
        paths,
        project=project.to_dict(),
        media=media,
        estimate=estimate,
        scene_plan={"timeline": timeline, "shots": [s.to_dict() for s in project.shots]},
        pipeline={"config": "renders/config.yaml", "stages": sorted((state.get("completed") or {}).keys())},
        commit=_git_commit(),
        project_root=REPO_ROOT,
    )
    mark_stage(paths, state, "case_study_exported", subcommand="export-case-study", details={"dir": "case-study", "media": [f["name"] for f in info.get("files", [])]})
    return {"stage": "case_study_exported", "project": project.project_id, "dir": info["dir"], "files": info["files"]}


def cmd_save_case_study(args: argparse.Namespace, config: dict[str, Any], project: Any, paths: Any, state: dict[str, Any]) -> dict[str, Any]:
    from renders.film.case_study import save_case_study_zip
    from renders.film.state import mark_stage, require_subcommand

    require_subcommand(state, "save-case-study")
    info = save_case_study_zip(paths)
    if not info.get("verified"):
        raise SystemExit(f"error: case-study ZIP verification failed: {info.get('leaks')}")
    mark_stage(paths, state, "case_study_saved", subcommand="save-case-study", details={"zip": Path(info["zip"]).name, "sha256": info["sha256"], "entries": info["entries"]})
    return {"stage": "case_study_saved", "project": project.project_id, **info}


HANDLERS = {
    "prepare-shot": cmd_prepare_shot,
    "build-shot": cmd_build_shot,
    "build-timeline": cmd_build_timeline,
    "render-capture": cmd_render_capture,
    "upload-capture": cmd_upload_capture,
    "prepare-composition": cmd_prepare_composition,
    "request-price": cmd_request_price,
    "generate": cmd_generate,
    "prepare-review": cmd_prepare_review,
    "build-review-scene": cmd_build_review_scene,
    "export-video": cmd_export_video,
    "render-video": cmd_render_video,
    "export-case-study": cmd_export_case_study,
    "save-case-study": cmd_save_case_study,
}

BLENDER_SUBCOMMANDS = {"build-shot", "build-timeline", "render-capture", "generate", "build-review-scene", "render-video"}


def main(argv: list[str] | None = None) -> int:
    raw = _raw_args(argv)
    parser = build_parser()
    args = parser.parse_args(raw)
    if args.subcommand in BLENDER_SUBCOMMANDS:
        _require_bpy(args.subcommand)
    try:
        config = _load_config(args.manifest)
        project_id = _project_id(args, config)
        project = _load_project(args, config)
        paths = _paths(args, project_id)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 2
    paths.ensure_dirs()

    from renders.film.state import FilmStageError, load_state

    try:
        state = load_state(paths)
        # Ordering checks run before stage work so out-of-order invocations fail with
        # the state-machine message regardless of stage-specific setup.
        from renders.film.state import require_subcommand

        require_subcommand(state, args.subcommand)
        if args.subcommand == "build-shot":
            _ensure_ocio(argv)
        handler = HANDLERS[args.subcommand]
        result = handler(args, config, project, paths, state)
        result = dict(result)
        result["ok"] = True
    except FilmStageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"error: {args.subcommand}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        stage = result.get("stage") or args.subcommand
        summary = {k: v for k, v in result.items() if k not in {"stage", "project", "ok"}}
        print(f"ok: {args.subcommand} ({stage}) project={project_id}")
        if summary:
            for key, value in summary.items():
                if isinstance(value, (dict, list)):
                    print(f"  {key}: {json.dumps(value, default=str)[:300]}")
                else:
                    print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
