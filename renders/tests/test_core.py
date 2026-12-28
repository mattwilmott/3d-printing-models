"""Unit tests for the pure-Python render pipeline core (no Blender needed)."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.materials import presets  # noqa: E402
from renders.scenes.registry import SCENES, STYLES, get_scene_spec  # noqa: E402
from renders.scripts import camera  # noqa: E402
from renders.scripts.manifest import (  # noqa: E402
    ManifestError,
    load_manifest,
    validate_manifest,
)
from renders.scripts.stl import STLParseError, parse_stl  # noqa: E402

CONFIG = REPO_ROOT / "renders" / "config.yaml"


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


def test_manifest_loads_and_validates():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    assert manifest.model_ids() == [
        "5-drive-nas-enclosure",
        "mi50-blower-fan",
        "optiplex-power-brick",
        "wall-hook",
    ]
    assert validate_manifest(manifest) == []
    assert manifest.defaults["material"] == "petg"
    assert "preview" in manifest.tiers and "final" in manifest.tiers
    assert manifest.tiers["final"]["samples"] >= manifest.tiers["preview"]["samples"]


def test_manifest_resolves_each_model_primary_stl():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    for model in manifest.models:
        part = model.primary_part()
        path = model.resolve_path(part, manifest.models_root)
        assert path.is_file(), f"missing STL for {model.id}: {path}"
        assert path.suffix.lower() == ".stl"


def test_manifest_selectors_accept_ids_folders_and_all():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    assert [m.id for m in manifest.select_models("wall-hook")] == ["wall-hook"]
    assert [m.id for m in manifest.select_models("WallHook")] == ["wall-hook"]
    assert [m.id for m in manifest.select_models(["wall-hook,mi50-blower-fan"])] == ["wall-hook", "mi50-blower-fan"]
    assert len(manifest.select_models("all")) == 4
    with pytest.raises(KeyError):
        manifest.select_models("no-such-model")
    nas = manifest.model("5-drive-nas-enclosure")
    assert nas.primary_part().id == "Drive_Cage_-_V2"
    assert [p.id for p in manifest.select_parts(nas, "all")] == [
        "Drive_Cage_-_V2", "Caddy_-_V1", "Fan_Mount_V1"
    ]


def test_validate_manifest_flags_broken_references(tmp_path):
    raw = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw["models"][0]["material"] = "unobtainium"
    raw["models"][0]["scenes"].append("mars_surface")
    raw["models"][0]["curated"].append({"scene": "studio_clean", "angle": "underneath"})
    raw["models"][1]["parts"][0]["file"] = "missing.stl"
    raw["models"][2]["printers"] = ["bambulab_p2s"]  # scene needs elegoo printer
    broken = tmp_path / "broken.yaml"
    broken.write_text(yaml.safe_dump(raw), encoding="utf-8")
    manifest = load_manifest(broken, repo_root=REPO_ROOT)
    errors = validate_manifest(manifest, check_files=True, check_stl=False)
    joined = "\n".join(errors)
    assert "unknown material preset 'unobtainium'" in joined
    assert "unknown scene 'mars_surface'" in joined
    assert "curated angle 'underneath' is unknown" in joined
    assert "STL missing" in joined
    assert "needs printer 'elegoo_centauri_carbon'" in joined


def test_load_manifest_rejects_malformed_document(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("version: [1, 2\n", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(bad, repo_root=REPO_ROOT)
    missing = tmp_path / "missing.yaml"
    with pytest.raises(ManifestError):
        load_manifest(missing, repo_root=REPO_ROOT)


# ---------------------------------------------------------------------------
# STL parsing
# ---------------------------------------------------------------------------


def _write_binary_stl(path: Path, triangles: list[tuple[tuple[float, float, float], ...]]) -> None:
    header = b"pytest binary stl".ljust(80, b" ")
    body = bytearray(struct.pack("<I", len(triangles)))
    for tri in triangles:
        body += struct.pack("<3f", 0.0, 0.0, 1.0)
        for v in tri:
            body += struct.pack("<3f", *v)
        body += struct.pack("<H", 0)
    path.write_bytes(header + bytes(body))


def test_parse_binary_stl_measures_box(tmp_path):
    # Unit cube from 12 triangles, scaled 2x2x3 at offset (10, 20, 30).
    x0, y0, z0, x1, y1, z1 = 10.0, 20.0, 30.0, 12.0, 22.0, 33.0
    # Outward-facing windings (counter-clockwise seen from outside).
    faces = [
        ((x0, y0, z0), (x1, y1, z0), (x1, y0, z0)),
        ((x0, y0, z0), (x0, y1, z0), (x1, y1, z0)),
        ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1)),
        ((x0, y0, z1), (x1, y1, z1), (x0, y1, z1)),
        ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
        ((x0, y0, z0), (x0, y1, z1), (x0, y1, z0)),
        ((x1, y0, z0), (x1, y1, z1), (x1, y0, z1)),
        ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1)),
        ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1)),
        ((x0, y0, z0), (x1, y0, z1), (x0, y0, z1)),
        ((x0, y1, z0), (x1, y1, z1), (x1, y1, z0)),
        ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1)),
    ]
    path = tmp_path / "box.stl"
    _write_binary_stl(path, faces)
    stats = parse_stl(path)
    assert stats.format == "binary"
    assert stats.triangles == 12
    assert stats.size == (2.0, 2.0, 3.0)
    assert stats.center == (11.0, 21.0, 31.5)
    assert math.isclose(stats.volume, 12.0, rel_tol=1e-4)
    assert math.isclose(stats.surface_area, 2 * (2 * 2 + 2 * 3 + 2 * 3), rel_tol=1e-3)
    assert stats.as_dict()["size"] == [2.0, 2.0, 3.0]


def test_parse_ascii_stl(tmp_path):
    text = """solid test
facet normal 0 0 1
  outer loop
    vertex 0 0 0
    vertex 1 0 0
    vertex 0 2 0
  endloop
endfacet
facet normal 0 0 1
  outer loop
    vertex 0 0 0
    vertex 0 2 0
    vertex 0 0 3
  endloop
endfacet
endsolid test
"""
    path = tmp_path / "ascii.stl"
    path.write_text(text, encoding="utf-8")
    stats = parse_stl(path)
    assert stats.format == "ascii"
    assert stats.triangles == 2
    assert stats.size == (1.0, 2.0, 3.0)
    assert stats.center == (0.5, 1.0, 1.5)


def test_parse_stl_rejects_garbage(tmp_path):
    bad = tmp_path / "bad.stl"
    bad.write_bytes(b"not an stl at all")
    with pytest.raises(STLParseError):
        parse_stl(bad)
    with pytest.raises(STLParseError):
        parse_stl(tmp_path / "does-not-exist.stl")


def test_repository_stl_dimensions():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    hook = manifest.model("wall-hook").resolve_path(manifest.model("wall-hook").primary_part(), manifest.models_root)
    stats = parse_stl(hook)
    assert stats.size == (32.0, 15.0, 57.0)
    assert stats.triangles == 8760
    for model in manifest.models:
        for part in model.parts:
            stats = parse_stl(model.resolve_path(part, manifest.models_root))
            assert stats.triangles > 0
            assert stats.max_dimension > 10.0  # millimetre-scale model


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def test_material_presets_and_colour_helpers():
    assert presets.validate_presets() == []
    assert set(presets.PRESETS) >= {"petg", "petg_hs_matte", "petg_cf", "pla", "pla_silk", "tpu"}
    for name in presets.PRESETS:
        assert {"roughness", "metallic"} <= set(presets.PRESETS[name])
    assert presets.is_hex_colour("#D9D4C7")
    assert not presets.is_hex_colour("D9D4C7")
    assert not presets.is_hex_colour("#GGGGGG")
    assert presets.hex_to_rgb("#FFFFFF") == (1.0, 1.0, 1.0)
    assert presets.hex_to_rgb("#000000") == (0.0, 0.0, 0.0)
    assert math.isclose(presets.srgb_to_linear(0.5), 0.21404114, rel_tol=1e-4)
    rgba = presets.hex_to_linear_rgba("#FFFFFF")
    assert len(rgba) == 4 and all(math.isclose(c, 1.0) for c in rgba)


# ---------------------------------------------------------------------------
# Camera maths
# ---------------------------------------------------------------------------


def test_camera_angle_presets():
    assert set(camera.ANGLE_PRESETS) >= {"three_quarter", "front", "side", "rear", "top", "detail"}
    assert camera.angle_orbit("three_quarter") == (38.0, 24.0)
    with pytest.raises(KeyError):
        camera.angle_orbit("wormseye")


def test_orbit_position_and_framing():
    pos = camera.orbit_position((0.0, 0.0, 0.0), 2.0, 0.0, 0.0)
    assert pos == pytest.approx((0.0, -2.0, 0.0), abs=1e-9)
    pos = camera.orbit_position((0.0, 0.0, 0.0), 2.0, 90.0, 0.0)
    assert pos == pytest.approx((2.0, 0.0, 0.0), abs=1e-9)
    pos = camera.orbit_position((0.0, 0.0, 0.0), 2.0, 0.0, 90.0)
    assert pos == pytest.approx((0.0, 0.0, 2.0), abs=1e-9)
    near = camera.framing_distance((0.1, 0.1, 0.1), lens_mm=50.0, aspect=4 / 3)
    far = camera.framing_distance((1.0, 1.0, 1.0), lens_mm=50.0, aspect=4 / 3)
    assert far > near > 0
    tighter = camera.framing_distance((1.0, 1.0, 1.0), lens_mm=50.0, aspect=4 / 3, margin=1.0)
    looser = camera.framing_distance((1.0, 1.0, 1.0), lens_mm=50.0, aspect=4 / 3, margin=2.0)
    assert looser > tighter


def test_look_at_euler_points_camera_at_target():
    loc = (0.0, -3.0, 1.0)
    target = (0.0, 0.0, 1.0)
    euler = camera.look_at_euler(loc, target)
    # A camera looks down its local -Z axis with +Y up. Rotating (0,0,-1) by the
    # euler must point from loc to target (normalised +Y here).
    rx, ry, rz = euler
    # Rotation about Z (rz) does not affect the forward vector here, but must be finite.
    assert all(math.isfinite(v) for v in euler)
    # Expected: camera pitched 90 deg about X to look horizontally along +Y.
    assert math.isclose(rx, math.pi / 2, abs_tol=1e-6)
    assert math.isclose(ry, 0.0, abs_tol=1e-6)
    assert math.isclose(rz, 0.0, abs_tol=1e-6)


def test_look_at_matrix_orthonormal():
    m = camera.look_at_matrix((1.0, -2.0, 1.5), (0.0, 0.0, 0.5))
    assert len(m) == 3 and all(len(row) == 3 for row in m)
    # Columns are orthonormal.
    cols = [[m[r][c] for r in range(3)] for c in range(3)]
    for i in range(3):
        for j in range(3):
            dot = sum(cols[i][k] * cols[j][k] for k in range(3))
            assert math.isclose(dot, 1.0 if i == j else 0.0, abs_tol=1e-6)


def test_deterministic_seed_and_resolution_parsing():
    assert camera.deterministic_seed(20260701, "wall-hook", "studio_clean") == camera.deterministic_seed(
        20260701, "wall-hook", "studio_clean"
    )
    assert camera.deterministic_seed(20260701, "a") != camera.deterministic_seed(20260701, "b")
    assert 0 <= camera.deterministic_seed(1, "x") < 2**32
    assert camera.parse_resolution("1920x1440") == (1920, 1440)
    assert camera.parse_resolution([960, 720]) == (960, 720)
    assert camera.parse_resolution("640X480") == (640, 480)
    with pytest.raises(ValueError):
        camera.parse_resolution("abc")
    with pytest.raises(ValueError):
        camera.parse_resolution("0x10")


# ---------------------------------------------------------------------------
# Scene registry
# ---------------------------------------------------------------------------


def test_scene_registry_has_expected_scenes_and_modules():
    expected = {
        "studio_clean", "floating", "build_plate",
        "printer_interior_bambulab_p2s", "printer_interior_elegoo_centauri_carbon",
        "lifelike_bench", "homelab_pc", "home_office", "office", "server_room",
        "engine_bay", "car_dashboard_patrol", "car_dashboard_forester",
        "loungeroom", "bathroom", "laundry", "bedroom", "kids_bedroom", "play_room", "garage",
        "outdoor_backyard", "outdoor_beach", "outdoor_golf_course", "outdoor_racetrack",
        "outdoor_pool", "outdoor_garden_shed", "outdoor_seating_area", "outdoor_driveway",
    }
    assert set(SCENES) == expected
    assert set(STYLES) == {"clean", "printer", "lifelike", "household", "outdoor"}
    for name, spec in SCENES.items():
        assert spec.style in STYLES
        path = REPO_ROOT / (spec.module.replace(".", "/") + ".py")
        assert path.is_file(), f"scene module missing for {name}: {path}"
        assert spec.description
    patrol = get_scene_spec("car_dashboard_patrol")
    forester = get_scene_spec("car_dashboard_forester")
    assert patrol.params["theme"] == "patrol"
    assert forester.params["theme"] == "forester"
    assert get_scene_spec("printer_interior_bambulab_p2s").params["printer"] == "bambulab_p2s"
    with pytest.raises(KeyError):
        get_scene_spec("nope")


def test_validate_assets_cli_reports_ok():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "validate_assets.py"), "--json"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert len(report["models"]) == 4
    assert len(report["scenes"]) == 28
    for model in report["models"]:
        for part in model["parts"]:
            assert part["exists"] and part["triangles"] > 0


def test_validate_assets_cli_fails_on_bad_manifest(tmp_path):
    raw = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw["models"][0]["scenes"].append("does_not_exist")
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(raw), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "validate_assets.py"), "--manifest", str(bad)],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 1
    assert "does_not_exist" in proc.stderr


# ---------------------------------------------------------------------------
# Render job planning + render tooling (no Blender execution)
# ---------------------------------------------------------------------------


def _import_render_model():
    from renders.scripts import render_model

    return render_model


def test_render_job_planning_defaults_and_output_paths():
    rm = _import_render_model()
    parser = rm.build_parser()
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    args = parser.parse_args(["--model", "wall-hook", "--scene", "studio_clean", "--angles", "three_quarter,front"])
    jobs = rm.resolve_jobs(args, manifest)
    assert len(jobs) == 2
    assert {j.angle for j in jobs} == {"three_quarter", "front"}
    assert jobs[0].style == "clean"
    assert jobs[0].tier == "preview"
    assert (jobs[0].resolution, jobs[0].samples) == ((960, 720), 24)
    for job in jobs:
        rel = job.output.relative_to(REPO_ROOT / "renders" / "out")
        assert rel.parts == ("wall-hook", "WallHook-Hook", "studio_clean", f"{job.angle}.png")


def test_resolve_jobs_filters_styles_tiers_and_overrides():
    rm = _import_render_model()
    parser = rm.build_parser()
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    args = parser.parse_args([
        "--model", "5-drive-nas-enclosure",
        "--style", "clean,printer",
        "--tier", "final",
        "--angles", "three_quarter",
        "--samples", "8",
        "--resolution", "320x240",
        "--out", "/tmp/custom_out",
    ])
    jobs = rm.resolve_jobs(args, manifest)
    scenes = {j.scene for j in jobs}
    assert scenes == {"studio_clean", "floating", "build_plate", "printer_interior_bambulab_p2s",
                      "printer_interior_elegoo_centauri_carbon"}
    for job in jobs:
        assert job.tier == "final"
        assert (job.resolution, job.samples) == ((320, 240), 8)
        assert str(job.output).startswith("/tmp/custom_out/")
    args2 = parser.parse_args(["--model", "all", "--angles", "all", "--resolution", "480"])
    jobs2 = rm.resolve_jobs(args2, manifest)
    assert jobs2 and all(j.resolution[0] == 480 for j in jobs2)
    permitted = {a for m in manifest.models for a in m.angles}
    assert {j.angle for j in jobs2} == permitted


def test_resolve_jobs_rejects_unknown_selections():
    rm = _import_render_model()
    parser = rm.build_parser()
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    from renders.scripts.manifest import ManifestError

    with pytest.raises(ManifestError):
        rm.resolve_jobs(parser.parse_args(["--model", "wall-hook", "--scene", "offworld"]), manifest)
    with pytest.raises(ManifestError):
        rm.resolve_jobs(parser.parse_args(["--model", "wall-hook", "--angles", "bottom"]), manifest)
    with pytest.raises(ManifestError):
        rm.resolve_jobs(parser.parse_args(["--model", "wall-hook", "--style", "vaporwave"]), manifest)
    with pytest.raises(ManifestError):
        rm.resolve_jobs(parser.parse_args(["--model", "wall-hook", "--part", "Fan_Mount_V1"]), manifest)
    # Scene not listed on the selected model matches no jobs rather than raising.
    jobs = rm.resolve_jobs(parser.parse_args(["--model", "wall-hook", "--scene", "printer_interior_elegoo_centauri_carbon"]), manifest)
    assert jobs == []


def test_render_model_dry_run_cli(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "render_model.py"),
         "--model", "wall-hook", "--scene", "studio_clean", "--angles", "front",
         "--tier", "preview", "--out", str(tmp_path), "--dry-run"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip().startswith("{")]
    assert len(lines) == 1
    job = lines[0]
    assert job["model"] == "wall-hook"
    assert job["scene"] == "studio_clean"
    assert job["style"] == "clean"
    assert job["resolution"] == [960, 720]
    assert job["samples"] == 24
    assert job["stl"].endswith("WallHook-Hook.stl")


# ---------------------------------------------------------------------------
# Render validation, gallery and contact sheets
# ---------------------------------------------------------------------------


def _make_png(path: Path, width: int = 8, height: int = 6, colour=(120, 130, 140)) -> None:
    from PIL import Image

    Image.new("RGB", (width, height), colour).save(path, "PNG")


def _fake_render(out_root: Path, manifest, model_id: str, scene: str, angle: str, *, part=None,
                 width: int = 64, height: int = 48, tier: str = "preview") -> Path:
    from renders.scripts.validate_renders import REQUIRED_SIDECAR_KEYS  # noqa: F401

    model = manifest.model(model_id)
    part_obj = model.part(part) if part else model.primary_part()
    spec = SCENES[scene]
    png = out_root / model.id / part_obj.id / scene / f"{angle}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    # Gradient so content checks see non-zero std as well.
    from PIL import Image

    import random

    rng = random.Random(42)
    im = Image.new("RGB", (width, height), (40, 50, 60))
    px = im.load()
    for x in range(width):
        for y in range(height):
            px[x, y] = (rng.randrange(20, 220), rng.randrange(20, 220), rng.randrange(20, 220))
    im.save(png, "PNG")
    sidecar = {
        "schema_version": 1,
        "model": model.id,
        "model_name": model.name,
        "part": part_obj.id,
        "part_name": part_obj.name,
        "stl": part_obj.file,
        "style": spec.style,
        "scene": scene,
        "angle": angle,
        "tier": tier,
        "commit": "0" * 40,
        "resolution": [width, height],
        "samples": 4,
        "seed": 1,
        "engine": "CYCLES",
        "settings": {"engine": "CYCLES", "view_transform": "AgX"},
    }
    png.with_suffix(".json").write_text(json.dumps(sidecar, indent=2), encoding="utf-8")
    return png


def test_validate_renders_out_and_gallery(tmp_path):
    from renders.scripts.gallery import discover, promote
    from renders.scripts.validate_renders import validate_tree

    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    out_root = tmp_path / "out"
    gallery_root = tmp_path / "gallery"
    _fake_render(out_root, manifest, "wall-hook", "studio_clean", "three_quarter")
    _fake_render(out_root, manifest, "wall-hook", "studio_clean", "front")
    _fake_render(out_root, manifest, "5-drive-nas-enclosure", "homelab_pc", "three_quarter")
    _fake_render(out_root, manifest, "5-drive-nas-enclosure", "homelab_pc", "front", part="Caddy_-_V1")

    report = validate_tree(out_root, layout="out", check_content=True)
    assert report["ok"], report["errors"]
    assert report["count"] == 4
    assert all(r["stats"]["std"] > 1.0 for r in report["renders"])

    entries = discover(manifest, out_root, gallery_root, curated_only=True)
    curated_rel = {str(e.dest_png.relative_to(gallery_root)) for e in entries}
    assert curated_rel == {
        "wall-hook/clean/studio_clean-three_quarter.png",
        "5-drive-nas-enclosure/lifelike/homelab_pc-three_quarter.png",
    }
    all_entries = discover(manifest, out_root, gallery_root, curated_only=False)
    assert len(all_entries) == 4
    for entry in all_entries:
        promote(entry, manifest, out_root=out_root, gallery_root=gallery_root)

    gal_report = validate_tree(gallery_root, layout="gallery", check_content=True)
    assert gal_report["ok"], gal_report["errors"]
    assert gal_report["count"] == 4
    caddy = json.loads((gallery_root / "5-drive-nas-enclosure" / "Caddy_-_V1" / "lifelike" / "homelab_pc-front.json").read_text())
    assert caddy["gallery"]["primary_part"] is False
    assert caddy["gallery"]["curated"] is False
    assert len(caddy["gallery"]["sha256"]) == 64


def test_validate_renders_detects_problems(tmp_path):
    from renders.scripts.validate_renders import validate_tree

    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    out_root = tmp_path / "out"
    png = _fake_render(out_root, manifest, "wall-hook", "studio_clean", "three_quarter")
    # Missing sidecar.
    png.with_suffix(".json").unlink()
    report = validate_tree(out_root, layout="out")
    assert not report["ok"]
    assert any("missing metadata sidecar" in e for e in report["errors"])

    # Wrong resolution in sidecar + unknown scene.
    png2 = _fake_render(out_root, manifest, "wall-hook", "studio_clean", "front")
    sc = json.loads(png2.with_suffix(".json").read_text())
    sc["resolution"] = [999, 999]
    sc["scene"] = "atlantis"
    png2.with_suffix(".json").write_text(json.dumps(sc))
    report = validate_tree(out_root, layout="out")
    assert any("!= PNG dimensions" in e for e in report["errors"])
    assert any("unknown scene" in e for e in report["errors"])

    # Blank image caught by content check; corrupt PNG caught by header check.
    blank_root = tmp_path / "blank"
    blank_png = _fake_render(blank_root, manifest, "wall-hook", "studio_clean", "three_quarter")
    from PIL import Image

    Image.new("RGB", (64, 48), (0, 0, 0)).save(blank_png, "PNG")
    report = validate_tree(blank_root, layout="out", check_content=True)
    assert any("blank" in e or "black" in e for e in report["errors"])

    corrupt_root = tmp_path / "corrupt"
    corrupt_png = _fake_render(corrupt_root, manifest, "wall-hook", "studio_clean", "three_quarter")
    corrupt_png.write_bytes(b"not a png" * 200)
    report = validate_tree(corrupt_root, layout="out")
    assert any("not a valid PNG" in e for e in report["errors"])

    # Missing / empty tree.
    assert validate_tree(tmp_path / "nope", layout="out")["ok"] is False
    empty = tmp_path / "empty"
    empty.mkdir()
    assert validate_tree(empty, layout="out")["ok"] is False


def test_gallery_cli_curated_and_contact_sheets(tmp_path):
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    out_root = tmp_path / "out"
    _fake_render(out_root, manifest, "wall-hook", "studio_clean", "three_quarter")
    _fake_render(out_root, manifest, "wall-hook", "studio_clean", "front")
    _fake_render(out_root, manifest, "mi50-blower-fan", "studio_clean", "three_quarter")
    gallery_root = tmp_path / "gallery"

    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "gallery.py"),
         "--from", str(out_root), "--to", str(gallery_root), "--curated", "--json"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["ok"] is True
    assert len(summary["promoted"]) == 2
    assert (gallery_root / "wall-hook" / "clean" / "studio_clean-three_quarter.png").is_file()
    assert not (gallery_root / "wall-hook" / "clean" / "studio_clean-front.png").exists()

    styles = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "gallery.py"),
         "--from", str(out_root), "--to", str(gallery_root), "--style", "lifelike", "--dry-run", "--json"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert styles.returncode == 1  # no lifelike renders present

    sheets_dir = tmp_path / "sheets"
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "build_contact_sheet.py"),
         "--src", str(gallery_root), "--out", str(sheets_dir), "--group", "model", "--json"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    names = {Path(s["sheet"]).name for s in result["sheets"]}
    assert names == {"wall-hook.png", "mi50-blower-fan.png"}
    for sheet in result["sheets"]:
        assert Path(sheet["sheet"]).stat().st_size > 0


def test_validate_renders_cli_on_out_tree(tmp_path):
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    out_root = tmp_path / "out"
    _fake_render(out_root, manifest, "optiplex-power-brick", "studio_clean", "three_quarter")
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "validate_renders.py"),
         "--out", str(out_root), "--check-content"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
