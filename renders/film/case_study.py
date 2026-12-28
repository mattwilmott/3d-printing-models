"""Case-study export: recipe, costs and media bundled into a sanitised ZIP.

Pure Python. Media files are copied (and optionally re-encoded/trimmed by the
caller before export); all JSON metadata passes through
:func:`renders.film.sanitize.sanitize` so no credentials, identifiers or local
absolute paths leak into the archive.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from renders.film.sanitize import find_leaks, sanitize

CASE_STUDY_SCHEMA = 1


@dataclass
class CaseStudyManifest:
    project_id: str
    title: str
    created_at: str
    files: list[dict[str, Any]] = field(default_factory=list)
    recipe: dict[str, Any] = field(default_factory=dict)
    costs: dict[str, Any] = field(default_factory=dict)
    media: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": CASE_STUDY_SCHEMA,
            "project_id": self.project_id,
            "title": self.title,
            "created_at": self.created_at,
            "files": list(self.files),
            "recipe": dict(self.recipe),
            "costs": dict(self.costs),
            "media": list(self.media),
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_recipe(
    project: dict[str, Any],
    *,
    scene_plan: dict[str, Any] | None = None,
    pipeline: dict[str, Any] | None = None,
    commit: str | None = None,
) -> dict[str, Any]:
    """Assemble a reproducible recipe dict from project + stage artefacts."""
    recipe: dict[str, Any] = {
        "schema_version": CASE_STUDY_SCHEMA,
        "project": sanitize(project),
        "pipeline": sanitize(pipeline or {}),
        "scene_plan": sanitize(scene_plan or {}),
    }
    if commit:
        recipe["commit"] = commit
    recipe["generated_at"] = _now()
    return recipe


def build_costs(estimate: dict[str, Any] | None, *, spent: float = 0.0, note: str | None = None) -> dict[str, Any]:
    payload = {
        "schema_version": CASE_STUDY_SCHEMA,
        "provider": (estimate or {}).get("provider", "local-estimate"),
        "currency": (estimate or {}).get("currency", "AUD"),
        "spend": float(spent),
        "network": False,
        "estimate": sanitize(estimate or {}),
    }
    if note:
        payload["note"] = note
    return payload


def export_case_study(
    paths: Any,
    *,
    project: dict[str, Any],
    media: list[Path],
    estimate: dict[str, Any] | None = None,
    scene_plan: dict[str, Any] | None = None,
    pipeline: dict[str, Any] | None = None,
    commit: str | None = None,
    project_root: str | Path | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Write ``case-study/`` with sanitised media copies, recipe, costs, README, manifest."""
    out_dir = Path(paths.case_study_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    media_dir = out_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    root = str(Path(project_root).resolve()) if project_root else None

    copied: list[dict[str, Any]] = []
    names: set[str] = set()
    for src in media:
        src_path = Path(src)
        if not src_path.is_file():
            continue
        name = src_path.name
        if name in names:
            stem, suffix = src_path.stem, src_path.suffix
            idx = 2
            while f"{stem}-{idx}{suffix}" in names:
                idx += 1
            name = f"{stem}-{idx}{suffix}"
        names.add(name)
        dest = media_dir / name
        shutil.copy2(src_path, dest)
        copied.append(
            {
                "name": name,
                "bytes": dest.stat().st_size,
                "sha256": sha256_file(dest),
            }
        )

    recipe = build_recipe(project, scene_plan=scene_plan, pipeline=pipeline, commit=commit)
    if extra_metadata:
        recipe["extra"] = sanitize(extra_metadata)
    costs = build_costs(estimate)
    manifest = CaseStudyManifest(
        project_id=str(project.get("project_id") or paths.project_id),
        title=str(project.get("title") or paths.project_id),
        created_at=_now(),
        files=copied,
        recipe=recipe,
        costs=costs,
        media=[c["name"] for c in copied],
    )
    manifest_dict = manifest.to_dict()
    (out_dir / "recipe.json").write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8")
    (out_dir / "costs.json").write_text(json.dumps(costs, indent=2) + "\n", encoding="utf-8")
    (out_dir / "manifest.json").write_text(json.dumps(manifest_dict, indent=2) + "\n", encoding="utf-8")
    readme = _render_readme(manifest_dict)
    (out_dir / "README.md").write_text(readme, encoding="utf-8")
    return {
        "dir": str(out_dir),
        "manifest": manifest_dict,
        "files": copied,
        "sanitised": True,
        "project_root": root,
    }


def _render_readme(manifest: dict[str, Any]) -> str:
    lines = [
        f"# {manifest.get('title') or manifest.get('project_id')} — case study",
        "",
        f"Generated {manifest.get('created_at', '')}.",
        "",
        "## Media",
        "",
    ]
    media = manifest.get("media") or []
    if media:
        lines += [f"- `media/{name}`" for name in media]
    else:
        lines.append("_No media files were exported._")
    lines += [
        "",
        "## Contents",
        "",
        "- `recipe.json` — reproducible project/pipeline recipe (sanitised)",
        "- `costs.json` — local render-time/cost estimate (no spend, no network)",
        "- `manifest.json` — file inventory with SHA-256 checksums",
        "",
        "Credentials, identifiers and local absolute paths have been stripped.",
        "",
    ]
    return "\n".join(lines)


def save_case_study_zip(
    paths: Any,
    *,
    zip_name: str | None = None,
) -> dict[str, Any]:
    """Zip the exported ``case-study/`` directory and verify it contains no leaks."""
    out_dir = Path(paths.case_study_dir)
    if not out_dir.is_dir():
        raise FileNotFoundError(f"case-study directory not found: {out_dir}")
    name = zip_name or f"{paths.project_id}-case-study.zip"
    zip_path = out_dir / name
    entries: list[str] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(out_dir.rglob("*")):
            if not file.is_file() or file == zip_path:
                continue
            arcname = str(file.relative_to(out_dir)).replace("\\", "/")
            if arcname.startswith("case-study/") and arcname.endswith(".zip"):
                continue
            zf.write(file, arcname)
            entries.append(arcname)
    verification = verify_zip(zip_path)
    return {
        "zip": str(zip_path),
        "bytes": zip_path.stat().st_size,
        "sha256": sha256_file(zip_path),
        "entries": entries,
        "verified": verification["ok"],
        "leaks": verification["leaks"],
    }


def verify_zip(zip_path: str | Path) -> dict[str, Any]:
    """Validate a case-study ZIP and scan text metadata for leaks."""
    path = Path(zip_path)
    leaks: list[str] = []
    entries: list[str] = []
    ok = True
    if not path.is_file():
        return {"ok": False, "entries": [], "leaks": ["zip file missing"]}
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
            if bad is not None:
                ok = False
                leaks.append(f"corrupt zip entry: {bad}")
            for info in zf.infolist():
                entries.append(info.filename)
                if info.is_dir():
                    continue
                if info.filename.endswith((".json", ".md", ".txt", ".yaml", ".yml")):
                    try:
                        text = zf.read(info).decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    if info.filename.endswith(".json"):
                        try:
                            parsed = json.loads(text)
                            leaks.extend(f"{info.filename}: {leak}" for leak in find_leaks(parsed))
                        except ValueError:
                            leaks.extend(f"{info.filename}: {leak}" for leak in find_leaks(text))
                    else:
                        leaks.extend(f"{info.filename}: {leak}" for leak in find_leaks(text))
    except zipfile.BadZipFile as exc:
        return {"ok": False, "entries": entries, "leaks": [f"bad zip: {exc}"]}
    required = {"recipe.json", "costs.json", "manifest.json", "README.md"}
    missing = sorted(required - set(entries))
    if missing:
        ok = False
        leaks.append(f"missing required entries: {', '.join(missing)}")
    if leaks:
        ok = False
    return {"ok": ok, "entries": entries, "leaks": leaks}
