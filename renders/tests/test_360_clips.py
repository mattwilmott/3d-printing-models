"""Tests for 360 environments, clip encoding, stills collection and gallery promotion."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scripts import render_360, render_clip  # noqa: E402
from renders.scripts.manifest import load_manifest  # noqa: E402
from renders.stage import clip_render, clips, environment360, stills  # noqa: E402
from renders.stage.environment360 import EnvironmentError, EnvironmentSpec  # noqa: E402

BLENDER = os.environ.get("BLENDER", "blender")
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

needs_ffmpeg = pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="ffmpeg/ffprobe not installed")
needs_blender = pytest.mark.skipif(
    os.environ.get("RENDERS_SKIP_BLENDER") == "1" or shutil.which(BLENDER) is None,
    reason="Blender not available",
)

MANIFEST = load_manifest(REPO_ROOT / "renders" / "config.yaml")


# ---------------------------------------------------------------------------
# Config / specs
# ---------------------------------------------------------------------------


def test_config_environment_and_clip_defaults():
    env_cfg = MANIFEST.environments or {}
    assert env_cfg["defaults"]["mode"] == "both"
    assert env_cfg["defaults"]["fps"] == 24
    assert env_cfg["defaults"]["pano_resolution"] == [4096, 2048]
    assert set(env_cfg["presets"]) >= {"studio", "homelab", "outdoor"}
    assert env_cfg["presets"]["studio"]["scene"] == "studio_clean"

    clip_cfg = MANIFEST.clips or {}
    assert clip_cfg["defaults"]["codec"] == "libx264"
    assert clip_cfg["defaults"]["fps"] == 24
    assert "hero_turntable" in clip_cfg["presets"]
    assert clip_cfg["presets"]["detail_push"]["motion"] == "push_in"


def test_tiers_carry_pbr_flags():
    assert MANIFEST.tiers["preview"]["pbr"] is False
    assert MANIFEST.tiers["final"]["pbr"] is True
    assert MANIFEST.tiers["final"]["resolution"][0] > MANIFEST.tiers["preview"]["resolution"][0]


def test_environment_spec_validation():
    spec = EnvironmentSpec(model="wall-hook", part="WallHook-Hook", scene="studio_clean", mode="PANO", frames=4, fps=12)
    assert spec.mode == "pano" and spec.wants_pano and not spec.wants_orbit
    assert spec.pano_resolution == (4096, 2048)

    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", mode="video")
    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", frames=0)
    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", fps=0)
    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", fps=240)
    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", image_format="jpg")
    with pytest.raises(EnvironmentError):
        EnvironmentSpec("m", "p", "s", pano_resolution=(101, 50))


def test_orbit_angles_and_frame_paths(tmp_path):
    angles = environment360.orbit_angles(8)
    assert len(angles) == 8
    assert angles[0] == pytest.approx(0.0)
    assert angles[1] == pytest.approx(315.0)
    assert angles[4] == pytest.approx(180.0)
    cw = environment360.orbit_angles(4, clockwise=True)
    ccw = environment360.orbit_angles(4, clockwise=False)
    assert cw[1] == pytest.approx(270.0)
    assert ccw[1] == pytest.approx(90.0)
    offset = environment360.orbit_angles(4, start_deg=10)
    assert offset[0] == pytest.approx(10.0)

    assert environment360.frame_path(tmp_path, 1).name == "frame_0001.png"
    assert environment360.frame_path(tmp_path, 24).name == "frame_0024.png"
    assert environment360.environment_dir(tmp_path, "wall-hook", "WallHook-Hook", "studio_clean") == (
        tmp_path / "wall-hook" / "WallHook-Hook" / "environments" / "studio_clean"
    )


def test_environment_cli_build_specs_from_manifest(tmp_path):
    parser = render_360.build_parser()
    args = parser.parse_args(["--model", "wall-hook", "--scene", "studio_clean", "--mode", "orbit", "--frames", "3", "--orbit-resolution", "64x48", "--samples", "4"])
    specs = render_360.build_specs(args, MANIFEST)
    assert len(specs) == 1
    spec = specs[0]
    assert spec.model == "wall-hook" and spec.part == "WallHook-Hook"
    assert spec.mode == "orbit" and spec.frames == 3
    assert spec.orbit_resolution == (64, 48) and spec.samples == 4

    many = render_360.build_specs(parser.parse_args(["--model", "all", "--dry-run"]), MANIFEST)
    assert len(many) == len(MANIFEST.models)
    with pytest.raises(Exception):
        render_360.build_specs(parser.parse_args(["--model", "does-not-exist"]), MANIFEST)


def test_render_360_dry_run_cli_does_not_need_blender(capsys):
    assert render_360.main(["--", "--model", "wall-hook", "--mode", "pano", "--dry-run"]) == 0
    out = capsys.readouterr().out.strip()
    payload = json.loads(out.splitlines()[-1])
    assert payload["model"] == "wall-hook" and payload["mode"] == "pano"


def test_clip_spec_and_math():
    spec = clips.ClipSpec(name="hero", frames=48, fps=24)
    assert spec.duration == 2.0
    assert spec.output_name == "hero-48f-24fps.mp4"
    assert spec.to_dict()["duration_seconds"] == 2.0

    half = clips.ClipSpec(name="hero", frames=12, fps=23.976)
    assert half.duration == pytest.approx(12 / 23.976)
    assert "23.976" in half.output_name

    assert clips.duration_seconds(48, 24) == 2.0
    with pytest.raises(ValueError):
        clips.duration_seconds(-1, 24)
    with pytest.raises(ValueError):
        clips.duration_seconds(1, 0)
    assert clips.frame_count_for_duration(2.0, 24) == 48
    assert clips.frame_count_for_duration(2.0, 23.976) == 48
    assert clips.frame_count_for_duration(0.0, 24) == 1
    with pytest.raises(ValueError):
        clips.frame_count_for_duration(1.0, 0)

    assert clips.frame_range(4) == [1, 2, 3, 4]
    assert clips.frame_range(3, start=5) == [5, 6, 7]
    with pytest.raises(ValueError):
        clips.frame_range(0)
    assert clips.frame_filename(1) == "frame_0001.png"
    assert clips.frame_filename(12) == "frame_0012.png"
    assert clips.frame_pattern_pattern(Path("frames")) == "frames/frame_%04d.png"
    assert clips.parse_rate("24000/1001") == pytest.approx(23.976023976, rel=1e-6)
    assert clips.parse_rate("24") == 24.0
    assert clips.parse_rate("0/0") == 0.0
    assert clips.parse_rate("N/A") == 0.0

    with pytest.raises(clips.ClipError):
        clips.ClipSpec(frames=0)
    with pytest.raises(clips.ClipError):
        clips.ClipSpec(fps=0)
    with pytest.raises(clips.ClipError):
        clips.ClipSpec(motion="dolly_zoom")
    with pytest.raises(clips.ClipError):
        clips.ClipSpec(codec="theora")


def test_ffmpeg_and_ffprobe_commands(tmp_path):
    out = tmp_path / "clip.mp4"
    cmd = clips.ffmpeg_command("frames/frame_%04d.png", 24, out, start_number=1)
    assert cmd[0] == "ffmpeg"
    assert cmd[-1] == str(out)
    assert "-framerate" in cmd and cmd[cmd.index("-framerate") + 1] == "24.0"
    assert "-start_number" in cmd and cmd[cmd.index("-start_number") + 1] == "1"
    assert cmd[cmd.index("-i") + 1] == "frames/frame_%04d.png"
    assert cmd[cmd.index("-c:v") + 1] == "libx264"
    assert cmd[cmd.index("-pix_fmt") + 1] == "yuv420p"
    assert cmd[cmd.index("-crf") + 1] == "18"
    assert "+faststart" in cmd
    assert "-an" in cmd
    assert any("pad=ceil(iw/2)*2" in part for part in cmd)
    assert cmd.index("-an") < cmd.index(str(out))

    with_audio = clips.ffmpeg_command("frames/frame_%04d.png", 24, out, audio_input=tmp_path / "a.wav")
    assert "-c:a" in with_audio and "aac" in with_audio and "-an" not in with_audio
    still = clips.ffmpeg_command("still.png", 24, out, loop_still=True, still_duration=1.5)
    assert "-loop" in still and "-t" in still and "1.5" in still

    with pytest.raises(ValueError):
        clips.ffmpeg_command("frames/frame_%04d.png", 0, out)

    probe = clips.ffprobe_command(out)
    assert probe[0] == "ffprobe" and probe[-1] == str(out)
    assert "stream=codec_name,width,height" in " ".join(probe)
    assert "json" in probe


def test_render_clip_cli_build_specs(tmp_path):
    parser = render_clip.build_parser()
    args = parser.parse_args(["--model", "wall-hook", "--scene", "studio_clean", "--frames", "2", "--fps", "12", "--motion", "orbit", "--resolution", "64x48", "--samples", "4"])
    specs = render_clip.build_specs(args, MANIFEST)
    assert len(specs) == 1
    model_id, part_id, scene, spec = specs[0]
    assert model_id == "wall-hook" and part_id == "WallHook-Hook" and scene == "studio_clean"
    assert spec.frames == 2 and spec.fps == 12.0 and spec.motion == "orbit"
    assert spec.resolution == (64, 48) and spec.samples == 4
    assert spec.output_name == "orbit-2f-12fps.mp4"
    assert clip_render.clip_dir(tmp_path, model_id, part_id, scene) == tmp_path / "wall-hook" / "WallHook-Hook" / "clips" / "studio_clean"

    assert render_clip.main(["--", "--model", "wall-hook", "--frames", "2", "--dry-run"]) == 0


# ---------------------------------------------------------------------------
# ffmpeg integration (synthetic frames, no Blender)
# ---------------------------------------------------------------------------


def _synthetic_frames(tmp_path: Path, count: int = 3, size: tuple[int, int] = (64, 48)) -> Path:
    from PIL import Image

    frames_dir = tmp_path / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        img = Image.new("RGB", size, (40 + 20 * i, 100, 180 - 30 * i))
        img.save(frames_dir / f"frame_{i + 1:04d}.png")
    return frames_dir


@needs_ffmpeg
def test_encode_and_probe_video(tmp_path):
    frames_dir = _synthetic_frames(tmp_path, count=3, size=(64, 48))
    output = tmp_path / "clip.mp4"
    result = clips.encode_video(frames_dir / "frame_%04d.png", 12, output, preset="ultrafast", start_number=1)
    assert output.is_file() and output.stat().st_size > 0
    assert result.get("ok", True)
    assert isinstance(result, dict)

    meta = clips.probe_video(output)
    assert meta["ok"] is True
    assert (meta["width"], meta["height"]) == (64, 48)
    assert meta["fps"] == pytest.approx(12.0, abs=0.5)
    assert meta["frames"] == 3
    assert meta["duration"] == pytest.approx(0.25, abs=0.1)
    assert meta["codec"] == "h264"
    assert meta["size_bytes"] > 0

    with pytest.raises(clips.ClipError):
        clips.probe_video(tmp_path / "missing.mp4")


@needs_ffmpeg
def test_concat_clips_and_odd_frame_padding(tmp_path):
    from PIL import Image

    from renders.film.pipeline import concat_clips

    # Odd width/height gets padded to even by the ffmpeg filter.
    frames_dir = tmp_path / "odd-frames"
    frames_dir.mkdir()
    for i in range(2):
        Image.new("RGB", (63, 47), (20 * i, 80, 140)).save(frames_dir / f"frame_{i + 1:04d}.png")
    clip_a = tmp_path / "a.mp4"
    clips.encode_video(frames_dir / "frame_%04d.png", 12, clip_a, preset="ultrafast")
    meta = clips.probe_video(clip_a)
    assert meta["width"] % 2 == 0 and meta["height"] % 2 == 0
    assert meta["width"] == 64 and meta["height"] == 48

    clip_b = tmp_path / "b.mp4"
    shutil.copy2(clip_a, clip_b)
    merged = tmp_path / "merged.mp4"
    result = concat_clips([clip_a, clip_b], merged, fps=12)
    assert merged.is_file()
    merged_meta = clips.probe_video(merged)
    assert merged_meta["frames"] == 4
    assert merged_meta["width"] == 64 and merged_meta["height"] == 48
    if "output" in result:
        assert Path(result["output"]) == merged


# ---------------------------------------------------------------------------
# Stills / gallery
# ---------------------------------------------------------------------------


def _fake_render(out_root: Path, model: str, part: str, scene: str, angle: str, *, tier: str, pbr: bool) -> Path:
    from PIL import Image

    scene_dir = out_root / model / part / scene
    scene_dir.mkdir(parents=True, exist_ok=True)
    png = scene_dir / f"{angle}.png"
    Image.new("RGB", (64, 48), (120, 140, 160)).save(png)
    sidecar = {
        "schema_version": 1,
        "model": model,
        "part": part,
        "scene": scene,
        "angle": angle,
        "tier": tier,
        "resolution": [64, 48],
        "pbr": {"enabled": pbr, "families": ["pla"] if pbr else [], "hdri": "studio_soft" if pbr else None},
    }
    png.with_suffix(".json").write_text(json.dumps(sidecar), encoding="utf-8")
    return png


def test_collect_stills_filters_final_and_pbr(tmp_path):
    out_root = tmp_path / "out"
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "studio_clean", "hero", tier="final", pbr=True)
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "studio_clean", "three_quarter", tier="preview", pbr=False)
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "floating", "hero", tier="final", pbr=False)
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "unknown_scene", "hero", tier="final", pbr=True)

    final = stills.collect_stills(out_root, MANIFEST, final_only=True)
    assert {(e.scene, e.angle) for e in final} == {("studio_clean", "hero"), ("floating", "hero")}
    assert all(e.tier == "final" for e in final)
    hero = next(e for e in final if e.scene == "studio_clean")
    assert hero.style == "clean" and hero.model == "wall-hook" and hero.primary is True

    pbr_only = stills.collect_stills(out_root, MANIFEST, final_only=True, require_pbr=True)
    assert [(e.scene, e.angle) for e in pbr_only] == [("studio_clean", "hero")]

    everything = stills.collect_stills(out_root, MANIFEST, final_only=False)
    assert len(everything) == 3
    assert {e.tier for e in everything} == {"final", "preview"}

    only_wall = stills.collect_stills(out_root, MANIFEST, final_only=True, models=["wall-hook"])
    assert len(only_wall) == 2
    none = stills.collect_stills(out_root, MANIFEST, final_only=True, models=["mi50-blower-fan"])
    assert none == []


def test_write_stills_manifest_and_contact_sheet(tmp_path):
    out_root = tmp_path / "out"
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "studio_clean", "hero", tier="final", pbr=True)
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "floating", "hero", tier="final", pbr=True)
    entries = stills.collect_stills(out_root, MANIFEST, final_only=True)
    manifest_path = tmp_path / "stills.json"
    out = stills.write_stills_manifest(entries, manifest_path, root=out_root, extra={"project": "test"})
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema_version"] == stills.STILLS_MANIFEST_SCHEMA
    assert data["count"] == 2 and data["final_count"] == 2 and data["pbr_count"] == 2
    assert data["project"] == "test"
    assert all(not Path(item["path"]).is_absolute() for item in data["stills"])
    assert all(len(item["sha256"]) == 64 for item in data["stills"])

    sheets = stills.build_contact_sheets(entries, tmp_path / "sheets", cols=2)
    assert len(sheets) == 1
    assert Path(sheets[0]["sheet"]).is_file() and Path(sheets[0]["sheet"]).stat().st_size > 1000
    assert sheets[0]["count"] == 2 and sheets[0]["group"] == "wall-hook"
    assert stills.build_contact_sheets([], tmp_path / "sheets") == []


def test_promote_stills_into_gallery(tmp_path):
    out_root = tmp_path / "out"
    gallery_root = tmp_path / "gallery"
    _fake_render(out_root, "wall-hook", "WallHook-Hook", "studio_clean", "hero", tier="final", pbr=True)
    promoted = stills.promote_stills(MANIFEST, out_root, gallery_root, models=["wall-hook"], scenes=["studio_clean"])
    assert len(promoted) == 1
    assert promoted[0]["model"] == "wall-hook" and promoted[0]["style"] == "clean"
    dest = Path(promoted[0]["path"])
    assert dest.is_file() and dest.read_text("latin-1").startswith("\x89PNG")
    sidecar = dest.with_suffix(".json")
    assert sidecar.is_file()
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["gallery"]["source"] == "wall-hook/WallHook-Hook/studio_clean/hero.png"
    assert len(meta["gallery"]["sha256"]) == 64


# ---------------------------------------------------------------------------
# Blender smoke for 360 + clip (tiny)
# ---------------------------------------------------------------------------


def _run_blender(script: str, *args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    cmd = [BLENDER, "-b", "--factory-startup", "-P", str(REPO_ROOT / "renders" / "scripts" / script), "--", *args]
    env = dict(os.environ)
    env.setdefault("RENDERS_DISABLE_OCIO_FIX", "1")
    return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=timeout)


@needs_blender
def test_blender_360_pano_and_orbit_smoke(tmp_path):
    out = tmp_path / "out"
    proc = _run_blender(
        "render_360.py",
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--mode", "both",
        "--resolution", "160x80",
        "--orbit-resolution", "64x48",
        "--frames", "2",
        "--fps", "12",
        "--samples", "4",
        "--out", str(out),
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    env_dir = out / "wall-hook" / "WallHook-Hook" / "environments" / "studio_clean"
    pano = env_dir / "pano.png"
    pano_meta = env_dir / "pano.json"
    assert pano.is_file() and pano.stat().st_size > 2000
    assert pano_meta.is_file()
    meta = json.loads(pano_meta.read_text(encoding="utf-8"))
    assert meta["model"] == "wall-hook" and meta["scene"] == "studio_clean"
    assert meta["tier"] == "preview"
    assert meta["resolution"] == [160, 80]

    frame1 = env_dir / "orbit" / "frame_0001.png"
    frame2 = env_dir / "orbit" / "frame_0002.png"
    assert frame1.is_file() and frame2.is_file()
    assert (env_dir / "orbit.json").is_file()
    if FFMPEG and FFPROBE:
        orbit = env_dir / "orbit.mp4"
        assert orbit.is_file() and orbit.stat().st_size > 0
        probe = clips.probe_video(orbit)
        assert probe["frames"] == 2
        assert probe["width"] == 64 and probe["height"] == 48
    summary = json.loads((env_dir / "environment.json").read_text(encoding="utf-8"))
    assert summary["model"] == "wall-hook"


@needs_blender
def test_blender_render_clip_smoke(tmp_path):
    out = tmp_path / "out"
    proc = _run_blender(
        "render_clip.py",
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--motion", "turntable",
        "--frames", "2",
        "--fps", "12",
        "--resolution", "64x48",
        "--samples", "4",
        "--out", str(out),
        "--keep-frames",
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    clip_dir = out / "wall-hook" / "WallHook-Hook" / "clips" / "studio_clean"
    video = clip_dir / "turntable-2f-12fps.mp4"
    assert video.is_file() and video.stat().st_size > 0
    sidecar = video.with_suffix(".json")
    assert sidecar.is_file()
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["model"] == "wall-hook" and meta["frames"] == 2
    assert (clip_dir / "frames-turntable-2f-12fps" / "frame_0001.png").is_file()
    assert (clip_dir / "turntable-2f-12fps.render.json").is_file()
    if FFMPEG and FFPROBE:
        probe = clips.probe_video(video)
        assert probe["frames"] == 2 and probe["width"] == 64 and probe["height"] == 48
