"""Tests for the LLM brief wrapper, offline template fallback and scene recommender.

No network access is used: litellm calls are faked via ``completion_fn`` and the
``_call_litellm`` seam, and environment variables are managed with ``monkeypatch``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.llm import client, generate, prompt, schema, template  # noqa: E402
from renders.scripts.manifest import load_manifest  # noqa: E402

CONFIG = REPO_ROOT / "renders" / "config.yaml"
BRIEFS = REPO_ROOT / "renders" / "scenes" / "briefs"


# ---------------------------------------------------------------------------
# Brief / config schema
# ---------------------------------------------------------------------------


def test_example_briefs_validate():
    files = sorted(BRIEFS.glob("*.yaml"))
    assert files, "expected example briefs in renders/scenes/briefs"
    for path in files:
        brief = generate.load_brief(path)
        assert brief.description
        assert brief.density in schema.DENSITIES


def test_validate_brief_defaults_and_aliases():
    brief = schema.validate_brief({"description": "Studio hero shot of a NAS enclosure"})
    assert brief.density == "Medium"
    assert brief.colour is True and brief.colours_on is True
    assert brief.camera is True and brief.lights_on is True
    assert brief.llm_model is None
    assert brief.reference_images == []

    toggled = schema.validate_brief(
        {
            "description": "Graybox blockout",
            "density": "low",
            "colours": False,
            "camera": False,
            "lights": False,
            "reference_images": ["refs/front.png"],
            "seed": 7,
        }
    )
    assert toggled.density == "Simple"
    assert toggled.colours_on is False and toggled.lights_on is False and toggled.camera is False
    assert toggled.reference_images == ["refs/front.png"]
    assert toggled.seed == 7


def test_validate_brief_rejects_bad_inputs():
    with pytest.raises(schema.SchemaError):
        schema.validate_brief({"description": "   "})
    with pytest.raises(schema.SchemaError):
        schema.validate_brief({"description": "x", "density": "Ultra"})
    with pytest.raises(schema.SchemaError):
        schema.validate_brief({"description": "x", "colours": "maybe"})
    with pytest.raises(schema.SchemaError):
        schema.validate_brief({"description": "x", "reference_images": [123]})
    with pytest.raises(schema.SchemaError):
        schema.normalise_density("extreme")


def test_manifest_has_pipeline_sections():
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    assert manifest.pipeline["briefs_root"] == "renders/scenes/briefs"
    assert manifest.pipeline["llm"]["enabled"] is False
    assert len(manifest.environments) > 0
    assert manifest.recommendations.get("max_scenes") == 6
    assert manifest.recommendations.get("output")


# ---------------------------------------------------------------------------
# Offline template fallback + determinism
# ---------------------------------------------------------------------------


def test_template_blockout_is_deterministic_and_matches_schema():
    brief = schema.validate_brief(
        {
            "description": "Clean studio hero shot on a seamless cyclorama with softbox lighting",
            "density": "Detailed",
            "seed": 123,
        }
    )
    first = template.template_blockout(brief)
    second = template.template_blockout(brief)
    assert first.to_dict() == second.to_dict()
    assert first.source == "template"
    assert first.object_count > 0
    assert any(g.category == "subject" for g in first.groups)
    # Every object has a valid colour and a finite size.
    for group in first.groups:
        for obj in group.objects:
            assert obj.colour is not None
            assert schema._HEX_RE.match(obj.colour), obj.colour
            assert all(v > 0 for v in obj.size)

    # Round-trip through the validator and to_dict/from_dict.
    validated = schema.validate_blockout_spec(first.to_dict())
    assert validated.object_count == first.object_count
    again = schema.BlockoutSpec.from_dict(first.to_dict())
    assert again.to_dict() == first.to_dict()


def test_template_density_scales_detail():
    counts = {}
    for density in schema.DENSITIES:
        spec = template.template_blockout(
            {"description": "Homelab server rack in a garage with shelving and cabling", "density": density, "seed": 5}
        )
        counts[density] = (len(spec.groups), spec.object_count)
    assert counts["Simple"][0] < counts["Detailed"][0]
    assert counts["Simple"][1] < counts["Detailed"][1]


def test_template_rejects_invalid_spec():
    with pytest.raises(schema.SchemaError):
        schema.validate_blockout_spec({"groups": "nope"})
    with pytest.raises(schema.SchemaError):
        schema.validate_blockout_spec({"groups": [{"id": "g", "objects": [{"id": "o", "kind": "sphere", "size": [1, 1, 1]}]}]})
    with pytest.raises(schema.SchemaError):
        schema.BlockoutSpec.from_dict("not a dict")


# ---------------------------------------------------------------------------
# Prompt rendering
# ---------------------------------------------------------------------------


def test_prompts_include_brief_and_catalogues():
    brief = schema.validate_brief(
        {
            "description": "RHD ute dashboard with a phone mount, Australian summer light",
            "density": "Medium",
            "reference_images": ["refs/dash.png"],
        }
    )
    scenes = generate.scene_catalogue()
    assets = generate.asset_catalogue()
    assert "car_dashboard_patrol" in {s["name"] for s in scenes}
    assert assets, "props catalogue should not be empty"

    user = prompt.blockout_user_prompt(brief, asset_catalogue=assets, scene_catalogue=scenes)
    system = prompt.SYSTEM_PROMPT if hasattr(prompt, "SYSTEM_PROMPT") else ""
    text = system + "\n" + user
    assert "RHD ute dashboard" in text
    assert "refs/dash.png" in text
    assert "Medium" in text
    # Scene and prop catalogues are included so the model can pick real names.
    assert "studio_clean" in text
    assert assets[0]["id"] in text


def test_sys_models_and_recommendations_prompt_lists_angles():
    models_payload = [
        {"id": "5-drive-nas-enclosure", "name": "5-drive NAS enclosure", "materials": ["petg"], "tags": ["homelab"]},
    ]
    text = prompt.recommendation_user_prompt(
        models=models_payload,
        scenes=generate.scene_catalogue(),
        assets=generate.asset_catalogue()[:3],
        model="5-drive-nas-enclosure",
    )
    assert "studio_clean" in text and "homelab_pc" in text
    assert "hero" in prompt.RECOMMENDATION_SYSTEM_PROMPT and "three_quarter" in prompt.RECOMMENDATION_SYSTEM_PROMPT
    assert "Australian" in prompt.BLOCKOUT_SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# .env loading precedence
# ---------------------------------------------------------------------------


def test_load_env_file_and_process_precedence(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=file-model\nLLM_API_KEY=file-key\nLLM_BASE_URL=https://file.example/v1\n", encoding="utf-8")
    for var in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(var, raising=False)
    for var in client.PROVIDER_KEY_VARS:
        monkeypatch.delenv(var, raising=False)

    settings = client.resolve_settings(env_file=env_file)
    assert settings.model == "file-model"
    assert settings.api_key == "file-key"
    assert settings.base_url == "https://file.example/v1"
    assert settings.loaded_from_env

    # Process environment wins over .env (fresh env for each call).
    for var in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LLM_MODEL", "env-model")
    monkeypatch.setenv("LLM_API_KEY", "env-key")
    settings = client.resolve_settings(env_file=env_file)
    assert settings.model == "env-model"
    assert settings.api_key == "env-key"
    # Explicit arguments win over both.
    settings = client.resolve_settings(model="arg-model", api_key="arg-key", env_file=env_file)
    assert settings.model == "arg-model" and settings.api_key == "arg-key"


def test_provider_key_fallback_and_missing_env(tmp_path, monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(var, raising=False)
    for var in client.PROVIDER_KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    settings = client.resolve_settings(env_file=tmp_path / "missing.env")
    assert settings.model is None and settings.api_key is None and not settings.configured

    monkeypatch.setenv("OPENAI_API_KEY", "provider-key")
    settings = client.resolve_settings(env_file=tmp_path / "missing.env")
    assert settings.api_key == "provider-key"


def test_describe_settings_and_key_reporting(tmp_path, monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    for var in client.PROVIDER_KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-4o-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-super-secret-value")
    settings = client.resolve_settings(env_file=tmp_path / "missing.env")
    described = client.describe_settings(settings)
    assert described["model"] == "openai/gpt-4o-mini"
    assert described["has_api_key"] is True
    assert "sk-super-secret-value" not in json.dumps(described)
    keys = client.keys_from_env()
    assert keys["LLM_API_KEY"] is True and keys["LLM_MODEL"] is True


# ---------------------------------------------------------------------------
# JSON extraction, validation and retry (mocked litellm)
# ---------------------------------------------------------------------------


def test_extract_json_variants():
    assert client.extract_json('{"a": 1}') == {"a": 1}
    assert client.extract_json('Here you go:\n```json\n{"a": 2}\n```\nthanks') == {"a": 2}
    assert client.extract_json('prefix {"a": 3, "b": [1, 2]} trailing') == {"a": 3, "b": [1, 2]}
    with pytest.raises(client.LLMResponseError):
        client.extract_json("no json here")
    with pytest.raises(client.LLMResponseError):
        client.extract_json("   ")


def test_complete_json_requires_model(tmp_path, monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(client.LLMConfigError):
        client.complete_json("sys", "user", env_file=tmp_path / "missing.env")


def test_complete_json_validates_and_retries(monkeypatch):
    calls = []

    def fake_call(model, messages, **kwargs):
        calls.append((model, messages, kwargs))
        if len(calls) == 1:
            return "not json at all"
        return '```json\n{"ok": true}\n```'

    value, settings, model_used = client.complete_json(
        "system",
        "user",
        validator=lambda payload: payload if payload.get("ok") is True else (_ for _ in ()).throw(ValueError("bad")),
        model="test/model",
        api_key="key",
        max_retries=2,
        completion_fn=fake_call,
    )
    assert value == {"ok": True}
    assert settings.model == "test/model"
    assert model_used == "test/model"
    assert len(calls) == 2
    # The retry includes the previous (invalid) response and feedback.
    retry_messages = calls[1][1]
    assert any(m["role"] == "assistant" and m["content"] == "not json at all" for m in retry_messages)
    assert any("invalid" in m["content"] for m in retry_messages if m["role"] == "user")


def test_complete_json_raises_after_exhausting_retries():
    calls = []

    def always_bad(model, messages, **kwargs):
        calls.append(model)
        return '{"ok": false}'

    with pytest.raises(client.LLMResponseError) as excinfo:
        client.complete_json(
            "system",
            "user",
            validator=lambda payload: (_ for _ in ()).throw(ValueError("wrong shape")),
            model="test/model",
            api_key="key",
            max_retries=1,
            completion_fn=always_bad,
        )
    assert "2 attempt" in str(excinfo.value)
    assert len(calls) == 2


def test_generate_blockout_uses_mocked_litellm(monkeypatch):
    payload = {
        "title": "Studio hero",
        "description": "Studio hero shot",
        "density": "Simple",
        "groups": [
            {
                "id": "subject",
                "label": "Subject",
                "category": "subject",
                "colour": "#D9782D",
                "objects": [
                    {
                        "id": "subject-placeholder",
                        "kind": "box",
                        "size": [0.35, 0.35, 0.35],
                        "location": [0, 0, 0.175],
                        "rotation": [0, 0, 0],
                        "colour": "#D9782D",
                        "category": "subject",
                    }
                ],
            }
        ],
    }
    seen = {}

    def fake_call(model, messages, **kwargs):
        seen["model"] = model
        seen["kwargs"] = kwargs
        return json.dumps(payload)

    spec = generate.generate_blockout(
        {"description": "Studio hero shot", "llm_model": None},
        llm_model="test/model",
        completion_fn=fake_call,
        max_retries=0,
        env_file=REPO_ROOT / ".nonexistent-env",
    )
    assert spec.source == "llm"
    assert spec.title == "Studio hero"
    assert seen["model"] == "test/model"


def test_generate_blockout_falls_back_when_llm_fails(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "test/model")
    monkeypatch.setenv("LLM_API_KEY", "key")

    def failing_call(model, messages, **kwargs):
        raise RuntimeError("network down")

    spec = generate.generate_blockout(
        {"description": "Studio hero shot on cyclorama"},
        completion_fn=failing_call,
        max_retries=0,
        env_file=REPO_ROOT / ".nonexistent-env",
    )
    assert spec.source == "template"
    assert any("fallback" in note.lower() for note in spec.notes)

    # Explicitly requesting the LLM surfaces the failure instead of silently falling back.
    with pytest.raises(client.LLMResponseError):
        generate.generate_blockout(
            {"description": "Studio hero shot on cyclorama"},
            llm_model="test/model",
            use_llm=True,
            completion_fn=failing_call,
            max_retries=0,
            env_file=REPO_ROOT / ".nonexistent-env",
        )


def test_generate_blockout_offline_without_key_and_explicit_error(monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    for var in client.PROVIDER_KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    spec = generate.generate_blockout(
        {"description": "Clean studio shot"},
        env_file=REPO_ROOT / ".nonexistent-env",
    )
    assert spec.source == "template"

    with pytest.raises(client.LLMConfigError):
        generate.generate_blockout(
            {"description": "Clean studio shot"},
            llm_model="openai/gpt-4o-mini",
            use_llm=True,
            env_file=REPO_ROOT / ".nonexistent-env",
        )


def test_generate_blockout_density_override():
    spec = generate.generate_blockout(
        {"description": "Outdoor driveway install in summer", "density": "Simple"},
        density="Detailed",
        env_file=REPO_ROOT / ".nonexistent-env",
    )
    assert spec.density == "Detailed"


def test_call_litellm_uses_module_seam(monkeypatch):
    captured = {}

    class FakeMessage:
        content = '{"hello": "world"}'

    class FakeChoice:
        message = FakeMessage()

    class FakeResponse:
        choices = [FakeChoice()]

    import types

    fake_module = types.SimpleNamespace(completion=lambda **kwargs: captured.update(kwargs) or FakeResponse())
    monkeypatch.setitem(sys.modules, "litellm", fake_module)
    value, _settings, _model = client.complete_json(
        "sys",
        "user",
        model="test/model",
        api_key="key",
        base_url="https://example.test/v1",
        max_retries=0,
    )
    assert value == {"hello": "world"}
    assert captured["model"] == "test/model"
    assert captured["api_key"] == "key"
    assert captured["api_base"] == "https://example.test/v1"


# ---------------------------------------------------------------------------
# Scene recommendations
# ---------------------------------------------------------------------------


def test_recommend_template_covers_all_models_offline(monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    known_scenes = {spec.name for spec in __import__("renders.scenes.registry", fromlist=["SCENES"]).SCENES.values()}
    known_assets = {asset["id"] for asset in generate.asset_catalogue()}
    for model in manifest.models:
        recs = generate.recommend_scenes(
            model.id,
            manifest=manifest,
            env_file=REPO_ROOT / ".nonexistent-env",
        )
        rec = recs[0]
        assert rec.source == "heuristic"
        assert rec.scenes, model.id
        for pick in rec.scenes:
            assert pick.scene in known_scenes
            assert pick.rationale
            for asset in pick.assets:
                assert asset in known_assets, (model.id, pick.scene, asset)
        validated = schema.validate_recommendation(
            rec.to_dict(), known_scenes=known_scenes, known_assets=known_assets, known_angles={"hero", "three_quarter", "front"}
        )
        assert len(validated.scene_plan()) == len(rec.scenes)


def test_recommend_scenes_uses_llm_and_validates(monkeypatch):
    payload = {
        "model": "wall-hook",
        "summary": "Wall hook suits entryway and garage installs.",
        "scenes": [
            {
                "scene": "outdoor_driveway",
                "rationale": "Hook mounted on a garage wall seen from the driveway.",
                "priority": 1,
                "angles": ["hero"],
                "assets": [],
            }
        ],
    }

    def fake_call(model, messages, **kwargs):
        return json.dumps(payload)

    recs = generate.recommend_scenes(
        "wall-hook",
        llm_model="test/model",
        completion_fn=fake_call,
        max_retries=0,
        env_file=REPO_ROOT / ".nonexistent-env",
    )
    rec = recs[0]
    assert rec.source == "llm"
    assert rec.model_used == "test/model"
    assert rec.scenes[0].scene == "outdoor_driveway"


def test_recommendation_rejects_unknown_scene_and_duplicates():
    with pytest.raises(schema.SchemaError):
        schema.validate_recommendation({"model": "m", "scenes": [{"scene": "nope", "rationale": "x"}]}, known_scenes={"studio_clean"})
    with pytest.raises(schema.SchemaError):
        schema.validate_recommendation(
            {"model": "m", "scenes": [{"scene": "studio_clean", "rationale": "a"}, {"scene": "studio_clean", "rationale": "b"}]}
        )
    with pytest.raises(schema.SchemaError):
        schema.validate_recommendation({"model": "m", "scenes": [{"scene": "studio_clean"}]})
    with pytest.raises(schema.SchemaError):
        schema.validate_recommendation({"scenes": []})


def test_write_and_load_recommendations(tmp_path):
    manifest = load_manifest(CONFIG, repo_root=REPO_ROOT)
    out = tmp_path / "recommendations.yaml"
    recs = generate.recommend_scenes("all", manifest=manifest, env_file=REPO_ROOT / ".nonexistent-env")
    assert len(recs) == len(manifest.models)
    written = generate.write_recommendations(recs, out)
    assert written == out and out.is_file()
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert set(data["models"]) == {m.id for m in manifest.models}
    plan = generate.load_scene_plan(out, model="wall-hook")
    assert plan and all("scene" in entry for entry in plan)
