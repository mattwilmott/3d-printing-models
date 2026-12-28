# Render pipeline

Procedural Blender pipeline that turns the STLs in this repository into
product-style renders: clean studio and floating shots, build-plate and printer
interior views, lifelike domestic/Australian scenes, and outdoor setups.

Everything is generated from Python. No external models, textures, HDRIs or
licenced assets are downloaded — every scene is built from Blender primitives
and procedural materials, so renders are deterministic (seeded) and repeatable
in a container.

## Layout

```
renders/
  config.yaml            # manifest: models, parts, scenes, angles, tiers, curated picks
  assets/
    pbr/                 # vendored CC0 PBR texture sets (18 families, 1k JPG maps) + manifest.yaml
    hdri/                # vendored CC0 HDRIs (4 x 2k .hdr) + manifest.yaml
    CREDITS.md           # asset provenance and CC0 licensing
  materials/
    presets.py           # pure-Python filament preset table (shared with validators)
    filament.py          # Blender node graphs for FDM filament materials
    pbr.py               # PBR/HDRI manifest helpers, asset validation, image-based material + HDRI builders
  scenes/
    registry.py          # canonical scene names, styles, module + parameter mapping
    _props.py            # shared geometry/material helpers and Australian palettes
    *.py                 # one procedural scene module per scene/theme
  scripts/
    stl.py               # binary/ASCII STL parser and measurements
    camera.py            # angle presets, framing, look-at and deterministic seeds
    manifest.py          # manifest loader/validator
    render_model.py      # headless Blender entry point
    validate_assets.py   # manifest + STL + scene module validation
    validate_renders.py  # PNG + sidecar validation (working tree and gallery)
    gallery.py           # promote rendered PNGs into the curated gallery
    build_contact_sheet.py # labelled contact sheets for review
  tests/                 # pytest suite (unit + optional headless Blender smoke)
  out/                   # working renders (gitignored)
  gallery/               # curated, committed renders
```

## Requirements

* Blender (validated with 5.2.6 LTS) on `PATH` as `blender`
* Python 3 with PyYAML for the pure-Python scripts; Pillow + numpy for
  `validate_renders.py --check-content` and `build_contact_sheet.py`

Taskfile targets, pre-commit hooks, container images and CI workflows live in
the tooling layer and call the commands below. Set `BLENDER` to point at a
specific Blender binary if `blender` is not on `PATH`.

## Quick start

```bash
# 1. Validate the manifest, scene registry and STL files (no Blender needed)
python3 renders/scripts/validate_assets.py

# 2. Dry-run the job plan for a model
python3 renders/scripts/render_model.py --model wall-hook --scene studio_clean --dry-run

# 3. Render one shot (headless Blender, CPU Cycles)
blender -b --factory-startup -P renders/scripts/render_model.py -- \
  --model wall-hook --scene studio_clean --angles three_quarter \
  --tier preview --out renders/out

# 4. Render a whole model at preview quality
blender -b --factory-startup -P renders/scripts/render_model.py -- \
  --model 5-drive-nas-enclosure --tier preview --out renders/out

# 5. Validate the working output, promote curated shots, validate the gallery
python3 renders/scripts/validate_renders.py --out renders/out --check-content
python3 renders/scripts/gallery.py --from renders/out --to renders/gallery --curated
python3 renders/scripts/validate_renders.py --gallery renders/gallery --check-content
python3 renders/scripts/build_contact_sheet.py --src renders/gallery --out renders/gallery/_sheets
```

## Render CLI

```
blender -b --factory-startup -P renders/scripts/render_model.py -- [options]
```

| Flag | Description |
| --- | --- |
| `--model MODEL` | Model id, folder name, STL filename/stem, comma list, `all`, or the flag repeated. Required. |
| `--part PART` | Part id, STL filename/stem, comma list or `all`. Default: the model's primary part. |
| `--style STYLE` | `clean`, `printer`, `lifelike`, `household`, `outdoor`, comma list or `all`. |
| `--scene SCENE` | Scene name, comma list or `all`. |
| `--angles ANGLES` | Angle preset name, comma list or `all`. Default: the model's `angles`. |
| `--tier TIER` | `preview` (960×720, 24 samples) or `final` (1920×1440, 96 samples). |
| `--samples N` | Override Cycles samples. |
| `--resolution W` or `WxH` | Override resolution. A single width keeps the tier aspect ratio. |
| `--out DIR` | Output root (default `renders/out`). |
| `--skip-existing` | Skip jobs whose PNG already exists. |
| `--seed N` | Override the manifest base seed. |
| `--dry-run` | Print planned jobs as JSON lines and exit (works without Blender too). |
| `--pbr` / `--no-pbr` | Force PBR materials/HDRI on or off, overriding the tier config. |
| `--assets-root DIR` | Override the vendored assets root (default `renders/assets`). |
| `--manifest PATH` | Use an alternate `config.yaml`. |

Exit codes: `0` success, `1` render/validation failure, `2` bad arguments or
manifest errors. `--help` works both inside and outside Blender.

### Output layout

Working renders go under `renders/out` (gitignored):

```
renders/out/<model-id>/<part-id>/<scene>/<angle>.png
renders/out/<model-id>/<part-id>/<scene>/<angle>.json   # metadata sidecar
```

Every render writes a sidecar next to the PNG:

```json
{
  "schema_version": 1,
  "model": "wall-hook", "model_name": "Wall Hook",
  "part": "WallHook-Hook", "part_name": "Wall Hook", "stl": "WallHook-Hook.stl",
  "style": "clean", "scene": "studio_clean", "angle": "three_quarter",
  "tier": "preview", "commit": "<git HEAD sha at render time>",
  "resolution": [960, 720], "samples": 24, "seed": 12345,
  "engine": "CYCLES",
  "camera": {"location": [...], "target": [...], "euler": [...], "lens": 50, "...": "..."},
  "material": {"preset": "petg", "colour": "#2C6E8F", "name": "..."},
  "scene_params": {"printer": "bambulab_p2s"},
  "settings": {"view_transform": "AgX", "...": "..."},
  "placement": {"slot": "...", "rotation_deg": [...], "mount": "wall", "...": "..."},
  "slot": [0.0, 0.0, 0.0],
  "render_seconds": 12.3,
  "blender_version": "5.2.6 LTS"
}
```

The `commit` field is taken from `git rev-parse HEAD` in this repository; it
is `"unknown"` outside git and `validate_renders.py` flags it as an error.

## Curated gallery

`python3 renders/scripts/gallery.py --from renders/out --to renders/gallery`
copies rendered PNGs into the committed gallery:

```
renders/gallery/<model-id>/<style>/<scene>-<angle>.png    # primary part
renders/gallery/<model-id>/<part-id>/<style>/<scene>-<angle>.png  # other parts
```

`--curated` restricts promotion to the `curated` list in `renders/config.yaml`.
Each gallery image gets an enriched sidecar recording the source path, whether
it was curated, whether it is the primary part, and the SHA-256 of the PNG.

Useful flags: `--model`, `--style`, `--scene` (comma lists or `all`),
`--dry-run`, `--json`.

## Manifest (`renders/config.yaml`)

Top-level keys (version 1):

| Key | Purpose |
| --- | --- |
| `repository.models_root` | Root for model folders relative to the repo root (`.`). |
| `repository.output_root` | Working render root (`renders/out`). |
| `repository.gallery_root` | Curated gallery root (`renders/gallery`). |
| `defaults` | Fallback `tier`, `material`, `colour`, `angles`, `seed`, `pbr` (`final`\|`always`\|`off`). |
| `tiers` | `preview` and `final`, each with `resolution: [w, h]`, `samples` and `pbr` (bool). |
| `assets` | `root` (`renders/assets`), `pbr_manifest` (`pbr/manifest.yaml`) and `hdri_manifest` (`hdri/manifest.yaml`) relative to `root`. |
| `printers` | Printer profiles (`bambulab_p2s`, `elegoo_centauri_carbon`) with label, `build_plate_mm`, `enclosure`, `ams`. |
| `models` | One entry per model folder (see below). |

Each model entry:

```yaml
- id: "wall-hook"              # stable id used in paths
  name: "Wall Hook"
  folder: "WallHook"           # folder under models_root
  description: "..."
  material: "petg"             # default print preset for parts
  colour: "#2C6E8F"            # default filament colour
  printers: ["bambulab_p2s"]
  angles: [three_quarter, front, side, top, detail]
  scenes: [studio_clean, floating, ...]   # must exist in the scene registry
  parts:
    - id: "WallHook-Hook"      # also the output directory name
      name: "Wall Hook"
      file: "WallHook-Hook.stl"
      primary: true            # at most one; used by default and flat gallery paths
      material: "petg"         # optional override
      colour: "#2C6E8F"        # optional override
      rotation_deg: [0, 0, -90]  # optional, baked into the imported mesh
      mount: wall              # optional: "floor" (default) or "wall"
  curated:
    - {scene: studio_clean, angle: three_quarter}
```

`validate_assets.py` checks: manifest structure, unique ids, existing model
folders and STL files, every referenced scene/printer/material/angle, the scene
module files, the PBR/HDRI asset manifests (files present, sha256 checksums,
required families, 96 MiB size budget), and parses each STL for triangle count
and dimensions. Run `--json` for a machine-readable report or
`--skip-pbr-hashes` to skip checksum verification for a fast check. Other flags:
`--skip-stl`, `--manifest PATH`.

```bash
# Verify vendored PBR/HDRI assets (wired to `task assets:verify` in the Taskfile)
python3 renders/scripts/validate_assets.py
python3 renders/scripts/validate_assets.py --skip-pbr-hashes   # fast, no sha256
```

## Scenes

Styles and scene names (28 registry entries, 27 modules):

| Style | Scenes |
| --- | --- |
| `clean` | `studio_clean`, `floating` |
| `printer` | `build_plate`, `printer_interior_bambulab_p2s`, `printer_interior_elegoo_centauri_carbon` (module `printer_interior`, param `printer`) |
| `lifelike` | `lifelike_bench`, `homelab_pc`, `home_office`, `office`, `server_room`, `engine_bay`, `car_dashboard_patrol`, `car_dashboard_forester` (module `car_dashboard`, param `theme`) |
| `household` | `loungeroom`, `bathroom`, `laundry`, `bedroom`, `kids_bedroom`, `play_room`, `garage` |
| `outdoor` | `outdoor_backyard`, `outdoor_beach`, `outdoor_golf_course`, `outdoor_racetrack`, `outdoor_pool`, `outdoor_garden_shed`, `outdoor_seating_area`, `outdoor_driveway` |

Each scene module exposes `build(scene, params) -> dict` and returns placement
metadata (`scene_meta(...)`): model slot location/rotation, floor or wall
mount, camera target/crop/margin/azimuth/elevation overrides, and exposure.
`render_model.py` imports the STL, scales mm → m, centres it on the `MODEL_SLOT`
empty according to the returned placement, assigns the filament material, sets
cameras for each angle preset, applies the scene's exposure/view settings and
renders with Cycles on CPU (fixed seed).

Scene contents follow Australian norms: summer Christmas (no snow, fireplaces
or radiators), 240 V GPOs with individual switches, metric dimensions, right-
hand-drive vehicles, Colorbond/weatherboard homes, Hills hoist, Australian
flora, Southern Hemisphere seasons and time-of-day sun presets.

### Angles

`hero` (alias of `three_quarter`, 38°, 24°), `three_quarter` (38°, 24°), `front` (0°, 10°), `side` (90°, 10°),
`rear` (155°, 22°), `top` (20°, 68°), `detail` (−32°, 16°), `hero_low` (30°, 6°),
`left` (−90°, 10°) — azimuth, elevation in degrees relative to the slot's
front axis. Wall-mounted parts clamp the azimuth to ±80° and elevation to
−20°…72°.

### Printer profiles

`printer_interior_bambulab_p2s` renders the model on the build plate inside a
Bambu Lab P2S-class enclosed printer (gantry, toolhead, AMS feed tube, chamber
lighting). `printer_interior_elegoo_centauri_carbon` renders the Elegoo
Centauri Carbon equivalent (no AMS).

## Materials

Filament presets in `renders/materials/presets.py` (`petg`, `petg_hs_matte`,
`petg_cf`, `pla`, `pla_silk`, `tpu`), each parameterised by colour. They
provide principled BSDF values plus procedural layer-line bump and optional
speckle/colour variation for carbon-fibre fills. Models and parts select a
preset and hex colour in the manifest.

### PBR assets and HDRI (final tier)

Final-tier renders upgrade from pure procedural shading to a hybrid PBR
pipeline; preview-tier renders stay procedural for speed and do not touch the
assets.

* **Vendored CC0 assets** live under `renders/assets/` (see
  [`renders/assets/CREDITS.md`](assets/CREDITS.md)). All come from Poly Haven
  under CC0 1.0, stored in-repo so local/container/CI renders work offline:
  * `pbr/` — 18 texture families at 1k (`albedo`, `normal`, `roughness`, `ao`,
    plus `metal` where applicable): `plastic`, `plastic_matte`, `wood`,
    `plaster_paint`, `tile`, `metal_brushed`, `metal_painted`, `fabric`,
    `carpet`, `concrete`, `rubber`, `grass`, `sand`, `bark`, `leaves`,
    `gravel`, `asphalt`, `brick`. `pbr/manifest.yaml` lists each family's maps,
    bytes, sha256 and license.
  * `hdri/` — 2k `.hdr` environments: `studio_softbox`, `interior`,
    `overcast_outdoor`, `golden_hour_outdoor` (`hdri/manifest.yaml`).
  * Total asset budget: 96 MiB (`pbr.TOTAL_SIZE_BUDGET_BYTES`), checked by
    `validate_assets.py`.
* **Printed model** — still uses the procedural filament graph, but final tier
  merges the `final:` overrides in `presets.py` (finer roughness variation,
  micro noise, subtle subsurface/anisotropy where the material warrants it).
  The model itself has no PBR texture set because STL meshes have no UVs.
* **Scene materials** — `renders/materials/pbr.py` builds image-based
  Principled materials with box projection (so un-UV'd primitives work) and
  tints albedo with the scene's base colour. `_props.M(name, colour, family=...)`
  and `bump_material(..., family=...)` route tagged surfaces (floors, walls,
  weatherboard, Colorbond, decks, grass, paving, foliage, fabric, metals, …)
  to the matching PBR family, with sensible name-based fallbacks when a scene
  doesn't tag explicitly. Blender's bundled procedural nodes remain for
  emissive, transparent and water surfaces.
* **HDRI lighting** — studio and lifelike scenes pass `hdri="..."` to
  `_props.scene_world`, which adds the HDRI through
  `blender_utils.world_with_hdri` (environment texture + mapping, camera rays
  keep the configured flat backdrop colour when `keep_background=True`). If the
  HDRI cannot be loaded the scene falls back to its procedural colour/sky world.
* **Tier gating** — `defaults.pbr: final` plus `tiers.preview.pbr: false` and
  `tiers.final.pbr: true` in `config.yaml`. Override per run with `--pbr` or
  `--no-pbr`. If assets are missing or invalid at final tier, the render logs a
  warning and falls back to procedural materials/lighting instead of failing.
* **Sidecar** — every final-tier sidecar records PBR usage: `material.pbr`,
  `material.final`, `material.families` (resolved PBR families used),
  `material.hdri`, and a top-level `pbr: {requested, enabled, families, hdri}`.
  Preview renders report `pbr.requested: false`, `enabled: false`, empty
  families and `hdri: null`.

## Tests

```bash
python3 -m pytest renders/tests -q
```

* `test_core.py` — manifest, STL parsing, camera math, job planning, validators,
  gallery and contact sheets. Pure Python, fast.
* `test_pbr.py` — PBR/HDRI manifest loading and sha256 validation, asset
  budget, tier gating matrix, family fallback, final preset merge, `hero` angle
  alias and the PBR section of `validate_assets.py --json`. Pure Python, fast.
* `test_blender_smoke.py` — headless renders at 160×120 / 4 samples: preview
  and `--skip-existing`; final tier asserting `material.pbr`, families and
  `hdri == "studio_softbox"`; preview staying procedural; and final tier
  falling back cleanly with `--assets-root` pointing at a missing directory.
  Skips automatically when `blender` is not on `PATH`; set
  `RENDERS_SKIP_BLENDER=1` to force-skip, or `BLENDER` to select a binary.

## OCIO note

Some Blender builds (including the validated 5.2.6 LTS) bundle an OCIO config
whose `ocio_profile_version` is newer than the linked OpenColorIO library,
which makes colour management fall back or warn. `render_model.py` detects
this, copies the bundled config into `renders/build/ocio`, downgrades the
profile version, symlinks the LUTs and re-executes Blender with `OCIO` set
(idempotent via `RENDERS_OCIO_ACTIVE=1`). Set `RENDERS_DISABLE_OCIO_FIX=1` to
skip the patch. `[OpenColorIO Warning]` lines in stderr are harmless.

## Related tooling

Taskfile, pre-commit hooks, container definitions and GitHub Actions workflows
are maintained separately and invoke the commands documented above.
