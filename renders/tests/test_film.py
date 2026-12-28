"""Tests for the local film pipeline: YAML validation, state machine, estimates, sanitisation and case studies."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.film import case_study, estimate, sanitize  # noqa: E402
from renders.film.project import (  # noqa: E402
    FilmValidationError,
    load_film_yaml,
    validate_film_yaml,
)
from renders.film.state import (  # noqa: E402
    STAGE_ORDER,
    SUBCOMMAND_STAGE,
    FilmPaths,
    FilmStageError,
    completed_stages,
    empty_state,
    load_state,
    mark_stage,
    require_stages,
    require_subcommand,
    reset_stage,
    save_state,
    stage_complete,
)

DEMO_YAML = REPO_ROOT / "renders" / "film" / "demo.yaml"


def test_demo_film_yaml_loads():
    project = load_film_yaml(DEMO_YAML)
    assert project.project_id == "demo"
    assert project.shot_ids() == ["nas-studio", "nas-homelab", "brick-driveway"]
    for shot in project.shots:
        assert shot.frames >= 1
        assert shot.fps == 24
        assert shot.resolution[0] <= 640
        assert shot.duration == pytest.approx(shot.frames / shot.fps)
        assert shot.model and shot.scene
    data = project.to_dict()
    assert data["shots"][0]["duration_seconds"] == pytest.approx(4 / 24, abs=1e-3)


def test_film_yaml_validation_errors():
    with pytest.raises(FilmValidationError):
        validate_film_yaml({"project": "x"})
    with pytest.raises(FilmValidationError):
        validate_film_yaml({"project": "x", "shots": []})
    with pytest.raises(FilmValidationError):
        validate_film_yaml({"project": "x", "fps": 0, "shots": [{"id": "a", "description": "d"}]})
    with pytest.raises(FilmValidationError):
        validate_film_yaml({"project": "x", "resolution": [0, 10], "shots": [{"id": "a", "description": "d"}]})
    with pytest.raises(FilmValidationError):
        validate_film_yaml(
            {
                "project": "x",
                "shots": [
                    {"id": "same", "description": "one"},
                    {"id": "same", "description": "two"},
                ],
            }
        )
    with pytest.raises(FilmValidationError):
        validate_film_yaml({"project": "x", "shots": [{"id": "a", "description": "d", "frames": 0}]})


def test_film_project_shot_lookup():
    project = validate_film_yaml(
        {
            "project": "mini",
            "title": "Mini",
            "shots": [
                {"id": "one", "description": "first", "frames": 12},
                {"id": "two", "description": "second", "frames": 6},
            ],
        }
    )
    assert project.shot("two").frames == 6
    assert project.shot(None).id == "one"
    with pytest.raises(FilmValidationError):
        project.shot("missing")


def test_state_machine_order_enforced(tmp_path):
    paths = FilmPaths.for_project(tmp_path, "demo")
    paths.ensure_dirs()
    state = load_state(paths)
    assert completed_stages(state) == set()

    with pytest.raises(FilmStageError, match="missing stage"):
        require_subcommand(state, "build-shot")
    require_subcommand(state, "prepare-shot")  # first stage is always allowed

    # Complete stages in order using the canonical subcommand mapping.
    for subcommand in ("prepare-shot", "build-shot", "build-timeline", "render-capture"):
        require_subcommand(state, subcommand)
        mark_stage(paths, state, SUBCOMMAND_STAGE[subcommand], subcommand=subcommand)

    assert {"shot_prepared", "shot_built", "timeline_built", "capture_rendered"} <= completed_stages(state)
    with pytest.raises(FilmStageError):
        require_subcommand(state, "generate")  # upload-capture & composition not done

    reloaded = load_state(paths)
    assert reloaded["completed"].keys() == state["completed"].keys()
    assert reloaded["history"][-1]["stage"] == "capture_rendered"


def test_state_stage_complete_per_shot_and_reset(tmp_path):
    paths = FilmPaths.for_project(tmp_path, "demo")
    paths.ensure_dirs()
    state = empty_state("demo")
    mark_stage(paths, state, "shot_built", subcommand="build-shot", shot_id="nas-studio", details={"frames": 4})
    assert stage_complete(state, "shot_built", shot_id="nas-studio")
    assert not stage_complete(state, "shot_built", shot_id="nas-homelab")
    assert stage_complete(state, "shot_built")
    reset_stage(state, "shot_built")
    assert not stage_complete(state, "shot_built")


def test_require_stages_reports_completed_list():
    state = empty_state("demo")
    mark_stage_state = state["completed"]
    mark_stage_state["shot_prepared"] = {"at": "now", "subcommand": "prepare-shot"}
    with pytest.raises(FilmStageError, match="shot_prepared"):
        require_stages(state, "shot_prepared", "shot_built", action="build-shot")
    assert STAGE_ORDER[0] == "shot_prepared"
    assert STAGE_ORDER[-1] == "case_study_saved"
    assert len(SUBCOMMAND_STAGE) == len(STAGE_ORDER) == 14


def test_film_paths_layout(tmp_path):
    paths = FilmPaths.for_project(tmp_path / "out", "demo")
    assert paths.root == tmp_path / "out" / "film" / "demo"
    assert paths.shot_json("nas-studio") == paths.shots_dir / "nas-studio.json"
    assert paths.shot_blend("nas-studio").suffix == ".blend"
    assert paths.captures_index == tmp_path / "out" / "film" / "captures" / "index.json"
    assert paths.capture_path("s1", "a.png") == paths.captures_dir / "s1" / "a.png"
    paths.ensure_dirs()
    assert paths.state_path.parent.is_dir()
    save_state(paths, empty_state("demo"))
    assert paths.state_path.is_file()


def test_estimate_is_local_zero_spend_and_deterministic():
    shots = [
        {"id": "a", "frames": 120, "resolution": [960, 720], "samples": 16, "tier": "preview"},
        {"id": "b", "frames": 48, "resolution": [1920, 1080], "samples": 64, "tier": "final"},
    ]
    first = estimate.estimate_project(shots)
    second = estimate.estimate_project(shots)
    assert first == second
    assert first["provider"] == "local-estimate"
    assert first["network"] is False
    assert first["spend"] == 0.0
    assert first["currency"] == "AUD"
    assert first["total_frames"] == 168
    assert first["total_render_seconds"] > 0
    assert first["total_cost_aud"] > 0
    assert abs(first["total_cost_aud"] - sum(s["cost_aud"] for s in first["shots"])) < 5e-3
    assert abs(first["total_render_seconds"] - sum(s["render_seconds"] for s in first["shots"])) < 1.0
    assert len(first["shots"]) == 2

    previs = estimate.estimate_project(shots, previs=True)
    assert previs["previs"] is True
    assert all(s["tier"] == "preview" for s in previs["shots"])
    # Forcing previs must not be slower than the preview/final mix.
    assert previs["total_render_seconds"] < first["total_render_seconds"]

    shot = estimate.estimate_shot("a", frames=48, resolution=[1920, 1080], samples=64, tier="final")
    assert shot.seconds_per_frame > 0
    assert shot.cost_aud > 0
    assert shot.tier == "final" and shot.notes


def test_sanitize_string_strips_credentials_paths_and_identifiers():
    raw = (
        "api_key=sk-proj-ABCDEFGHIJKLMNOPQRST12345 Bearer abcdefghijklmnop "
        "hf_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345 "
        "email chris@example.com uuid 123e4567-e89b-12d3-a456-426614174000 "
        "home /home/chris/Projects/3d-printing-models/renders/out/x.png "
        "tmp /tmp/build-123/foo.txt win C:\\Users\\chris\\Desktop\\x.blend "
        "url https://user:hunter2@example.com/repo.git"
    )
    cleaned = sanitize.sanitize_string(raw)
    for secret in (
        "sk-proj-ABCDEFGHIJKLMNOPQRST12345",
        "abcdefghijklmnop",
        "hf_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
        "chris@example.com",
        "123e4567-e89b-12d3-a456-426614174000",
        "/home/chris",
        "/tmp/build-123",
        "hunter2",
        "chris\\Desktop",
    ):
        assert secret not in cleaned, f"leaked {secret}"
    assert sanitize.REDACTED in cleaned
    assert sanitize.PATH_PLACEHOLDER in cleaned
    assert sanitize.find_leaks(raw)


def test_sanitize_structure_and_find_leaks():
    payload = {
        "api_key": "sk-1234567890abcdefghijklmnop",
        "LLM_API_KEY": "secret-value",
        "nested": {
            "password": "hunter2",
            "token": "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
            "note": "see /home/alice/private/file.txt",
            "email": "alice@example.com",
        },
        "ok": "plain text",
        "count": 3,
    }
    cleaned = sanitize.sanitize(payload)
    assert cleaned["api_key"] == sanitize.REDACTED
    assert cleaned["LLM_API_KEY"] == sanitize.REDACTED
    assert cleaned["nested"]["password"] == sanitize.REDACTED
    assert cleaned["nested"]["token"] == sanitize.REDACTED
    assert cleaned["nested"]["email"] == sanitize.REDACTED
    assert "/home/alice" not in cleaned["nested"]["note"]
    assert cleaned["ok"] == "plain text"
    assert cleaned["count"] == 3
    assert sanitize.find_leaks(cleaned) == []

    rel = sanitize.sanitize({"output": "/projects/demo/renders/out/film/demo/export/final.mp4"}, project_root="/projects/demo")
    assert rel["output"] == "renders/out/film/demo/export/final.mp4"


def test_sanitize_is_idempotent():
    raw = "token: ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345 /home/x/y"
    once = sanitize.sanitize_string(raw)
    twice = sanitize.sanitize_string(once)
    assert once == twice


def _fake_project():
    return {
        "project_id": "demo",
        "title": "Demo Film",
        "fps": 24,
        "shots": [
            {"id": "nas-studio", "description": "hero", "frames": 4, "resolution": [160, 120], "samples": 4, "tier": "preview"},
        ],
    }


def test_export_case_study_writes_sanitised_files(tmp_path):
    paths = FilmPaths.for_project(tmp_path, "demo")
    paths.ensure_dirs()
    media_src = tmp_path / "capture.png"
    media_src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    second = tmp_path / "capture.png.copy"
    second.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 64)

    est = estimate.estimate_project([{"id": "nas-studio", "frames": 4, "resolution": [160, 120], "samples": 4}])
    result = case_study.export_case_study(
        paths,
        project=_fake_project(),
        media=[media_src, second],
        estimate=est,
        scene_plan={"scenes": ["studio_clean"]},
        pipeline={"renderer": "cycles"},
        commit="abc1234",
        project_root=tmp_path,
        extra_metadata={
            "api_key": "sk-proj-ABCDEFGHIJKLMNOPQRST12345",
            "home": "/home/matt/Projects/3d-printing-models/renders/out/x.png",
            "contact": "matt@example.com",
        },
    )
    out = paths.case_study_dir
    assert result["sanitised"] is True
    assert (out / "recipe.json").is_file()
    assert (out / "costs.json").is_file()
    assert (out / "manifest.json").is_file()
    assert (out / "README.md").is_file()
    assert len(result["files"]) == 2
    names = {f["name"] for f in result["files"]}
    assert "capture.png" in names
    assert "capture.png.copy" in names or "capture.png-2.copy" in names
    for f in result["files"]:
        assert len(f["sha256"]) == 64
        assert (out / "media" / f["name"]).is_file()

    recipe_text = (out / "recipe.json").read_text(encoding="utf-8")
    for leak in ("sk-proj-", "matt@example.com", "/home/matt"):
        assert leak not in recipe_text
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == case_study.CASE_STUDY_SCHEMA
    assert manifest["project_id"] == "demo"
    assert manifest["costs"]["spend"] == 0.0
    assert manifest["recipe"]["commit"] == "abc1234"
    assert sanitize.find_leaks(manifest) == []


def test_save_case_study_zip_verifies_and_has_no_leaks(tmp_path):
    paths = FilmPaths.for_project(tmp_path, "demo")
    paths.ensure_dirs()
    media_src = tmp_path / "frame.png"
    media_src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"2" * 64)
    case_study.export_case_study(
        paths,
        project=_fake_project(),
        media=[media_src],
        extra_metadata={"api_key": "sk-proj-ABCDEFGHIJKLMNOPQRST12345", "note": "/home/matt/secret"},
    )
    result = case_study.save_case_study_zip(paths)
    assert result["verified"] is True
    assert result["leaks"] == []
    assert result["bytes"] > 0
    assert len(result["sha256"]) == 64
    zip_path = Path(result["zip"])
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    assert {"recipe.json", "costs.json", "manifest.json", "README.md", "media/frame.png"} <= names
    assert all(not n.startswith("/") and ".." not in n for n in names)
    verification = case_study.verify_zip(zip_path)
    assert verification["ok"] is True
    assert verification["leaks"] == []


def test_verify_zip_detects_leaks_and_bad_archives(tmp_path):
    leaky = tmp_path / "leaky.zip"
    with zipfile.ZipFile(leaky, "w") as zf:
        for name in ("recipe.json", "costs.json", "manifest.json", "README.md"):
            zf.writestr(name, json.dumps({"note": "contact chris@example.com /home/chris/x"}))
    result = case_study.verify_zip(leaky)
    assert result["leaks"]
    assert any("email" in leak or "home path" in leak for leak in result["leaks"])

    not_zip = tmp_path / "broken.zip"
    not_zip.write_text("not a zip", encoding="utf-8")
    broken = case_study.verify_zip(not_zip)
    assert broken["ok"] is False
    assert broken["leaks"]
    assert case_study.verify_zip(tmp_path / "missing.zip")["ok"] is False

    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("recipe.json", "{}")
    missing = case_study.verify_zip(empty)
    assert missing["ok"] is False


def test_verify_zip_accepts_sanitised_archive(tmp_path):
    paths = FilmPaths.for_project(tmp_path, "demo")
    paths.ensure_dirs()
    case_study.export_case_study(paths, project=_fake_project(), media=[])
    saved = case_study.save_case_study_zip(paths, zip_name="custom.zip")
    assert saved["verified"] is True
    assert saved["leaks"] == []
    assert Path(saved["zip"]).name == "custom.zip"


def test_film_cli_rejects_out_of_order_stage_without_bpy(tmp_path):
    """Running a non-first stage on a clean output dir fails with the state-machine message."""
    from renders.scripts import film as film_cli

    code = film_cli.main(["--", "request-price", "--project", "demo", "--out", str(tmp_path)])
    assert code == 3
    state_path = tmp_path / "film" / "demo" / "state.json"
    assert not state_path.exists()


def test_demo_yaml_is_registered_in_config():
    manifest = yaml.safe_load((REPO_ROOT / "renders" / "config.yaml").read_text(encoding="utf-8"))
    film_cfg = manifest.get("film") or {}
    projects = film_cfg.get("projects") or {}
    assert "demo" in projects
    shots_file = projects["demo"].get("shots_file")
    assert shots_file and (REPO_ROOT / shots_file).is_file()
