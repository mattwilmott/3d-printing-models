#!/usr/bin/env python3
"""Generate a scene brief or blockout spec from an LLM (or deterministic offline template).

Plain Python entry point (not run under Blender).

Blockout spec mode::

    python renders/scripts/generate_scene.py --brief renders/scenes/briefs/homelab_nas.yaml
    python renders/scripts/generate_scene.py --description "A tidy homelab rack with a NAS" --density Medium --out renders/out/blockout/homelab.json

Scene recommendation mode::

    python renders/scripts/generate_scene.py --recommend --model all

Outputs default to ``renders/out/recommendations/<model>.scene_plan.json`` and
``renders/out/recommendations/index.json`` unless ``--out`` is given.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as exc:  # pragma: no cover - PyYAML is a tooling dependency
    raise SystemExit("PyYAML is required to run generate_scene.py") from exc

try:
    import renders  # noqa: F401
except ImportError:  # pragma: no cover - direct script execution
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from renders.llm import client, generate  # noqa: E402
from renders.llm.schema import DENSITIES, SchemaError  # noqa: E402
from renders.scripts.manifest import load_manifest  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _add_llm_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--llm-model", default=None, help="Override LLM model id (e.g. gpt-4o-mini, claude-3-5-haiku)")
    parser.add_argument("--env-file", default=None, help="Path to .env file (default: repo root .env)")
    parser.add_argument("--max-retries", type=int, default=None, help="JSON validation retry attempts")
    parser.add_argument("--offline", "--no-llm", dest="offline", action="store_true", help="Force the offline fallback")
    parser.add_argument("--json", action="store_true", help="Emit JSON on stdout")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", default=str(REPO_ROOT / "renders" / "config.yaml"), help="Path to config.yaml")
    _add_llm_args(parser)

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--brief", help="Path to a brief YAML file")
    mode.add_argument("--description", help="Free-text scene description (no brief file needed)")
    mode.add_argument("--recommend", action="store_true", help="Recommend scenes/style/placement per model")

    parser.add_argument("--density", choices=DENSITIES, default=None, help="Blockout density override")
    parser.add_argument("--model", default="all", help="Model id/folder for --recommend (default: all)")
    parser.add_argument("--out", default=None, help="Output file (spec/recommendations) or directory for --recommend")
    parser.add_argument("--per-model-dir", default=None, help="Directory for per-model <model>.scene_plan.json files")
    return parser


def _load_config(path: str | Path) -> tuple[Any, dict[str, Any]]:
    manifest = load_manifest(path)
    return manifest, manifest.raw


def _blockout_mode(args: argparse.Namespace, manifest: Any, raw: dict[str, Any]) -> int:
    if not args.brief and not args.description:
        # Default to a tiny description so the CLI is friendly; error otherwise.
        return _error("one of --brief, --description or --recommend is required")
    if args.brief:
        brief_path = Path(args.brief)
        if not brief_path.is_absolute() and not brief_path.exists():
            candidate = manifest.stage_path("briefs_root", "renders/scenes/briefs") / args.brief
            if candidate.exists():
                brief_path = candidate
        if not brief_path.is_file():
            return _error(f"brief not found: {args.brief}")
        brief_obj = generate.load_brief(brief_path)
    else:
        brief_obj = generate.load_brief(brief_text=yaml.safe_dump({"description": args.description}))
    max_retries = args.max_retries
    if max_retries is None:
        max_retries = int(((raw.get("pipeline") or {}).get("llm") or {}).get("max_retries", 2) or 0)

    use_llm: bool | None = False if args.offline else None
    try:
        spec = generate.generate_blockout(
            brief_obj,
            llm_model=args.llm_model,
            density=args.density,
            use_llm=use_llm,
            env_file=args.env_file,
            max_retries=max_retries,
            config=raw,
        )
    except (SchemaError, client.LLMConfigError, client.LLMResponseError) as exc:
        return _error(str(exc), code=2)

    out_path = Path(args.out) if args.out else None
    if out_path and (out_path.suffix.lower() in (".yaml", ".yml", ".json")):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _write(out_path, spec.to_dict())
    elif out_path:
        out_dir = out_path if out_path.suffix == "" else out_path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        slug = _slug(spec.title or brief_obj.title or "blockout")
        out_path = out_dir / f"{slug}.blockout.json"
        _write(out_path, spec.to_dict())
    if args.json:
        print(json.dumps(spec.to_dict(), indent=2))
    else:
        print(f"blockout spec: {spec.title!r} source={spec.source} groups={len(spec.groups)} objects={spec.object_count}")
        if out_path:
            print(f"wrote {out_path}")
    return 0


def _recommend_mode(args: argparse.Namespace, manifest: Any, raw: dict[str, Any]) -> int:
    max_retries = args.max_retries
    if max_retries is None:
        max_retries = int(((raw.get("pipeline") or {}).get("llm") or {}).get("max_retries", 2) or 0)
    use_llm: bool | None = False if args.offline else None
    try:
        recs = generate.recommend_scenes(
            args.model,
            manifest=manifest,
            llm_model=args.llm_model,
            use_llm=use_llm,
            env_file=args.env_file,
            max_retries=max_retries,
            config=raw,
        )
    except KeyError as exc:
        return _error(str(exc))
    except (SchemaError, client.LLMConfigError, client.LLMResponseError) as exc:
        return _error(str(exc), code=2)

    out_is_file = bool(args.out and args.out.endswith((".json", ".yaml", ".yml")))
    if args.out:
        rec_root = Path(args.out)
        base_dir = rec_root.parent if out_is_file else rec_root
    else:
        rec_root = manifest.stage_path("recommendations", "renders/out/recommendations")
        base_dir = rec_root
    per_model_dir = Path(args.per_model_dir) if args.per_model_dir else base_dir / "models"
    if out_is_file:
        index_path = generate.write_recommendations(recs, rec_root, per_model_dir=per_model_dir)
    else:
        rec_root.mkdir(parents=True, exist_ok=True)
        index_path = generate.write_recommendations(recs, rec_root / "index.json", per_model_dir=per_model_dir)
    if args.json:
        payload: Any = recs[0].to_dict() if len(recs) == 1 else {"models": {r.model: r.to_dict() for r in recs}}
        print(json.dumps(payload, indent=2))
    else:
        for rec in recs:
            scenes = ", ".join(f"{p.scene}({p.priority})" for p in rec.scenes)
            print(f"{rec.model}: source={rec.source} scenes=[{scenes}]")
        print(f"wrote {index_path}")
        print(f"per-model plans: {per_model_dir}")
    return 0


def _slug(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value).strip("-")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned or "scene"


def _write(path: Path, payload: Any) -> None:
    if path.suffix.lower() in (".yaml", ".yml"):
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _error(message: str, code: int = 2) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manifest_path = Path(args.manifest)
    if not manifest_path.is_absolute():
        manifest_path = REPO_ROOT / manifest_path
    try:
        manifest, raw = _load_config(manifest_path)
    except Exception as exc:
        return _error(f"failed to load manifest {manifest_path}: {exc}")
    if args.recommend:
        return _recommend_mode(args, manifest, raw)
    return _blockout_mode(args, manifest, raw)


if __name__ == "__main__":
    raise SystemExit(main())
