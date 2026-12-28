"""Unit tests for the PBR asset layer (pure Python, no Blender required)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.materials import pbr, presets  # noqa: E402
from renders.scripts import camera  # noqa: E402
from renders.scripts.manifest import load_manifest, validate_manifest  # noqa: E402

CONFIG = REPO_ROOT / "renders" / "config.yaml"
ASSETS_ROOT = REPO_ROOT / "renders" / "assets"


def test_asset_manifests_load_and_validate():
    pbr_manifest = pbr.load_pbr_manifest(ASSETS_ROOT)
    for family in pbr.REQUIRED_FAMILIES:
        assert family in pbr_manifest["families"], family
        assert "albedo" in pbr_manifest["families"][family]["maps"]
    hdri_manifest = pbr.load_hdri_manifest(ASSETS_ROOT)
    for key in ("studio_softbox", "overcast_outdoor", "golden_hour_outdoor", "interior"):
        assert key in hdri_manifest["hdris"], key

    report = pbr.validate_asset_manifests(ASSETS_ROOT, verify_hashes=True)
    assert report["ok"], report["errors"]
    assert len(report["families"]) == len(pbr_manifest["families"])
    assert report["total_bytes"] > 0
    assert report["total_bytes"] <= pbr.TOTAL_SIZE_BUDGET_BYTES


def test_assets_available_reports_missing_root(tmp_path):
    ok, problems = pbr.assets_available(tmp_path / "missing")
    assert not ok
    assert problems


def test_validate_asset_manifests_detects_missing_map_and_hash(tmp_path):
    root = tmp_path / "assets"
    shutil.copytree(ASSETS_ROOT, root)
    albedo = next((root / "pbr").glob("*/albedo.jpg"))
    albedo.unlink()
    albedo.with_suffix(".jpg").write_bytes(b"corrupt")
    report = pbr.validate_asset_manifests(root, verify_hashes=True)
    assert not report["ok"]
    assert any("sha256" in e or "size mismatch" in e for e in report["errors"])

    report = pbr.validate_asset_manifests(root, verify_hashes=False)
    assert not report["ok"]
    assert any("missing" in e or "size mismatch" in e for e in report["errors"])


def test_validate_asset_manifests_detects_budget_override(tmp_path, monkeypatch):
    root = tmp_path / "assets"
    shutil.copytree(ASSETS_ROOT, root)
    monkeypatch.setattr(pbr, "TOTAL_SIZE_BUDGET_BYTES", 1024)
    report = pbr.validate_asset_manifests(root, verify_hashes=False)
    assert not report["ok"]
    assert any("exceeds budget" in e for e in report["errors"])


@pytest.mark.parametrize(
    ("tier", "config", "expected"),
    [
        ("final", None, True),
        ("preview", None, False),
        ("final", {"defaults": {"pbr": "off"}}, False),
        ("preview", {"defaults": {"pbr": "always"}}, True),
        ("final", {"defaults": {"pbr": "final"}}, True),
        ("preview", {"defaults": {"pbr": "final"}}, False),
        ("final", {"defaults": {"pbr": True}}, True),
        ("preview", {"defaults": {"pbr": False}}, False),
        ("final", {"defaults": {"pbr": "final"}, "tiers": {"final": {"pbr": False}}}, False),
        ("preview", {"defaults": {"pbr": "off"}, "tiers": {"preview": {"pbr": True}}}, True),
    ],
)
def test_pbr_enabled_for_tier_matrix(tier, config, expected):
    assert pbr.pbr_enabled_for_tier(tier, config) is expected


def test_config_enables_pbr_on_final_only():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    assert manifest.assets_root == (REPO_ROOT / "renders" / "assets").resolve()
    assert pbr.pbr_enabled_for_tier("preview", manifest) is False
    assert pbr.pbr_enabled_for_tier("final", manifest) is True
    assert validate_manifest(manifest) == []


def test_manifest_rejects_bad_pbr_setting(tmp_path):
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    data["defaults"]["pbr"] = "sometimes"
    bad = tmp_path / "config.yaml"
    bad.write_text(yaml.safe_dump(data), encoding="utf-8")
    manifest = load_manifest(bad, repo_root=REPO_ROOT)
    errors = validate_manifest(manifest, check_files=False)
    assert any("pbr" in e for e in errors)


def test_manifest_reports_missing_pbr_manifest(tmp_path):
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    data["assets"]["pbr_manifest"] = "pbr/does-not-exist.yaml"
    bad = tmp_path / "config.yaml"
    bad.write_text(yaml.safe_dump(data), encoding="utf-8")
    manifest = load_manifest(bad, repo_root=REPO_ROOT)
    errors = validate_manifest(manifest, check_files=True)
    assert any("pbr_manifest" in e or "does-not-exist" in e for e in errors)


def test_resolve_family_and_fallback():
    manifest = pbr.load_pbr_manifest(ASSETS_ROOT)
    assert pbr.resolve_family(manifest, "wood")["label"]
    # plastic_matte falls back to plastic when not present as its own family.
    if "plastic_matte" not in manifest["families"]:
        assert pbr.resolve_family(manifest, "plastic_matte") is pbr.resolve_family(manifest, "plastic")
    assert pbr.resolve_family(manifest, "does_not_exist") is None
    assert pbr.resolve_family(None, "wood") is None


def test_final_preset_params_merge_overrides():
    for name in presets.PRESETS:
        base = presets.PRESETS[name]
        params = presets.final_params(name)
        assert params["roughness"] <= base["roughness"] + 1e-9 or "final" in base
        assert "final" not in params
    assert presets.validate_presets() == []


def test_hero_angle_alias_matches_three_quarter():
    assert camera.angle_orbit("hero") == camera.angle_orbit("three_quarter")


def test_validate_assets_cli_reports_pbr_assets():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "renders" / "scripts" / "validate_assets.py"), "--json", "--skip-pbr-hashes"],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    import json

    report = json.loads(proc.stdout)
    assert report["ok"], report["errors"]
    assets = report["pbr_assets"]
    assert assets["ok"]
    assert len(assets["hdris"]) >= 4
