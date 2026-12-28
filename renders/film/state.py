"""Film stage state machine and on-disk layout (pure Python).

Every subcommand records its completion in ``renders/out/film/<project>/state.json``
with the ordered stages it satisfies, and checks that predecessor stages have
run before allowing the next step. Stages are per-project (with optional per-shot
capture progress) so out-of-order invocations fail loudly with a clear message.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

STAGE_ORDER: tuple[str, ...] = (
    "shot_prepared",
    "shot_built",
    "timeline_built",
    "capture_rendered",
    "capture_uploaded",
    "composition_prepared",
    "priced",
    "generated",
    "review_prepared",
    "review_built",
    "video_exported",
    "video_rendered",
    "case_study_exported",
    "case_study_saved",
)

# Subcommand -> stage it completes and the stages that must already be done.
STAGE_PREREQUISITES: dict[str, tuple[str, ...]] = {
    "shot_prepared": (),
    "shot_built": ("shot_prepared",),
    "timeline_built": ("shot_built",),
    "capture_rendered": ("shot_built",),
    "capture_uploaded": ("capture_rendered",),
    "composition_prepared": ("capture_uploaded",),
    "priced": ("composition_prepared",),
    "generated": ("priced",),
    "review_prepared": ("generated",),
    "review_built": ("review_prepared",),
    "video_exported": ("review_built",),
    "video_rendered": ("video_exported",),
    "case_study_exported": ("video_rendered",),
    "case_study_saved": ("case_study_exported",),
}

SUBCOMMAND_STAGE: dict[str, str] = {
    "prepare-shot": "shot_prepared",
    "build-shot": "shot_built",
    "build-timeline": "timeline_built",
    "render-capture": "capture_rendered",
    "upload-capture": "capture_uploaded",
    "prepare-composition": "composition_prepared",
    "request-price": "priced",
    "generate": "generated",
    "prepare-review": "review_prepared",
    "build-review-scene": "review_built",
    "export-video": "video_exported",
    "render-video": "video_rendered",
    "export-case-study": "case_study_exported",
    "save-case-study": "case_study_saved",
}


class FilmStageError(RuntimeError):
    """Raised when a film stage is run out of order or state is invalid."""


@dataclass
class FilmPaths:
    project_id: str
    root: Path

    @classmethod
    def for_project(cls, out_root: str | Path, project_id: str) -> "FilmPaths":
        base = Path(out_root) / "film" / project_id
        return cls(project_id=project_id, root=base)

    @property
    def out_root(self) -> Path:
        return self.root.parent.parent

    @property
    def film_root(self) -> Path:
        return self.root.parent

    @property
    def shots_dir(self) -> Path:
        return self.root / "shots"

    @property
    def captures_dir(self) -> Path:
        return self.root / "captures"

    @property
    def composition_dir(self) -> Path:
        return self.root / "composition"

    @property
    def review_dir(self) -> Path:
        return self.root / "review"

    @property
    def export_dir(self) -> Path:
        return self.root / "export"

    @property
    def case_study_dir(self) -> Path:
        return self.root / "case-study"

    @property
    def state_path(self) -> Path:
        return self.root / "state.json"

    @property
    def timeline_json(self) -> Path:
        return self.root / "timeline.json"

    @property
    def timeline_blend(self) -> Path:
        return self.root / "timeline.blend"

    @property
    def captures_index(self) -> Path:
        return self.film_root / "captures" / "index.json"

    @property
    def captures_library(self) -> Path:
        return self.film_root / "captures"

    def shot_json(self, shot_id: str) -> Path:
        return self.shots_dir / f"{shot_id}.json"

    def shot_blend(self, shot_id: str) -> Path:
        return self.shots_dir / f"{shot_id}.blend"

    def capture_path(self, shot_id: str, name: str) -> Path:
        return self.captures_dir / shot_id / name

    def ensure_dirs(self) -> None:
        for d in (
            self.root,
            self.shots_dir,
            self.captures_dir,
            self.composition_dir,
            self.review_dir,
            self.export_dir,
            self.case_study_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def empty_state(project_id: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "project_id": project_id,
        "completed": {},
        "shots": {},
        "history": [],
    }


def load_state(paths: FilmPaths) -> dict[str, Any]:
    if not paths.state_path.is_file():
        return empty_state(paths.project_id)
    try:
        data = json.loads(paths.state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FilmStageError(f"corrupt state file {paths.state_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise FilmStageError(f"state file {paths.state_path} must be a JSON object")
    data.setdefault("completed", {})
    data.setdefault("shots", {})
    data.setdefault("history", [])
    return data


def save_state(paths: FilmPaths, state: dict[str, Any]) -> Path:
    paths.ensure_dirs()
    state["updated_at"] = _now()
    paths.state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return paths.state_path


def completed_stages(state: dict[str, Any]) -> set[str]:
    return set((state.get("completed") or {}).keys())


def require_stages(state: dict[str, Any], *stages: str, action: str = "") -> None:
    done = completed_stages(state)
    missing = [s for s in stages if s not in done]
    if missing:
        label = f" before '{action}'" if action else ""
        raise FilmStageError(
            "out of order: missing stage(s) "
            + ", ".join(missing)
            + label
            + f" (completed: {', '.join(sorted(done)) or 'none'})"
        )


def require_subcommand(state: dict[str, Any], subcommand: str) -> None:
    stage = SUBCOMMAND_STAGE.get(subcommand)
    if stage is None:
        raise FilmStageError(f"unknown film subcommand: {subcommand}")
    prerequisites = STAGE_PREREQUISITES.get(stage, ())
    require_stages(state, *prerequisites, action=subcommand)


def mark_stage(
    paths: FilmPaths,
    state: dict[str, Any],
    stage: str,
    *,
    subcommand: str | None = None,
    shot_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state.setdefault("completed", {})[stage] = {
        "at": _now(),
        "subcommand": subcommand or stage,
        "shot": shot_id,
        "details": details or {},
    }
    if shot_id:
        shots = state.setdefault("shots", {})
        entry = shots.setdefault(shot_id, {})
        entry[stage] = {"at": _now(), "details": details or {}}
    history = state.setdefault("history", [])
    history.append({"stage": stage, "subcommand": subcommand or stage, "shot": shot_id, "at": _now()})
    history[:] = history[-200:]
    save_state(paths, state)
    return state


def stage_complete(state: dict[str, Any], stage: str, *, shot_id: str | None = None) -> bool:
    if shot_id:
        return stage in (state.get("shots", {}).get(shot_id) or {})
    return stage in completed_stages(state)


def reset_stage(state: dict[str, Any], stage: str) -> None:
    (state.get("completed") or {}).pop(stage, None)


def iter_shots(state: dict[str, Any]) -> Iterable[str]:
    return (state.get("shots") or {}).keys()
