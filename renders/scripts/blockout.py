#!/usr/bin/env python3
"""Create a graybox blockout scene from a brief, description or brief YAML.

Run inside headless Blender:

    blender -b --factory-startup -P renders/scripts/blockout.py -- \
        [--brief renders/scenes/briefs/studio_hero.yaml | --description "text"] \
        [--density Simple|Medium|Detailed] [--llm-model MODEL] \
        [--colours|--no-colours] [--camera|--no-camera] [--lights|--no-lights] \
        [--props|--no-props] [--out renders/out/blockout] [--save-blend] [--render|--no-render] \
        [--resolution 640x480] [--samples 12] [--tier preview|final] \
        [--seed N] [--aspect 1.3333] [--offline] [--env-file PATH]

``--plan-only`` runs without Blender and writes the JSON plan + prints a summary.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from renders.llm.generate import generate_blockout  # noqa: E402
from renders.llm.schema import SchemaError  # noqa: E402
from renders.scripts.manifest import ManifestError, load_manifest  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "renders" / "config.yaml"
DEFAULT_OUT = REPO_ROOT / "renders" / "out" / "blockout"


def _raw_args(argv: list[str] | None = None) -> list[str]:
    argv = sys.argv if argv is None else argv
    if "--" in argv:
        return argv[argv.index("--") + 1 :]
    return argv[1:]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blockout.py", description=__doc__.split("\n\n")[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--brief", help="Brief YAML/JSON file")
    source.add_argument("--description", help="Free-text scene description")
    parser.add_argument("--density", choices=["Simple", "Medium", "Detailed", "simple", "medium", "detailed"], help="Blockout density")
    parser.add_argument("--llm-model", default=None, help="LiteLLM model id (enables the LLM path; offline fallback otherwise)")
    parser.add_argument("--colours", dest="colours", action="store_true", default=None, help="Use group colours")
    parser.add_argument("--no-colours", dest="colours", action="store_false", help="Render geometry in uniform grey")
    parser.add_argument("--camera", dest="camera", action="store_true", default=None, help="Create a camera")
    parser.add_argument("--no-camera", dest="camera", action="store_false", help="Skip camera creation")
    parser.add_argument("--lights", dest="lights", action="store_true", default=None, help="Create lights")
    parser.add_argument("--no-lights", dest="lights", action="store_false", help="Skip lights")
    parser.add_argument("--props", dest="props", action="store_true", default=None, help="Place library props suited to the scene (default on)")
    parser.add_argument("--no-props", dest="props", action="store_false", help="Skip library props")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Output directory (default renders/out/blockout)")
    parser.add_argument("--save-blend", dest="save_blend", action="store_true", default=True, help="Save the blockout .blend")
    parser.add_argument("--no-save-blend", dest="save_blend", action="store_false", help="Do not save a .blend")
    parser.add_argument("--render", dest="render", action="store_true", default=True, help="Render a preview PNG")
    parser.add_argument("--no-render", dest="render", action="store_false", help="Do not render a PNG")
    parser.add_argument("--plan-only", action="store_true", help="Write JSON plan without Blender")
    parser.add_argument("--resolution", default=None, help="Render resolution WxH (default 640x480 or tier default)")
    parser.add_argument("--samples", type=int, default=None, help="Cycles samples (default 12 or tier default)")
    parser.add_argument("--tier", choices=["preview", "final"], default="preview", help="Quality tier defaults")
    parser.add_argument("--seed", type=int, default=None, help="Override the brief/plan seed")
    parser.add_argument("--aspect", type=float, default=4.0 / 3.0, help="Camera aspect used for framing distance")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="Path to renders/config.yaml")
    parser.add_argument("--offline", action="store_true", help="Force the deterministic offline template (skip LLM)")
    parser.add_argument("--env-file", default=None, help="Path to a .env file for LLM credentials")
    parser.add_argument("--title", default=None, help="Override blockout title / output slug")
    return parser


def _slug(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value).strip("-")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned or "blockout"


def _generate(args: argparse.Namespace, manifest) -> "object":
    density = args.density.capitalize() if args.density else None
    brief_input = args.brief if args.brief else args.description
    spec = generate_blockout(
        brief_input,
        density=density,
        llm_model=args.llm_model,
        use_llm=False if args.offline else None,
        env_file=args.env_file,
        config=manifest.raw if manifest is not None else None,
    )
    if args.seed is not None:
        spec.seed = int(args.seed)
    if args.title:
        spec.title = args.title
    return spec


def main(argv: list[str] | None = None) -> int:
    raw = _raw_args(argv)
    parser = build_parser()
    args = parser.parse_args(raw)

    try:
        manifest = load_manifest(args.manifest) if Path(args.manifest).exists() else None
    except ManifestError as exc:
        print(f"error: invalid manifest: {exc}", file=sys.stderr)
        return 2

    try:
        spec = _generate(args, manifest)
    except (SchemaError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    from renders.stage.blockout import build_blockout, plan_blockout

    aspect = args.aspect
    resolution = args.resolution or ("1920x1440" if args.tier == "final" else "640x480")
    samples = args.samples if args.samples is not None else (64 if args.tier == "final" else 12)
    try:
        w_s, h_s = resolution.lower().split("x", 1)
        aspect = float(w_s) / float(h_s)
    except Exception:
        pass

    plan = plan_blockout(
        spec,
        colours=args.colours,
        camera_enabled=args.camera,
        lights_enabled=args.lights,
        props=args.props,
        aspect=aspect,
    )

    if args.plan_only:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{_slug(args.title or spec.title)}.json"
        path.write_text(json.dumps(plan.to_dict(), indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path} ({len(plan.objects)} objects, {len(plan.groups)} groups)")
        return 0

    try:
        import bpy  # noqa: F401
    except Exception:
        print(
            "error: blockout.py must run inside Blender (blender -b --factory-startup -P renders/scripts/blockout.py -- ...). "
            "Use --plan-only for the pure-Python plan.",
            file=sys.stderr,
        )
        return 2

    from renders.scripts.render_model import _ensure_ocio

    _ensure_ocio(raw)
    # If _ensure_ocio re-executed Blender the original args are passed through;
    # OCIO is now active (or the fix is unavailable) and execution continues here.

    artefacts = build_blockout(
        spec,
        args.out,
        colours=args.colours,
        camera=args.camera,
        lights=args.lights,
        props=args.props,
        save_blend=args.save_blend,
        render=args.render,
        resolution=resolution,
        samples=samples,
        seed=spec.seed,
        name=args.title,
        extra_settings={"tier": args.tier, "source": spec.source},
    )
    print(json.dumps(artefacts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
