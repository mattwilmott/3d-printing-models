"""Manifest (renders/config.yaml) loading, validation and selection helpers.

Pure Python (no bpy) so both the Blender renderer and system-Python tooling
share one interpretation of the manifest.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import yaml

from renders.materials.presets import is_hex_colour, validate_presets
from renders.scenes.registry import SCENES

try:  # lenient import so `python3 renders/scripts/x.py` works without PYTHONPATH
    from renders.scripts.camera import ANGLE_PRESETS
    from renders.scripts.stl import STLParseError, parse_stl
except ImportError:  # pragma: no cover - fallback for direct script execution
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from renders.scripts.camera import ANGLE_PRESETS
    from renders.scripts.stl import STLParseError, parse_stl


DEFAULT_TIERS = {
    "preview": {"resolution": [960, 720], "samples": 24},
    "final": {"resolution": [1920, 1440], "samples": 96},
}
DEFAULT_ANGLES = ("three_quarter", "front", "side", "top")


class ManifestError(ValueError):
    pass


@dataclass
class Part:
    id: str
    name: str
    file: str
    primary: bool = False
    material: str | None = None
    colour: str | None = None
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    location_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)
    mount: str = "floor"

    @property
    def stem(self) -> str:
        return Path(self.file).stem


@dataclass
class Model:
    id: str
    name: str
    folder: str
    description: str
    material: str
    colour: str
    printers: list[str]
    angles: list[str]
    scenes: list[str]
    parts: list[Part]
    curated: list[dict[str, Any]] = field(default_factory=list)

    @property
    def root(self) -> Path:
        return Path(self.folder)

    def primary_part(self) -> Part:
        for p in self.parts:
            if p.primary:
                return p
        return self.parts[0]

    def part(self, selector: str) -> Part:
        for p in self.parts:
            if selector in (p.id, p.file, p.stem):
                return p
        raise KeyError(f"Model {self.id!r} has no part {selector!r}")

    def resolve_path(self, part: Part, models_root: Path) -> Path:
        return (models_root / self.folder / part.file).resolve()


@dataclass
class Manifest:
    path: Path
    raw: dict[str, Any]
    models_root: Path
    output_root: Path
    gallery_root: Path
    defaults: dict[str, Any]
    tiers: dict[str, dict[str, Any]]
    printers: dict[str, dict[str, Any]]
    models: list[Model]
    assets: dict[str, Any] = field(default_factory=dict)
    assets_root: Path = field(default_factory=Path)
    props_root: Path = field(default_factory=Path)
    pipeline: dict[str, Any] = field(default_factory=dict)
    clips: dict[str, Any] = field(default_factory=dict)
    environments: dict[str, Any] = field(default_factory=dict)
    recommendations: dict[str, Any] = field(default_factory=dict)
    film: dict[str, Any] = field(default_factory=dict)

    def stage_path(self, key: str, default: str) -> Path:
        """Resolve a path from pipeline config relative to the repository root."""
        value = (self.pipeline or {}).get(key, default)
        candidate = Path(str(value)).expanduser()
        if candidate.is_absolute():
            return candidate
        root = self.models_root
        return (root / candidate).resolve()

    def model_ids(self) -> list[str]:
        return [m.id for m in self.models]

    def model(self, selector: str) -> Model:
        key = selector.strip().strip("/")
        for m in self.models:
            if key in (m.id, m.folder, m.name):
                return m
            for p in m.parts:
                if key in (p.id, p.file, p.stem, f"{m.id}/{p.id}", f"{m.id}/{p.file}"):
                    return m
        raise KeyError(f"Unknown model {selector!r}. Known: {', '.join(self.model_ids())}")

    def select_models(self, selectors: Iterable[str] | str) -> list[Model]:
        if isinstance(selectors, str):
            selectors = [selectors]
        tokens: list[str] = []
        for item in selectors:
            tokens.extend(t.strip() for t in str(item).split(",") if t.strip())
        if not tokens or any(t.lower() == "all" for t in tokens):
            return list(self.models)
        chosen: list[Model] = []
        for token in tokens:
            m = self.model(token)
            if m not in chosen:
                chosen.append(m)
        return chosen

    def select_parts(self, model: Model, selectors: Iterable[str] | str | None) -> list[Part]:
        if selectors is None:
            return [model.primary_part()]
        if isinstance(selectors, str):
            selectors = [selectors]
        tokens: list[str] = []
        for item in selectors:
            tokens.extend(t.strip() for t in str(item).split(",") if t.strip())
        if not tokens:
            return [model.primary_part()]
        if any(t.lower() == "all" for t in tokens):
            return list(model.parts)
        parts: list[Part] = []
        for token in tokens:
            p = model.part(token.split("/")[-1])
            if p not in parts:
                parts.append(p)
        return parts


def _expand(value: str) -> Path:
    return Path(value).expanduser()


def load_manifest(path: str | Path, repo_root: Path | None = None) -> Manifest:
    p = Path(path).resolve()
    if not p.is_file():
        raise ManifestError(f"Manifest not found: {p}")
    try:
        raw = yaml.safe_load(p.read_text())
    except yaml.YAMLError as exc:
        raise ManifestError(f"Manifest YAML error in {p}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ManifestError("Manifest root must be a mapping")
    if raw.get("version") != 1:
        raise ManifestError(f"Unsupported manifest version: {raw.get('version')!r} (expected 1)")

    root = repo_root.resolve() if repo_root else p.parent.parent.resolve()
    repo = raw.get("repository") or {}
    models_root = (root / repo.get("models_root", ".")).resolve()
    output_root = (root / repo.get("output_root", "renders/out")).resolve()
    gallery_root = (root / repo.get("gallery_root", "renders/gallery")).resolve()

    defaults = dict(raw.get("defaults") or {})
    tiers_raw = raw.get("tiers") or {}
    tiers = {**DEFAULT_TIERS}
    for name, cfg in tiers_raw.items():
        merged = dict(tiers.get(name, {}))
        merged.update(cfg or {})
        tiers[name] = merged
    printers = dict(raw.get("printers") or {})
    assets = dict(raw.get("assets") or {})
    assets_root = (root / str(assets.get("root") or "renders/assets")).resolve()
    props_rel = str(assets.get("props_root") or "props")
    props_root = (assets_root / props_rel).resolve()
    pipeline = dict(raw.get("pipeline") or {})
    clips = dict(raw.get("clips") or {})
    environments = dict(raw.get("environments") or {})
    recommendations = dict(raw.get("recommendations") or {})
    film = dict(raw.get("film") or {})

    models: list[Model] = []
    for entry in raw.get("models") or []:
        if not isinstance(entry, dict):
            raise ManifestError("Each model entry must be a mapping")
        parts: list[Part] = []
        for pe in entry.get("parts") or []:
            if not isinstance(pe, dict):
                raise ManifestError(f"Model {entry.get('id')!r}: part entries must be mappings")
            rot = pe.get("rotation_deg") or [0, 0, 0]
            off = pe.get("location_offset_mm") or [0, 0, 0]
            parts.append(
                Part(
                    id=str(pe.get("id") or Path(str(pe.get("file", ""))).stem),
                    name=str(pe.get("name") or pe.get("id") or pe.get("file")),
                    file=str(pe.get("file", "")),
                    primary=bool(pe.get("primary", False)),
                    material=pe.get("material"),
                    colour=pe.get("colour"),
                    rotation_deg=tuple(float(v) for v in rot),  # type: ignore[arg-type]
                    location_offset=tuple(float(v) for v in off),  # type: ignore[arg-type]
                    mount=str(pe.get("mount") or "floor"),
                )
            )
        if parts and not any(pt.primary for pt in parts):
            parts[0].primary = True
        models.append(
            Model(
                id=str(entry.get("id") or entry.get("folder") or ""),
                name=str(entry.get("name") or entry.get("id") or ""),
                folder=str(entry.get("folder") or entry.get("id") or ""),
                description=str(entry.get("description") or ""),
                material=str(entry.get("material") or defaults.get("material") or "petg"),
                colour=str(entry.get("colour") or defaults.get("colour") or "#D9D4C7"),
                printers=[str(x) for x in (entry.get("printers") or list(printers.keys()))],
                angles=[str(x) for x in (entry.get("angles") or defaults.get("angles") or DEFAULT_ANGLES)],
                scenes=[str(x) for x in (entry.get("scenes") or list(SCENES.keys()))],
                parts=parts,
                curated=list(entry.get("curated") or []),
            )
        )

    return Manifest(
        path=p,
        raw=raw,
        models_root=models_root,
        output_root=output_root,
        gallery_root=gallery_root,
        defaults=defaults,
        tiers=tiers,
        printers=printers,
        models=models,
        assets=assets,
        assets_root=assets_root,
        props_root=props_root,
        pipeline=pipeline,
        clips=clips,
        environments=environments,
        recommendations=recommendations,
        film=film,
    )


def validate_manifest(manifest: Manifest, check_files: bool = True, check_stl: bool = True) -> list[str]:
    """Return a list of human-readable problems; empty means valid."""
    errors: list[str] = []
    errors.extend(validate_presets())

    valid_materials = set(validate_materials())
    pbr_default = manifest.defaults.get("pbr", "final")
    valid_pbr_defaults = {"final", "always", "all", "off", "false", "no", "none", "disabled", "true", "yes", "on"}
    if not isinstance(pbr_default, bool) and str(pbr_default).strip().lower() not in valid_pbr_defaults:
        errors.append(f"defaults.pbr must be 'final', 'always', 'off' or a bool, got {pbr_default!r}")
    for name, tier in manifest.tiers.items():
        if "pbr" in tier and not isinstance(tier["pbr"], bool):
            errors.append(f"tier {name!r}: pbr must be true or false, got {tier['pbr']!r}")
        res = tier.get("resolution")
        if not (isinstance(res, (list, tuple)) and len(res) == 2 and all(isinstance(v, int) and v > 0 for v in res)):
            errors.append(f"tier {name!r}: resolution must be [width, height] positive ints, got {res!r}")
        samples = tier.get("samples")
        if not (isinstance(samples, int) and samples > 0):
            errors.append(f"tier {name!r}: samples must be a positive int, got {samples!r}")

    for pid, cfg in manifest.printers.items():
        dims = (cfg or {}).get("build_plate_mm")
        if not (isinstance(dims, (list, tuple)) and len(dims) == 2):
            errors.append(f"printer {pid!r}: build_plate_mm must be [x, y]")

    for key in ("pbr_manifest", "hdri_manifest", "props_manifest"):
        rel = manifest.assets.get(key)
        if rel is not None:
            candidate = manifest.assets_root / str(rel)
            if check_files and not candidate.is_file():
                errors.append(f"assets.{key} not found: {candidate}")
    errors.extend(_validate_pipeline_sections(manifest))

    seen_ids: set[str] = set()
    for m in manifest.models:
        if not m.id:
            errors.append("model entry missing id")
            continue
        if m.id in seen_ids:
            errors.append(f"duplicate model id {m.id!r}")
        seen_ids.add(m.id)
        if m.material not in valid_materials:
            errors.append(f"model {m.id!r}: unknown material preset {m.material!r}")
        if not is_hex_colour(m.colour):
            errors.append(f"model {m.id!r}: colour {m.colour!r} is not #RRGGBB")
        for pr in m.printers:
            if pr not in manifest.printers:
                errors.append(f"model {m.id!r}: unknown printer {pr!r}")
        for angle in m.angles:
            if angle not in ANGLE_PRESETS:
                errors.append(f"model {m.id!r}: unknown angle {angle!r}")
        for scene in m.scenes:
            if scene not in SCENES:
                errors.append(f"model {m.id!r}: unknown scene {scene!r}")
            else:
                spec = SCENES[scene]
                if spec.params.get("printer") and spec.params["printer"] not in m.printers:
                    errors.append(
                        f"model {m.id!r}: scene {scene!r} needs printer "
                        f"{spec.params['printer']!r} which is not in its printers list"
                    )
        if not m.parts:
            errors.append(f"model {m.id!r}: no parts defined")
        primaries = [pt for pt in m.parts if pt.primary]
        if len(primaries) != 1:
            errors.append(f"model {m.id!r}: expected exactly one primary part, found {len(primaries)}")
        seen_parts: set[str] = set()
        model_dir = manifest.models_root / m.folder
        if check_files and not model_dir.is_dir():
            errors.append(f"model {m.id!r}: folder does not exist: {model_dir}")
        for pt in m.parts:
            if pt.id in seen_parts:
                errors.append(f"model {m.id!r}: duplicate part id {pt.id!r}")
            seen_parts.add(pt.id)
            if not pt.file or not pt.file.lower().endswith(".stl"):
                errors.append(f"model {m.id!r} part {pt.id!r}: file must be an .stl, got {pt.file!r}")
            if pt.mount not in ("floor", "wall", "centre"):
                errors.append(f"model {m.id!r} part {pt.id!r}: mount must be floor|wall|centre, got {pt.mount!r}")
            if pt.material is not None and pt.material not in valid_materials:
                errors.append(f"model {m.id!r} part {pt.id!r}: unknown material {pt.material!r}")
            if pt.colour is not None and not is_hex_colour(pt.colour):
                errors.append(f"model {m.id!r} part {pt.id!r}: colour {pt.colour!r} is not #RRGGBB")
            stl_path = model_dir / pt.file
            if check_files and not stl_path.is_file():
                errors.append(f"model {m.id!r} part {pt.id!r}: STL missing: {stl_path}")
            elif check_stl and stl_path.is_file():
                try:
                    stats = parse_stl(stl_path)
                    if stats.triangles <= 0:
                        errors.append(f"model {m.id!r} part {pt.id!r}: STL has no triangles")
                except STLParseError as exc:
                    errors.append(f"model {m.id!r} part {pt.id!r}: {exc}")
        for entry in m.curated:
            if not isinstance(entry, dict):
                errors.append(f"model {m.id!r}: curated entries must be mappings")
                continue
            sc = entry.get("scene")
            if sc not in m.scenes:
                errors.append(f"model {m.id!r}: curated scene {sc!r} is not in its scenes list")
            ang = entry.get("angle")
            if ang not in ANGLE_PRESETS:
                errors.append(f"model {m.id!r}: curated angle {ang!r} is unknown")
            pt_sel = entry.get("part")
            if pt_sel is not None and pt_sel not in [pt.id for pt in m.parts]:
                errors.append(f"model {m.id!r}: curated part {pt_sel!r} is not defined")
    return errors


def _validate_pipeline_sections(manifest: Manifest) -> list[str]:
    """Validate pipeline/clips/environments/recommendations/film config sections."""
    errors: list[str] = []
    motion_choices = {"turntable", "orbit", "push_in", "push-out", "pushout"}
    codecs = {"libx264", "libx265", "h264", "hevc"}
    valid_angles = {"three_quarter", "front", "side", "rear", "top", "detail", "hero"}

    pipeline = manifest.pipeline or {}
    llm = pipeline.get("llm") or {}
    if not isinstance(llm, dict):
        errors.append("pipeline.llm must be a mapping")
    else:
        if llm.get("enabled") is not None and not isinstance(llm.get("enabled"), bool):
            errors.append(f"pipeline.llm.enabled must be true or false, got {llm.get('enabled')!r}")
        if llm.get("model") is not None and not isinstance(llm.get("model"), str):
            errors.append("pipeline.llm.model must be a string")
        retries = llm.get("max_retries")
        if retries is not None and (isinstance(retries, bool) or not isinstance(retries, int) or retries < 0):
            errors.append(f"pipeline.llm.max_retries must be a non-negative int, got {retries!r}")
        temp = llm.get("temperature")
        if temp is not None and (isinstance(temp, bool) or not isinstance(temp, (int, float)) or not 0 <= float(temp) <= 2):
            errors.append(f"pipeline.llm.temperature must be 0..2, got {temp!r}")
    for key in ("briefs_root", "blockout_root", "film_root", "captures_root", "clips_root", "environments_root"):
        value = pipeline.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            errors.append(f"pipeline.{key} must be a non-empty path string")

    clips = manifest.clips or {}
    if not isinstance(clips, dict):
        errors.append("clips must be a mapping")
    else:
        defaults = clips.get("defaults") or {}
        if not isinstance(defaults, dict):
            errors.append("clips.defaults must be a mapping")
        else:
            errors.extend(_validate_clip_entry("clips.defaults", defaults, motion_choices, codecs, valid_angles, partial=True))
        presets = clips.get("presets") or {}
        if not isinstance(presets, dict):
            errors.append("clips.presets must be a mapping")
        else:
            for name, entry in presets.items():
                if not isinstance(entry, dict):
                    errors.append(f"clips.presets.{name} must be a mapping")
                    continue
                errors.extend(_validate_clip_entry(f"clips.presets.{name}", entry, motion_choices, codecs, valid_angles))

    env_cfg = manifest.environments or {}
    if not isinstance(env_cfg, dict):
        errors.append("environments must be a mapping")
    else:
        defaults = env_cfg.get("defaults") or {}
        if not isinstance(defaults, dict):
            errors.append("environments.defaults must be a mapping")
        else:
            mode = defaults.get("mode")
            if mode is not None and mode not in ("pano", "orbit", "both"):
                errors.append(f"environments.defaults.mode must be pano|orbit|both, got {mode!r}")
            for key in ("pano_resolution", "orbit_resolution"):
                value = defaults.get(key)
                if value is not None and not (
                    isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, int) and v > 0 for v in value)
                ):
                    errors.append(f"environments.defaults.{key} must be [width, height] positive ints")
        presets = env_cfg.get("presets") or {}
        if not isinstance(presets, dict):
            errors.append("environments.presets must be a mapping")
        else:
            for name, entry in presets.items():
                if not isinstance(entry, dict) or not entry.get("scene"):
                    errors.append(f"environments.presets.{name} must map to a scene")
                    continue
                if entry["scene"] not in SCENES:
                    errors.append(f"environments.presets.{name}: unknown scene {entry['scene']!r}")

    recs = manifest.recommendations or {}
    if not isinstance(recs, dict):
        errors.append("recommendations must be a mapping")
    else:
        max_scenes = recs.get("max_scenes")
        if max_scenes is not None and (isinstance(max_scenes, bool) or not isinstance(max_scenes, int) or max_scenes < 1):
            errors.append(f"recommendations.max_scenes must be a positive int, got {max_scenes!r}")

    film = manifest.film or {}
    if not isinstance(film, dict):
        errors.append("film must be a mapping")
    else:
        defaults = film.get("defaults") or {}
        if not isinstance(defaults, dict):
            errors.append("film.defaults must be a mapping")
        else:
            fps = defaults.get("fps")
            if fps is not None and (isinstance(fps, bool) or not isinstance(fps, (int, float)) or not 1 <= float(fps) <= 120):
                errors.append(f"film.defaults.fps must be 1..120, got {fps!r}")
            res = defaults.get("resolution")
            if res is not None and not (
                isinstance(res, (list, tuple)) and len(res) == 2 and all(isinstance(v, int) and v > 0 for v in res)
            ):
                errors.append("film.defaults.resolution must be [width, height] positive ints")
        projects = film.get("projects") or {}
        if not isinstance(projects, dict):
            errors.append("film.projects must be a mapping")
        else:
            for name, entry in projects.items():
                if not isinstance(entry, dict):
                    errors.append(f"film.projects.{name} must be a mapping")
                    continue
                if entry.get("shots_file") is not None and not isinstance(entry.get("shots_file"), str):
                    errors.append(f"film.projects.{name}.shots_file must be a path string")
    return errors


def _validate_clip_entry(
    prefix: str,
    entry: dict[str, Any],
    motion_choices: set[str],
    codecs: set[str],
    valid_angles: set[str],
    *,
    partial: bool = False,
) -> list[str]:
    errors: list[str] = []
    if "frames" in entry or not partial:
        frames = entry.get("frames", 1 if partial else None)
        if isinstance(frames, bool) or not isinstance(frames, int) or frames < 1:
            errors.append(f"{prefix}.frames must be a positive int, got {frames!r}")
    if "fps" in entry or not partial:
        fps = entry.get("fps", 1 if partial else None)
        if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not 1 <= float(fps) <= 120:
            errors.append(f"{prefix}.fps must be 1..120, got {fps!r}")
    if "motion" in entry and entry["motion"] not in motion_choices:
        errors.append(f"{prefix}.motion must be one of {', '.join(sorted(motion_choices))}, got {entry['motion']!r}")
    if "codec" in entry and entry["codec"] not in codecs:
        errors.append(f"{prefix}.codec must be one of {', '.join(sorted(codecs))}, got {entry['codec']!r}")
    if "angle" in entry and entry["angle"] not in valid_angles:
        errors.append(f"{prefix}.angle {entry['angle']!r} is unknown")
    crf = entry.get("crf")
    if crf is not None and (isinstance(crf, bool) or not isinstance(crf, int) or not 0 <= crf <= 51):
        errors.append(f"{prefix}.crf must be 0..51, got {crf!r}")
    return errors


def validate_materials() -> list[str]:
    from renders.materials.presets import PRESETS

    return list(PRESETS.keys())
