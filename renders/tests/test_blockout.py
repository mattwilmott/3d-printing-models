"""Tests for the blockout stage: pure-Python planner and headless Blender build."""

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

from renders.llm.generate import generate_blockout  # noqa: E402
from renders.stage import blockout  # noqa: E402

BLENDER = os.environ.get("BLENDER", "blender")
BRIEF = REPO_ROOT / "renders" / "scenes" / "briefs" / "studio_hero.yaml"
NO_ENV = REPO_ROOT / ".nonexistent-env"


def _offline_spec(description: str = "Clean studio blockout of a NAS enclosure on a sweep", density: str | None = None):
    return generate_blockout(
        description,
        density=density,
        use_llm=False,
        env_file=NO_ENV,
    )


def test_plan_blockout_has_groups_objects_bounds_camera_and_lights():
    spec = _offline_spec()
    plan = blockout.plan_blockout(spec)
    data = plan.to_dict()
    assert data["schema_version"] == 1
    assert data["groups"], "expected at least one blockout group"
    assert data["objects"], "expected at least one blockout object"
    assert len(data["objects"]) == sum(len(g["objects"]) for g in data["groups"])
    assert data["camera_enabled"] is True
    assert "location" in data["camera"] and "lens_mm" in data["camera"]
    assert data["lights_enabled"] is True
    assert data["lights"], "a default sun should be planned when lights are enabled"
    lo, hi = data["bounds"]["min"], data["bounds"]["max"]
    assert all(lo[i] <= hi[i] for i in range(3))
    # Planned blocks are grey-ish or coloured #RRGGBB values.
    for obj in data["objects"]:
        assert obj["colour"].startswith("#")
        assert len(obj["colour"]) == 7
        assert obj["kind"] in ("box", "cylinder", "plane", "sphere", "cone", "torus")
        assert all(v > 0 for v in obj["size"])


def test_plan_toggles_disable_colours_camera_and_lights():
    spec = _offline_spec()
    plain = blockout.plan_blockout(spec)
    grey = blockout.plan_blockout(spec, colours=False)
    assert all(obj.colour == blockout.GREY for obj in grey.objects)
    assert any(obj.colour != blockout.GREY for obj in plain.objects)

    no_cam = blockout.plan_blockout(spec, camera_enabled=False)
    assert no_cam.camera_enabled is False
    assert no_cam.to_dict()["camera_enabled"] is False

    no_lights = blockout.plan_blockout(spec, lights_enabled=False)
    assert no_lights.lights_enabled is False
    assert no_lights.lights == []


def test_plan_density_scales_object_count():
    simple = blockout.plan_blockout(_offline_spec(density="Simple"))
    detailed = blockout.plan_blockout(_offline_spec(density="Detailed"))
    assert len(detailed.objects) > len(simple.objects)


def test_brief_yaml_generates_valid_blockout_spec():
    spec = generate_blockout(
        BRIEF,
        use_llm=False,
        env_file=NO_ENV,
    )
    plan = blockout.plan_blockout(spec)
    assert plan.title
    assert plan.source == "template"
    assert plan.density in ("Simple", "Medium", "Detailed")


def test_blockout_plan_only_cli_writes_json(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "renders" / "scripts" / "blockout.py"),
            "--description",
            "Studio graybox of a wall hook on a plaster wall",
            "--density",
            "Simple",
            "--offline",
            "--plan-only",
            "--out",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr[-1500:]
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["objects"]
    assert "camera" in data


@pytest.mark.skipif(
    os.environ.get("RENDERS_SKIP_BLENDER") == "1" or shutil.which(BLENDER) is None,
    reason="Blender not available",
)
def test_headless_blender_blockout_build_and_save(tmp_path):
    out = tmp_path / "blockout"
    cmd = [
        BLENDER,
        "-b",
        "--factory-startup",
        "-P",
        str(REPO_ROOT / "renders" / "scripts" / "blockout.py"),
        "--",
        "--brief",
        str(BRIEF),
        "--offline",
        "--resolution",
        "160x120",
        "--samples",
        "4",
        "--out",
        str(out),
        "--save-blend",
    ]
    env = dict(os.environ)
    env.setdefault("RENDERS_DISABLE_OCIO_FIX", "1")
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=300)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]

    blends = list(out.glob("*.blend"))
    pngs = list(out.glob("*-render.png"))
    json_files = list(out.glob("*.json"))
    assert blends, "expected a saved blockout .blend"
    assert blends[0].stat().st_size > 4096
    assert pngs and pngs[0].stat().st_size > 1024
    assert json_files
    payload = json.loads(json_files[0].read_text(encoding="utf-8"))
    assert payload["blender"]["objects"] > 0
    assert payload["blender"]["camera"]
    assert payload["blender"]["lights"]
    assert payload["blender"]["props"], "studio hero brief should place library props"


def test_plan_blockout_places_library_props_for_environment():
    spec = generate_blockout(BRIEF, use_llm=False, env_file=NO_ENV)
    plan = blockout.plan_blockout(spec)
    assets = {p["asset"] for p in plan.placements}
    assert assets, "expected planned props for the studio_clean environment"
    assert assets <= {p["id"] for p in __import__("renders.stage.placement", fromlist=["load_asset_catalogue"]).load_asset_catalogue()}
    assert all(p["source"] == "planned" for p in plan.placements)
    again = blockout.plan_blockout(spec)
    assert again.placements == plan.placements, "prop placement must be deterministic"
    assert blockout.plan_blockout(spec, props=False).placements == []


def test_explicit_placement_wins_over_automatic_props():
    spec = _offline_spec()
    spec.environment = "homelab_pc"
    spec.placements = [{"asset": "desk", "location": [1.5, 0.5, 0.0], "scale": 1.0}]
    plan = blockout.plan_blockout(spec)
    explicit = [p for p in plan.placements if p["source"] == "explicit"]
    assert len(explicit) == 1
    assert explicit[0]["asset"] == "desk"
    assert explicit[0]["location"] == [1.5, 0.5, 0.0]
    assert explicit[0]["scale"] == 1.0


def test_blockout_cli_no_props_flag(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "renders" / "scripts" / "blockout.py"),
            "--brief",
            str(BRIEF),
            "--offline",
            "--plan-only",
            "--no-props",
            "--out",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr[-1500:]
    data = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert data["placements"] == []
