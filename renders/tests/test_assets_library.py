"""Tests for the procedural CC0 prop library, placement planner and PBR fetch catalogue."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.scripts import fetch_pbr_assets  # noqa: E402
from renders.stage import placement  # noqa: E402

PROPS_DIR = REPO_ROOT / "renders" / "assets" / "props"
MANIFEST = PROPS_DIR / "manifest.yaml"


def _glb_json(path: Path) -> dict:
    data = path.read_bytes()
    magic, version, length = struct.unpack("<III", data[:12])
    assert magic == 0x46546C67, "not a GLB file"
    assert version == 2
    chunk_len, chunk_type = struct.unpack("<II", data[12:20])
    assert chunk_type == 0x4E4F534A  # JSON
    import json

    return json.loads(data[20 : 20 + chunk_len])


def test_props_manifest_is_valid_and_complete():
    result = placement.validate_props_manifest(MANIFEST)
    assert result["ok"], result["errors"]
    assert result["props"] >= 20
    assert result["bytes"] > 0

    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["defaults"]["licence"] == "CC0-1.0"
    ids = [p["id"] for p in manifest["props"]]
    assert len(ids) == len(set(ids))
    for prop in manifest["props"]:
        assert prop["category"]
        assert prop["tags"], f"{prop['id']} has no tags"
        assert prop["description"]
        assert prop["bounds"]["size_m"] == [
            round(prop["bounds"]["max_m"][i] - prop["bounds"]["min_m"][i], 3)
            for i in range(3)
        ] or all(
            abs((prop["bounds"]["max_m"][i] - prop["bounds"]["min_m"][i]) - prop["bounds"]["size_m"][i]) < 0.01
            for i in range(3)
        )


def test_every_prop_glb_exists_and_parses():
    manifest = placement.load_props_manifest(MANIFEST)
    for prop in manifest["props"]:
        for entry in prop["files"]:
            path = PROPS_DIR / entry["path"]
            assert path.is_file(), f"missing {path}"
            assert path.stat().st_size > 200
            data = _glb_json(path)
            assert data.get("meshes"), f"{path.name} has no meshes"
            assert data.get("materials"), f"{path.name} has no materials"
            assert data.get("nodes"), f"{path.name} has no nodes"


def test_validate_props_manifest_detects_tampering(tmp_path):
    data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    broken = tmp_path / "manifest.yaml"
    data["props"][0]["files"][0]["sha256"] = "0" * 64
    data["props"][0]["files"][0]["path"] = "../" + str((PROPS_DIR / data["props"][0]["files"][0]["path"]).relative_to(REPO_ROOT)) if False else data["props"][0]["files"][0]["path"]
    broken.write_text(yaml.safe_dump(data), encoding="utf-8")
    # Copy the GLB next to the broken manifest so file lookup succeeds.
    import shutil

    for prop in data["props"]:
        for entry in prop["files"]:
            src = PROPS_DIR / entry["path"]
            dest = tmp_path / entry["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy2(src, dest)
    result = placement.validate_props_manifest(broken, check_files=True, check_hashes=True)
    assert not result["ok"]
    assert any("sha256 mismatch" in err for err in result["errors"])


def test_asset_catalogue_contains_required_fields():
    catalogue = placement.load_asset_catalogue()
    assert len(catalogue) >= 20
    for prop in catalogue:
        for key in ("id", "name", "category", "tags", "description", "file", "path", "format", "files", "placement", "licence", "source", "bounds"):
            assert key in prop, f"{prop.get('id')} missing {key}"
        assert prop["licence"] == "CC0-1.0"
        assert Path(prop["path"]).is_file()
        assert prop["source"].startswith("procedural:")


def test_select_assets_is_deterministic_and_filtered():
    first = placement.select_assets(categories=["studio"], seed=7, max_count=5)
    second = placement.select_assets(categories=["studio"], seed=7, max_count=5)
    assert [p["id"] for p in first] == [p["id"] for p in second]
    assert first
    assert all(p["category"] == "studio" for p in first)

    # Different seeds may reorder but must stay within the category.
    other = placement.select_assets(categories=["studio"], seed=99, max_count=5)
    assert all(p["category"] == "studio" for p in other)

    explicit = placement.select_assets(ids=["desk", "server_rack"])
    assert [p["id"] for p in explicit] == ["desk", "server_rack"]

    tagged = placement.select_assets(tags=["homelab", "server"], max_count=4)
    assert tagged and all(p["category"] in ("homelab", "furniture", "studio", "decor", "garage", "household", "outdoor") for p in tagged)
    assert any(p["id"] == "server_rack" for p in tagged)


def test_plan_placements_avoids_subject_and_is_non_overlapping():
    catalogue = placement.load_asset_catalogue()
    chosen = placement.select_assets(ids=["desk", "monitor", "server_rack", "plant"], catalogue=catalogue)
    placements = placement.plan_placements(chosen, subject_radius=0.6, seed=3)
    assert placements
    by_id = {p["id"]: p for p in chosen}
    for item in placements:
        assert item["asset"] in by_id
        assert len(item["location"]) == 3
        assert all(isinstance(v, (int, float)) for v in item["location"])
        if not by_id[item["asset"]].get("placement", {}).get("wall_mount"):
            dist = (item["location"][0] ** 2 + item["location"][1] ** 2) ** 0.5
            assert dist >= 0.6, f"{item['asset']} overlaps the subject"
    # Same inputs => identical plan.
    again = placement.plan_placements(chosen, subject_radius=0.6, seed=3)
    assert [p["location"] for p in placements] == [p["location"] for p in again]


def test_explicit_placements_take_precedence():
    chosen = placement.select_assets(ids=["desk", "plant"])
    explicit = [{"asset": "plant", "location": [2.0, 1.5, 0.0], "rotation_deg": [0, 0, 45], "scale": 1.2}]
    placements = placement.plan_placements(chosen, subject_radius=0.5, explicit_placements=explicit, seed=1)
    plant = next(p for p in placements if p["asset"] == "plant")
    assert plant["location"] == [2.0, 1.5, 0.0]
    assert plant["source"] == "explicit"
    assert abs(plant["scale"] - 1.2) < 1e-6


def test_wall_mounted_props_are_pinned_behind_subject():
    chosen = placement.select_assets(ids=["wall_shelf"])
    placements = placement.plan_placements(chosen, subject_radius=0.5, wall_y=1.9, seed=2)
    shelf = next(p for p in placements if p["asset"] == "wall_shelf")
    assert shelf["location"][1] == pytest.approx(1.9)
    assert shelf["wall_mount"] is True


def test_placement_for_scene_returns_planned_places_deterministically():
    first = placement.placement_for_scene("studio_clean", seed=5)
    second = placement.placement_for_scene("studio_clean", seed=5)
    assert [p["asset"] for p in first] == [p["asset"] for p in second]
    assert first and all("location" in p for p in first)

    homelab = placement.placement_for_scene("homelab_pc", seed=5, max_props=3)
    assert homelab
    ids = {p["asset"] for p in homelab}
    assert ids & {"server_rack", "pc_case", "cable_tray", "desk", "monitor", "shelf", "plant"}


def test_scene_prop_query_known_and_fallback():
    query = placement.scene_prop_query("studio_clean")
    assert query.get("ids") == ["studio_softbox"]
    fallback = placement.scene_prop_query("totally_unknown_scene", "outdoor")
    assert fallback["categories"] == ["outdoor"]
    assert fallback["max_props"] >= 1


def test_fetch_catalog_is_cc0_only_and_pairs_with_vendored_manifests():
    assert fetch_pbr_assets.CATALOG
    keys = set()
    for entry in fetch_pbr_assets.CATALOG:
        assert entry.license == "CC0-1.0", f"{entry.key} is not CC0"
        assert entry.source in ("Poly Haven", "ambientCG")
        assert entry.key not in keys
        keys.add(entry.key)
        assert entry.kind in ("pbr", "hdri")
        assert entry.asset_id

    pbr_manifest = yaml.safe_load((REPO_ROOT / "renders" / "assets" / "pbr" / "manifest.yaml").read_text(encoding="utf-8"))
    hdri_manifest = yaml.safe_load((REPO_ROOT / "renders" / "assets" / "hdri" / "manifest.yaml").read_text(encoding="utf-8"))
    catalog_pbr = {e.key for e in fetch_pbr_assets.CATALOG if e.kind == "pbr"}
    catalog_hdri = {e.key for e in fetch_pbr_assets.CATALOG if e.kind == "hdri"}
    for key in catalog_pbr:
        assert key in pbr_manifest["families"], f"catalog PBR {key} not vendored in manifest"
    for key in catalog_hdri:
        assert key in hdri_manifest["hdris"], f"catalog HDRI {key} not vendored in manifest"


def test_fetch_verify_passes_for_vendored_assets():
    result = fetch_pbr_assets.verify_assets(fetch_pbr_assets.DEFAULT_ASSETS_ROOT)
    assert result["ok"], result["errors"]
    assert result["checked"] > 100


def test_fetch_dry_run_makes_no_changes():
    before = sorted(str(p.relative_to(REPO_ROOT)) for p in (REPO_ROOT / "renders" / "assets").rglob("*") if p.is_file())
    result = fetch_pbr_assets.fetch_all(dry_run=True)
    assert result["ok"] and result["dry_run"]
    assert all(report["dry_run"] for report in result["entries"])
    after = sorted(str(p.relative_to(REPO_ROOT)) for p in (REPO_ROOT / "renders" / "assets").rglob("*") if p.is_file())
    assert before == after


def test_fetch_refuses_non_cc0(monkeypatch, tmp_path):
    bad = fetch_pbr_assets.CatalogEntry(
        key="nope",
        kind="pbr",
        source="ambientCG",
        asset_id="Foo",
        label="Bad",
        description="non-cc0 test",
        license="CC-BY-4.0",
    )
    with pytest.raises(fetch_pbr_assets.FetchError):
        fetch_pbr_assets._entry_files(bad, timeout=1)
    with pytest.raises(fetch_pbr_assets.FetchError):
        fetch_pbr_assets.fetch_entry(bad, assets_root=tmp_path, timeout=1)


def test_prop_credits_document_procedural_source():
    credits = (PROPS_DIR / "CREDITS.md").read_text(encoding="utf-8")
    assert "CC0" in credits
    assert "procedural" in credits.lower()
    assert "build_props.py" in credits
