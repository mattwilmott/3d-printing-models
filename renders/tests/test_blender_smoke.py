"""Headless Blender smoke tests: render one small preview and validate the result.

Skipped automatically when Blender is not installed. Set
``RENDERS_SKIP_BLENDER=1`` to skip even when it is available.
"""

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

from renders.scripts.validate_renders import validate_tree  # noqa: E402

BLENDER = os.environ.get("BLENDER", "blender")

pytestmark = pytest.mark.skipif(
    os.environ.get("RENDERS_SKIP_BLENDER") == "1" or shutil.which(BLENDER) is None,
    reason="Blender not available (set BLENDER or unset RENDERS_SKIP_BLENDER)",
)


def _render(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    cmd = [
        BLENDER, "-b", "--factory-startup",
        "-P", str(REPO_ROOT / "renders" / "scripts" / "render_model.py"),
        "--", "--out", str(tmp_path), "--resolution", "160x120", "--samples", "4", *extra,
    ]
    env = dict(os.environ)
    # OCIO fix re-execs the script; keep the environment deterministic.
    env.setdefault("RENDERS_DISABLE_OCIO_FIX", "1")
    return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=600)


def test_headless_blender_smoke_render_is_valid(tmp_path):
    proc = _render(
        tmp_path,
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--angles", "three_quarter",
        "--tier", "preview",
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]

    png = tmp_path / "wall-hook" / "WallHook-Hook" / "studio_clean" / "three_quarter.png"
    sidecar = png.with_suffix(".json")
    assert png.is_file() and png.stat().st_size > 4096
    assert sidecar.is_file()

    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["schema_version"] == 1
    assert meta["model"] == "wall-hook"
    assert meta["part"] == "WallHook-Hook"
    assert meta["style"] == "clean"
    assert meta["scene"] == "studio_clean"
    assert meta["angle"] == "three_quarter"
    assert meta["tier"] == "preview"
    assert meta["resolution"] == [160, 120]
    assert meta["samples"] == 4
    from renders.materials.presets import PRESETS

    assert meta["material"]["preset"] in PRESETS
    assert meta["blender_version"]

    report = validate_tree(tmp_path, layout="out", check_content=True)
    assert report["ok"], report["errors"]
    assert report["count"] == 1


def test_headless_blender_skip_existing(tmp_path):
    args = (
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--angles", "front",
        "--tier", "preview",
    )
    first = _render(tmp_path, *args)
    assert first.returncode == 0, first.stdout[-2000:] + first.stderr[-2000:]
    png = tmp_path / "wall-hook" / "WallHook-Hook" / "studio_clean" / "front.png"
    assert png.is_file()
    mtime = png.stat().st_mtime_ns

    second = _render(tmp_path, *args, "--skip-existing")
    assert second.returncode == 0, second.stdout[-2000:] + second.stderr[-2000:]
    assert png.stat().st_mtime_ns == mtime


def test_final_tier_enables_pbr_and_hdri(tmp_path):
    proc = _render(
        tmp_path,
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--angles", "three_quarter",
        "--tier", "final",
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    png = tmp_path / "wall-hook" / "WallHook-Hook" / "studio_clean" / "three_quarter.png"
    meta = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["tier"] == "final"
    assert meta["material"]["final"] is True
    assert meta["material"]["pbr"] is True
    assert meta["pbr"]["requested"] is True
    assert meta["pbr"]["enabled"] is True
    assert meta["pbr"]["families"]
    assert meta["pbr"]["hdri"] == "studio_softbox"


def test_preview_tier_stays_procedural(tmp_path):
    proc = _render(
        tmp_path,
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--angles", "three_quarter",
        "--tier", "preview",
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    png = tmp_path / "wall-hook" / "WallHook-Hook" / "studio_clean" / "three_quarter.png"
    meta = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["pbr"]["requested"] is False
    assert meta["pbr"]["enabled"] is False
    assert meta["material"]["families"] == []
    assert meta["material"]["hdri"] is None


def test_final_tier_falls_back_when_assets_missing(tmp_path):
    proc = _render(
        tmp_path,
        "--model", "wall-hook",
        "--scene", "studio_clean",
        "--angles", "three_quarter",
        "--tier", "final",
        "--assets-root", str(tmp_path / "no-assets"),
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    png = tmp_path / "wall-hook" / "WallHook-Hook" / "studio_clean" / "three_quarter.png"
    assert png.is_file() and png.stat().st_size > 4096
    meta = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["pbr"]["requested"] is True
    assert meta["pbr"]["enabled"] is False
    assert meta["material"]["pbr"] is False
