"""Film/shot YAML definitions, loading and validation (pure Python)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class FilmValidationError(ValueError):
    """Raised when a film or shot YAML definition is invalid."""


DEFAULT_SHOT_FRAMES = 24
DEFAULT_SHOT_FPS = 24


@dataclass
class ShotDef:
    id: str
    title: str = ""
    description: str = ""
    brief: str | None = None
    density: str | None = None
    model: str | None = None
    scene: str | None = None
    style: str | None = None
    tier: str = "preview"
    frames: int = DEFAULT_SHOT_FRAMES
    fps: float = DEFAULT_SHOT_FPS
    resolution: list[int] = field(default_factory=lambda: [1280, 720])
    samples: int = 16
    motion: str = "turntable"
    angle: str = "three_quarter"
    seed: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.frames / self.fps if self.fps else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "brief": self.brief,
            "density": self.density,
            "model": self.model,
            "scene": self.scene,
            "style": self.style,
            "tier": self.tier,
            "frames": self.frames,
            "fps": self.fps,
            "resolution": list(self.resolution),
            "samples": self.samples,
            "motion": self.motion,
            "angle": self.angle,
            "seed": self.seed,
            "duration_seconds": round(self.duration, 4),
        }


@dataclass
class FilmProject:
    project_id: str
    title: str = ""
    fps: float = DEFAULT_SHOT_FPS
    resolution: list[int] = field(default_factory=lambda: [1280, 720])
    samples: int = 16
    tier: str = "preview"
    description: str = ""
    shots: list[ShotDef] = field(default_factory=list)
    source_path: str | None = None

    def shot(self, shot_id: str | None) -> ShotDef:
        if not shot_id:
            return self._first_or_error()
        for shot in self.shots:
            if shot.id == shot_id:
                return shot
        raise FilmValidationError(f"shot {shot_id!r} not found in project {self.project_id!r}; available: {', '.join(self.shot_ids())}")

    def _first_or_error(self) -> ShotDef:
        if not self.shots:
            raise FilmValidationError(f"project {self.project_id!r} defines no shots")
        return self.shots[0]

    def shot_ids(self) -> list[str]:
        return [s.id for s in self.shots]

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "title": self.title,
            "description": self.description,
            "fps": self.fps,
            "resolution": list(self.resolution),
            "samples": self.samples,
            "tier": self.tier,
            "source_path": self.source_path,
            "shots": [s.to_dict() for s in self.shots],
        }


def _first_present(mapping: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def validate_film_yaml(data: Any, *, project_id: str | None = None) -> FilmProject:
    """Validate a film definition dict and return a :class:`FilmProject`."""
    if not isinstance(data, dict):
        raise FilmValidationError("film YAML must be a mapping")
    shots_raw = _first_present(data, "shots", "scene", default=None)
    if shots_raw is None and "shot" in data:
        shots_raw = [data["shot"]]
    if not isinstance(shots_raw, list) or not shots_raw:
        raise FilmValidationError("film YAML must define a non-empty 'shots' list")

    pid = str(project_id or _first_present(data, "project", "project_id", "id", "name", default="demo"))
    fps = float(_first_present(data, "fps", default=DEFAULT_SHOT_FPS))
    if fps <= 0:
        raise FilmValidationError(f"fps must be > 0, got {fps}")
    resolution = _first_present(data, "resolution", default=[1280, 720])
    if not (isinstance(resolution, (list, tuple)) and len(resolution) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in resolution)):
        raise FilmValidationError(f"resolution must be [width, height] positive numbers, got {resolution!r}")
    resolution_list = [int(resolution[0]), int(resolution[1])]

    shots: list[ShotDef] = []
    seen: set[str] = set()
    for index, raw in enumerate(shots_raw):
        if not isinstance(raw, dict):
            raise FilmValidationError(f"shot #{index + 1} must be a mapping")
        sid = str(_first_present(raw, "id", "name", "shot", default=f"shot{index + 1}"))
        if sid in seen:
            raise FilmValidationError(f"duplicate shot id {sid!r}")
        seen.add(sid)
        description = str(_first_present(raw, "description", "prompt", default="") or "")
        brief = _first_present(raw, "brief", "brief_file", default=None)
        if brief is not None:
            brief = str(brief)
        if not description and not brief:
            raise FilmValidationError(f"shot {sid!r} must define 'description' or 'brief'")
        shot_frames = int(_first_present(raw, "frames", "frame_count", default=DEFAULT_SHOT_FRAMES))
        if shot_frames < 1:
            raise FilmValidationError(f"shot {sid!r} frames must be >= 1")
        shot_fps = float(_first_present(raw, "fps", default=fps))
        if shot_fps <= 0:
            raise FilmValidationError(f"shot {sid!r} fps must be > 0")
        shot_res = _first_present(raw, "resolution", default=resolution_list)
        if not (isinstance(shot_res, (list, tuple)) and len(shot_res) == 2):
            raise FilmValidationError(f"shot {sid!r} resolution must be [w, h]")
        tier = str(_first_present(raw, "tier", default=_first_present(data, "tier", default="preview")))
        if tier not in ("preview", "final"):
            raise FilmValidationError(f"shot {sid!r} tier must be preview|final, got {tier!r}")
        samples = int(_first_present(raw, "samples", default=_first_present(data, "samples", default=16)))
        if samples < 1:
            raise FilmValidationError(f"shot {sid!r} samples must be >= 1")
        motion = str(_first_present(raw, "motion", default="turntable"))
        if motion not in ("turntable", "orbit", "push_in", "static"):
            raise FilmValidationError(f"shot {sid!r} motion must be turntable|orbit|push_in|static")
        shots.append(
            ShotDef(
                id=sid,
                title=str(_first_present(raw, "title", default=sid)),
                description=description,
                brief=brief,
                density=_first_present(raw, "density", default=None),
                model=_first_present(raw, "model", "subject_model", default=None),
                scene=_first_present(raw, "scene", default=None),
                style=_first_present(raw, "style", default=None),
                tier=tier,
                frames=shot_frames,
                fps=shot_fps,
                resolution=[int(shot_res[0]), int(shot_res[1])],
                samples=samples,
                motion=motion,
                angle=str(_first_present(raw, "angle", default="three_quarter")),
                seed=int(_first_present(raw, "seed", default=0)),
                raw=dict(raw),
            )
        )
    return FilmProject(
        project_id=pid,
        title=str(_first_present(data, "title", default=pid)),
        fps=fps,
        resolution=resolution_list,
        samples=int(_first_present(data, "samples", default=16)),
        tier=str(_first_present(data, "tier", default="preview")),
        description=str(_first_present(data, "description", default="") or ""),
        shots=shots,
        source_path=None,
    )


def load_film_yaml(path: str | Path, *, project_id: str | None = None) -> FilmProject:
    """Load and validate a film/shot YAML file."""
    p = Path(path)
    if not p.is_file():
        raise FilmValidationError(f"film YAML not found: {p}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise FilmValidationError(f"invalid YAML in {p}: {exc}") from exc
    project = validate_film_yaml(data, project_id=project_id)
    project.source_path = str(p)
    return project
