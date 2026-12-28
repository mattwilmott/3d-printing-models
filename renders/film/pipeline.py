"""Blender-side film stage implementations.

Importable without Blender: ``bpy`` is imported only inside functions. The CLI
(``renders/scripts/film.py``) calls into these helpers for the stages that need
a Blender scene (shot build, timeline/review VSE assembly, capture rendering
and master generation).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any



def _save_blend(path: Path) -> None:
    import bpy  # type: ignore

    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def build_shot_blend(spec_path: str | Path, blend_path: str | Path) -> dict[str, Any]:
    """Build a shot's graybox scene into a ``.blend`` from its blockout spec JSON."""

    from renders.llm.schema import BlockoutSpec
    from renders.stage.blockout import build_blockout

    payload = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    spec = BlockoutSpec.from_dict(payload)
    out_dir = Path(blend_path).parent
    artefacts = build_blockout(
        spec,
        None,
        colours=spec.colour if getattr(spec, "colour", None) is not None else True,
        camera=getattr(spec, "camera_enabled", True),
        lights=getattr(spec, "lights_enabled", True),
        save_blend=False,
        render=False,
        resolution=(640, 480),
        samples=8,
        seed=spec.seed,
        name=getattr(spec, "title", None),
    )
    _save_blend(Path(blend_path))
    return {"blend": str(blend_path), "objects": artefacts.get("objects", 0), "groups": artefacts.get("groups", 0), "out_dir": str(out_dir)}


def _sequence_strips(sequence_editor):
    return sequence_editor.strips if hasattr(sequence_editor, "strips") else sequence_editor.sequences


def build_sequence_blend(
    items: list[dict[str, Any]],
    blend_path: str | Path,
    *,
    fps: float = 24.0,
    resolution: tuple[int, int] = (1280, 720),
    title: str = "Timeline",
) -> dict[str, Any]:
    """Assemble a VSE sequence from still/clip items and save it as a ``.blend``.

    Each item: ``{"kind": "image"|"movie", "path": str, "duration_frames": int, "label": str}``.
    """
    import bpy  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "VSE"
    scene.render.fps = int(round(fps))
    scene.render.resolution_x = int(resolution[0])
    scene.render.resolution_y = int(resolution[1])
    scene.render.resolution_percentage = 100
    seq = scene.sequence_editor_create()
    strips = _sequence_strips(seq)
    cursor = 1
    placed: list[dict[str, Any]] = []
    for item in items:
        kind = str(item.get("kind", "image"))
        path = Path(str(item.get("path") or item.get("blend_path") or ""))
        if not path.is_file():
            continue
        duration = max(1, int(item.get("duration_frames", 1)))
        label = str(item.get("label") or path.stem)
        try:
            if kind == "scene":
                blend_src = Path(str(item.get("blend_path", "")))
                scene_name = str(item.get("scene_name", "Scene"))
                if blend_src.is_file():
                    with bpy.data.libraries.load(str(blend_src), link=False) as (data_from, data_to):
                        if scene_name in data_from.scenes:
                            data_to.scenes = [scene_name]
                        elif data_from.scenes:
                            data_to.scenes = [data_from.scenes[0]]
                    appended = data_to.scenes[0] if data_to.scenes else None
                    if appended is not None:
                        strip = strips.new_scene(name=label[:60], scene=appended, channel=1, frame_start=cursor)
                        strip.frame_final_duration = duration
                    else:
                        raise RuntimeError("no scenes in blend")
                else:
                    raise FileNotFoundError(f"blend not found: {blend_src}")
            elif kind == "movie" or path.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}:
                strip = strips.new_movie(name=label[:60], filepath=str(path), channel=1, frame_start=cursor)
                available = int(getattr(strip, "frame_final_duration", duration) or duration)
                strip.frame_final_duration = min(duration, available) if available else duration
            else:
                strip = strips.new_image(name=label[:60], filepath=str(path), channel=1, frame_start=cursor)
                strip.frame_final_duration = duration
        except Exception as exc:  # noqa: BLE001
            placed.append({"label": label, "path": str(path), "error": str(exc), "frame_start": cursor})
            cursor += duration
            continue
        placed.append({"label": label, "path": str(path), "kind": kind, "frame_start": cursor, "duration_frames": duration})
        cursor += duration
    scene.frame_start = 1
    scene.frame_end = max(1, cursor - 1)
    _save_blend(Path(blend_path))
    return {
        "blend": str(blend_path),
        "title": title,
        "fps": fps,
        "resolution": list(resolution),
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "total_frames": max(0, cursor - 1),
        "strips": placed,
    }


def render_review_scene(blend_path: str | Path, out_dir: str | Path, *, base_name: str = "review") -> dict[str, Any]:
    """Render a saved VSE ``.blend`` to an MP4 (frames or direct FFMPEG output).

    Blender's VSE can render straight to H.264 using its own FFMPEG output, so
    this renders ``<out_dir>/<base_name>.mp4``.
    """
    import bpy  # type: ignore

    bpy.ops.wm.open_mainfile(filepath=str(Path(blend_path)))
    scene = bpy.context.scene
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    movie = dest / f"{base_name}.mp4"

    # Render the VSE to an image sequence with the local Cycles-independent engine is
    # not needed: set the output to FFMPEG/H264 and render the animation.
    try:
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
        scene.render.ffmpeg.ffmpeg_preset = "GOOD"
        scene.render.filepath = str(movie)
        scene.render.use_file_extension = False
        scene.render.use_sequencer = True
        scene.render.use_compositing = False
        bpy.ops.render.render(animation=True)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "movie": str(movie)}

    if not movie.is_file():
        # Blender may append the frame range when file extension handling differs.
        candidates = sorted(dest.glob(f"{base_name}*.mp4"))
        if candidates:
            movie = candidates[0]
        else:
            return {"ok": False, "error": "render did not produce an MP4", "movie": str(movie)}
    return {"ok": True, "movie": str(movie), "bytes": movie.stat().st_size}


def render_capture_scene(
    shot_spec: dict[str, Any],
    *,
    frames: int,
    fps: float,
    resolution: tuple[int, int],
    samples: int,
    out_dir: str | Path,
    name: str | None = None,
) -> dict[str, Any]:
    """Render a still/clip capture for a shot using the generic blockout/scene pipeline.

    If the shot spec identifies a real pipeline model + scene, render that with
    ``render_clip``/``clip_render``; otherwise build the shot graybox and render
    its animated turntable of frames.
    """
    import math

    import bpy  # type: ignore

    from renders.llm.schema import BlockoutSpec
    from renders.scripts import blender_utils as bu

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    capture_name = name or f"{shot_spec.get('id', 'shot')}-{frames}f-{int(fps)}fps.mp4"
    frames_dir = out_path / f"frames-{Path(capture_name).stem}"
    frames_dir.mkdir(parents=True, exist_ok=True)

    spec = BlockoutSpec.from_dict(shot_spec)
    from renders.stage import blockout as blockout_stage

    blockout_stage.build_blockout(
        spec,
        None,
        colours=True,
        camera=True,
        lights=True,
        save_blend=False,
        render=False,
        resolution=resolution,
        samples=samples,
        seed=int(shot_spec.get("seed", 0)),
    )
    scene = bpy.context.scene
    bu.configure_render(scene, width=int(resolution[0]), height=int(resolution[1]), samples=int(samples), seed=int(shot_spec.get("seed", 0)))
    cam = scene.camera
    if cam is None:
        raise RuntimeError("capture scene has no camera")
    base_rot = tuple(cam.rotation_euler)
    target = None
    try:
        import mathutils

        forward = cam.matrix_world.to_quaternion() @ mathutils.Vector((0.0, 0.0, -1.0))
        target = tuple(cam.location[i] + forward[i] * 4.0 for i in range(3))
    except Exception:
        target = (0.0, 0.0, 0.5)

    cached: list[str] = []
    for idx in range(int(frames)):
        t = idx / max(1, int(frames))
        angle = math.radians(360.0 * t)
        cam.rotation_euler = base_rot
        try:
            from renders.scripts.camera import orbit_position

            distance = 3.0
            loc = orbit_position(target, distance, 35.0 + math.degrees(angle), 18.0)
            cam.location = loc
            import mathutils

            direction = mathutils.Vector(target) - cam.location
            cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        except Exception:
            pass
        bpy.context.view_layer.update()
        fpath = frames_dir / f"frame_{idx + 1:04d}.png"
        bu.render_to(scene, str(fpath))
        cached.append(str(fpath))

    movie = out_path / capture_name
    return {"frames": cached, "frames_dir": str(frames_dir), "movie": str(movie), "fps": fps, "resolution": list(resolution)}


def build_shot_from_scene(
    model_id: str,
    part_id: str | None,
    scene_name: str,
    *,
    blend_path: str | Path,
    manifest: Any,
    tier: str = "preview",
    seed: int = 0,
    pbr_enabled: bool | None = None,
    assets_root: str | None = None,
) -> dict[str, Any]:
    """Build a shot ``.blend`` from a real pipeline scene (model + environment)."""

    from renders.stage.environment360 import prepare_shot

    prepare_shot(
        model_id=model_id,
        part_id=part_id,
        scene_name=scene_name,
        manifest=manifest,
        tier=tier,
        pbr_enabled=pbr_enabled,
        assets_root=assets_root,
        seed=seed,
    )
    _save_blend(Path(blend_path))
    return {"blend": str(blend_path), "model": model_id, "scene": scene_name}


def copy_capture(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def concat_clips(clips: list[str | Path], output: str | Path, *, fps: float = 24.0) -> dict[str, Any]:
    """Concatenate MP4 captures into a master video via ffmpeg's concat demuxer."""
    import subprocess

    from renders.stage import clips as clips_mod

    ffmpeg_bin = clips_mod.require_ffmpeg()
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.parent / "concat.txt"
    lines = []
    for clip in clips:
        path = Path(clip)
        if not path.is_file():
            raise FileNotFoundError(f"capture not found: {path}")
        lines.append(f"file '{path.resolve().as_posix()}'")
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(listing),
        "-c:v",
        clips_mod.DEFAULT_CODEC,
        "-preset",
        clips_mod.DEFAULT_PRESET,
        "-crf",
        str(clips_mod.DEFAULT_CRF),
        "-pix_fmt",
        clips_mod.DEFAULT_PIX_FMT,
        "-r",
        str(fps),
        "-movflags",
        "+faststart",
        str(out),
    ]
    if out.exists():
        out.unlink()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg concat failed ({proc.returncode}): {proc.stderr.strip()}")
    return {"movie": str(out), "bytes": out.stat().st_size, "probe": clips_mod.probe_video(out)}
