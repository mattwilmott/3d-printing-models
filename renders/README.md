# Render pipeline

Blender pipeline that turns the STLs in this repository into product-style
renders and short films. Everything runs headless and deterministically:
scenes are built from Python, the optional PBR assets are vendored CC0 files,
and the LLM scene generator always has an offline deterministic fallback.

The pipeline is organised as stages:

```
brief YAML / description
        │  generate_scene.py  (LLM via litellm or offline template)
        ▼
blockout spec + plan  ──►  graybox .blend / preview PNG   (blockout.py)
        │
        ├─► final stills, gallery, contact sheets          (render_model.py, stills, gallery.py)
        ├─► 360 panorama + turntable orbit                 (render_360.py)
        ├─► MP4 clips                                      (render_clip.py)
        └─► local film production stages                   (film.py)
```

## Layout

```
renders/
  config.yaml                 # manifest: models, parts, scenes, angles, tiers, pipeline paths, clips, film
  llm/
    schema.py                 # strict SceneBrief / BlockoutSpec / SceneRecommendation schema + validation
    prompt.py                 # prompt builders
    client.py                 # litellm wrapper, .env loading, JSON extraction, retry
    template.py               # deterministic offline fallback (same schema)
    generate.py               # brief YAML -> spec, scene recommendations, catalogues
  stage/
    blockout.py               # pure-Python planner + headless Blender graybox builder
    placement.py              # props catalogue, deterministic selection + placement, GLB import
    environment360.py         # equirectangular panorama + turntable orbit renderer
    clip_render.py            # frame sequence renderer for clips / orbits
    clips.py                  # ffmpeg/ffprobe encode helpers, duration/fps math
    stills.py                 # final-tier stills collection, gallery promotion, contact sheets
  film/
    project.py, state.py, pipeline.py, estimate.py, sanitize.py, case_study.py
    demo.yaml                 # example film / shot definition
  assets/
    pbr/                      # vendored CC0 PBR texture sets (26 families, 1k JPG maps) + manifest.yaml
    hdri/                     # vendored CC0 HDRIs (7 x 2k .hdr) + manifest.yaml
    props/                    # procedural CC0 prop library (26 GLB files) + manifest.yaml + CREDITS.md
    CREDITS.md                # asset provenance and CC0 licensing
  materials/
    presets.py                # pure-Python filament preset table (shared with validators)
    filament.py               # Blender node graphs for FDM filament materials (incl. final-tier overrides)
    pbr.py                    # PBR/HDRI manifest helpers, asset validation, image-based material + HDRI builders
  scenes/
    registry.py               # canonical scene names, styles, module + parameter mapping
    _props.py                 # shared geometry/material helpers and Australian palettes
    *.py                      # one procedural scene module per scene/theme
    briefs/*.yaml             # example scene briefs
  scripts/
    stl.py                    # binary/ASCII STL parser and measurements
    camera.py                 # angle presets, framing, look-at and deterministic seeds
    manifest.py               # manifest loader/validator
    render_model.py           # headless Blender stills entry point
    generate_scene.py         # brief -> blockout spec / scene recommendations (plain Python)
    blockout.py               # blockout CLI (pure Python with --plan-only, Blender for build)
    render_360.py             # 360 panorama/orbit CLI (Blender)
    render_clip.py            # clip CLI (Blender)
    film.py                   # local film stage CLI
    fetch_pbr_assets.py       # optional CC0 PBR/HDRI fetch + checksum verify (plain Python)
    build_props.py            # rebuild procedural GLB props (Blender-only utility)
    validate_assets.py        # manifest + STL + scene + PBR/HDRI + props + brief + film validation
    validate_renders.py       # PNG + sidecar validation (working tree and gallery)
    gallery.py                # promote rendered PNGs into the curated gallery
    build_contact_sheet.py    # labelled contact sheets for review
  tests/                      # pytest suite (unit + optional headless Blender smoke)
  out/                        # working renders (gitignored)
  gallery/                    # curated, committed renders
```

## Requirements

* Blender (validated with 5.2.6 LTS) on `PATH` as `blender`. Set `BLENDER` to
  point at a specific binary.
* Python 3 with PyYAML for the pure-Python scripts; Pillow + numpy for
  `validate_renders.py --check-content` and `build_contact_sheet.py`.
* ffmpeg + ffprobe for clip encoding and validation (`render_clip.py`,
  `render_360.py` orbit mode, `film.py` capture/master/review stages).
* Optional, only for LLM generation: `litellm` and `python-dotenv`
  (`uv sync --extra llm` / `pip install litellm python-dotenv`). Without them
  everything still works using the deterministic offline template.

Blender scripts must be run as
`blender -b --factory-startup -P <script> -- <args>`. Plain-Python entry
points are `generate_scene.py`, `validate_assets.py`, `fetch_pbr_assets.py`,
and the pure-Python `film.py` subcommands; everything else imports `bpy` and
must run under Blender. `blockout.py --plan-only` and the `--dry-run` flags work
without Blender too.

---

## 1. LLM scene brief wrapper

`renders/llm/` turns a prose description or brief YAML into a strictly
validated `BlockoutSpec` (and recommends scenes/assets per model).

```bash
# Brief YAML -> blockout spec JSON (offline template if no LLM configured)
python3 renders/scripts/generate_scene.py --brief renders/scenes/briefs/homelab_nas.yaml \
  --out renders/out/blockout/homelab.json

# Free text
python3 renders/scripts/generate_scene.py --description "Tidy homelab rack with a NAS" \
  --density Medium --out renders/out/blockout/homelab.json

# Scene/style/prop recommendations for every model
python3 renders/scripts/generate_scene.py --recommend --model all
python3 renders/scripts/generate_scene.py --recommend --model wall-hook --json
```

Flags: `--brief`, `--description`, `--recommend`, `--density
{Simple,Medium,Detailed}`, `--model`, `--llm-model`, `--env-file`,
`--max-retries`, `--offline/--no-llm`, `--out`, `--per-model-dir`, `--json`,
`--manifest`.

Recommendations default to `renders/out/recommendations/<model>.scene_plan.json`
plus `index.json`; `--out` overrides the file (spec mode) or directory
(recommend mode). Without an LLM the recommender uses a deterministic
offline compatibility heuristic over scene/model tags and the props catalogue.

### LLM configuration

Copy `.env.example` to `.env` (gitignored) at the repo root:

```
LLM_MODEL=openai/gpt-4o-mini        # any LiteLLM model id
LLM_API_KEY=...                     # or a provider key such as OPENAI_API_KEY / ANTHROPIC_API_KEY
LLM_BASE_URL=                       # optional OpenAI-compatible/proxy base URL
```

Resolution order: explicit CLI `--llm-model` > process environment
(`LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`) > repo-root `.env` (loaded with
python-dotenv without overriding process env) > provider-specific keys known
to litellm. Passing `--llm-model` explicitly opts into the LLM and fails loudly
if no key is configured; otherwise the template fallback is used silently.
`pipeline.llm.enabled: true` in `config.yaml` enables the configured
`pipeline.llm.model` by default. LLM responses are extracted to JSON, validated
against the strict schema and retried up to `pipeline.llm.max_retries` times
(`--max-retries`); an invalid response falls back to the template with a note
recording why.

### Brief YAML reference

```yaml
title: "Homelab rack install"          # optional; derived from description when omitted
description: >-                        # required, non-empty prose
  Lifelike Australian homelab setup ...
reference_images: []                   # optional list of image paths (informational)
density: Medium                        # Simple | Medium | Detailed (aliases simple/medium/detailed)
llm_model: openai/gpt-4o-mini          # optional per-brief override
style: lifelike                        # clean | printer | lifelike | household | outdoor
subject_model: "5-drive-nas-enclosure" # model id/folder the blockout is for
angles: [three_quarter, detail]        # optional render angles recorded on the brief
colour: true                           # alias: colours; false renders uniform grey
camera: true                           # create a framed camera
lights: true                           # create default sun when the brief has no lights
seed: 20260702                         # deterministic seed
environment: homelab_pc                # canonical scene name used for prop placement
clips:                                 # optional clip definitions
  - name: hero_turntable
    frames: 48
    fps: 24
    motion: turntable
    angle: three_quarter
placements:                            # optional explicit prop placements (win over automatic)
  - asset: desk
    location: [1.2, 0.4, 0.0]
    rotation_deg: [0, 0, 0]
    scale: 1.0
```

Density controls the number of generated groups/objects: Simple 3–5, Medium
6–10, Detailed 10–20. Four example briefs live in `renders/scenes/briefs/`
(`studio_hero.yaml`, `homelab_nas.yaml`, `outdoor_driveway.yaml`,
`bench_detail.yaml`).

---

## 2. Blockout stage

```bash
# Preview PNG + .blend + plan JSON (Blender)
blender -b --factory-startup -P renders/scripts/blockout.py -- \
  --brief renders/scenes/briefs/homelab_nas.yaml --offline \
  --resolution 640x480 --samples 12 --out renders/out/blockout

# Plan only (pure Python, no Blender)
python3 renders/scripts/blockout.py --description "Studio graybox of a wall hook" --offline --plan-only

# Toggles
blender -b --factory-startup -P renders/scripts/blockout.py -- \
  --brief renders/scenes/briefs/studio_hero.yaml --offline \
  --no-colours --no-camera --no-lights --no-props --no-render --save-blend
```

Flags: `--brief | --description` (one required), `--density`, `--llm-model`,
`--colours/--no-colours`, `--camera/--no-camera`, `--lights/--no-lights`,
`--props/--no-props` (library props, default on), `--out` (default
`renders/out/blockout`), `--save-blend/--no-save-blend`, `--render/--no-render`,
`--plan-only`, `--resolution WxH`, `--samples`, `--tier`, `--seed`, `--aspect`,
`--title`, `--manifest`, `--offline`, `--env-file`.

The pure-Python `plan_blockout(spec, ...)` emits groups, primitives (box,
cylinder, plane, sphere, cone, torus), palette colours, bounds, a framed
camera (distance search that fits every corner) and a light plan (default sun if
the spec has none and lights are on). When the spec has an `environment` (or
`style`) it also selects and places props from the asset library suited to that
scene, around the subject and away from the camera; explicit `placements` in
the brief always win and suppress automatic selection. `--no-props` disables
this. `build_blockout` then builds `Blockout_<group>_<id>` meshes, imports the
selected GLBs as `Prop_<id>`, and saves:

```
renders/out/blockout/<slug>.json            # plan + blender block (objects, camera, lights, props)
renders/out/blockout/<slug>.blend           # unless --no-save-blend
renders/out/blockout/<slug>-render.png      # unless --no-render
```

---

## 3. Asset library (`renders/assets/props/`)

A library of procedurally generated CC0 props (no downloaded models) saved as
single-mesh GLB files with simple Principled materials. `manifest.yaml` lists
each prop's `id`, `name`, `category` (`studio`, `homelab`, `office`, `workshop`,
`household`, `outdoor`), `tags`, `description`, `files`, `bounds`
(`min_m`/`max_m`/`size_m`, metres), `placement` (`default_z`, `wall_mount`,
`collision_radius_m`, `scale`) and `materials`. `CREDITS.md` records the
procedural origin and CC0 licence.

Current props (26): studio_cyclorama, studio_pedestal, studio_softbox,
server_rack, pc_case, cable_tray, desk, monitor, plant, shelf, workbench,
wall_shelf, outdoor_table, outdoor_chair, drone, planter_box, hills_hoist,
bbq, toolbox, filament_spool, lounge_sofa, coffee_table, laundry_tub,
bathroom_vanity, bed, toy_blocks.

`renders/stage/placement.py` provides:

* `load_props_manifest()`, `load_asset_catalogue()` — load manifest + entries
  with resolved file paths and bounds.
* `validate_props_manifest(path, check_files, check_hashes, check_bounds)` —
  schema, file existence, sha256 and GLB bounds checks (used by
  `validate_assets.py`).
* `select_assets(categories, tags, ids, exclude_ids, catalogue, seed, max_count)`
  — deterministic, seed-based selection.
* `plan_placements(chosen, subject_radius, camera_azimuth_deg, seed, ...)` —
  non-colliding transforms on a ring outside the subject and away from the
  camera; wall-mounted props pin to the wall; platform pairs stack props on
  desks/tables.
* `placement_for_scene(scene_name, style, ...)` — `SCENE_PROP_QUERIES` maps all
  28 canonical scenes (plus style fallbacks) to categories/tags/ids/max counts.
* `import_prop(...)`, `apply_placements(placements, props_root=..., catalogue=...)`
  — Blender-side GLB import as `Prop_<id>` objects.

Rebuild or extend the library offline with the deterministic procedural builder
(no network, no external assets):

```bash
blender -b --factory-startup -P renders/scripts/build_props.py -- --list
blender -b --factory-startup -P renders/scripts/build_props.py -- --force --update-bounds
blender -b --factory-startup -P renders/scripts/build_props.py -- --only desk,monitor --force
```

`--update-bounds` rewrites `bounds` in `manifest.yaml` for the rebuilt props.
Props are modelled from a bottom-centre origin (wall mounts: mounting plane at
`y = 0`, body towards `-Y`).

---

## 4. Stills, gallery and contact sheets

`render_model.py` (unchanged CLI) renders the curated product stills; see the
Render CLI section below. `renders/stage/stills.py` adds final-tier stills
publication helpers (pure Python, importable without Blender):

* `collect_stills(out_root, manifest, final_only=True, require_pbr=False, models=None, scenes=None)`
* `write_stills_manifest(entries, path, root=out_root)` — JSON manifest with
  relative paths and sha256 per still.
* `promote_stills(manifest, out_root, gallery_root, models=None, scenes=None)` —
  promotes final-tier stills into `renders/gallery/`.
* `build_contact_sheets(entries, out_dir, cols=4)` — labelled contact sheets
  via `build_contact_sheet.py`.

```bash
blender -b --factory-startup -P renders/scripts/render_model.py -- \
  --model wall-hook --scene studio_clean --angles hero --tier final --pbr --out renders/out
python3 renders/scripts/gallery.py --from renders/out --to renders/gallery --curated
python3 renders/scripts/build_contact_sheet.py --src renders/gallery --out renders/gallery/_sheets
```

---

## 5. 360 environments

`render_360.py` (Blender) renders an equirectangular 360° panorama and/or a
turntable orbit clip of a model in a scene.

```bash
# Both pano + orbit, preview
blender -b --factory-startup -P renders/scripts/render_360.py -- \
  --model wall-hook --scene studio_clean --mode both --out renders/out

# Panorama only, EXR, explicit resolution
blender -b --factory-startup -P renders/scripts/render_360.py -- \
  --model 5-drive-nas-enclosure --part Drive_Cage_-_V2 --scene homelab_pc \
  --mode pano --format exr --resolution 2048x1024 --out renders/out

# Dry-run plan (works without Blender)
python3 renders/scripts/render_360.py --model wall-hook --scene studio_clean --dry-run
```

Flags: `--model` (id/folder/stem, comma list, `all`), `--part`, `--scene`,
`--tier preview|final`, `--mode pano|orbit|both`, `--frames`, `--fps`,
`--angle`, `--format png|exr`, `--resolution WxH`, `--orbit-resolution WxH`,
`--samples`, `--seed`, `--out`, `--manifest`, `--pbr/--no-pbr`,
`--assets-root`, `--skip-existing`, `--no-encode`, `--dry-run`.

Outputs:

```
renders/out/<model>/<part>/environments/<scene>/pano.png|pano.exr
renders/out/<model>/<part>/environments/<scene>/pano.json         # sidecar
renders/out/<model>/<part>/environments/<scene>/orbit/frame_0001.png ...
renders/out/<model>/<part>/environments/<scene>/orbit.mp4
renders/out/<model>/<part>/environments/<scene>/orbit.json        # sidecar
renders/out/<model>/<part>/environments/<scene>/environment.json  # summary
```

Defaults come from `environments.defaults` (mode `both`, pano 4096×2048, orbit
24 frames at 640×480, 24 fps).

---

## 6. Clips

`render_clip.py` (Blender) renders a frame sequence and encodes H.264 MP4 via
ffmpeg, then validates the result with ffprobe.

```bash
blender -b --factory-startup -P renders/scripts/render_clip.py -- \
  --model wall-hook --scene studio_clean --preset hero_turntable \
  --frames 24 --fps 24 --resolution 640x360 --out renders/out

blender -b --factory-startup -P renders/scripts/render_clip.py -- \
  --model optiplex-power-brick --scene outdoor_driveway --motion push_in \
  --frames 12 --fps 24 --no-encode --keep-frames --out renders/out

python3 renders/scripts/render_clip.py --model wall-hook --dry-run
```

Flags: `--model`, `--part`, `--scene`, `--angle`, `--motion
turntable|orbit|push_in|static`, `--preset`, `--frames`, `--fps`, `--tier`,
`--samples`, `--resolution WxH`, `--out`, `--manifest`, `--pbr/--no-pbr`,
`--assets-root`, `--seed`, `--skip-existing`, `--keep-frames`, `--no-encode`,
`--dry-run`.

Named presets live under `clips.presets` in `config.yaml` (`hero_turntable`,
`detail_push`). Outputs:

```
renders/out/<model>/<part>/clips/<scene>/<motion>-<frames>f-<fps>fps.mp4
renders/out/<model>/<part>/clips/<scene>/<motion>-<frames>f-<fps>fps.json     # sidecar
renders/out/<model>/<part>/clips/<scene>/frames-<stem>/frame_%04d.png        # kept frames
```

`renders/stage/clips.py` is pure Python: `ClipSpec`, `build_ffmpeg_command`,
duration/frame maths, `encode_video`, `probe_video` and `validate_video`.
ffmpeg/ffprobe are required unless `--no-encode` / `--dry-run` is used.

---

## 7. Local film stages

`renders/scripts/film.py` is a local, offline recreation of a shot-based film
workflow. There is **no Scenario API, no network access and no spend**:
`request-price` returns a local estimate with `spend: 0`, `upload-capture`
publishes into a local capture library and `generate` renders a local master.

Run the 14 stages in order:

```
prepare-shot -> build-shot -> build-timeline -> render-capture ->
upload-capture -> prepare-composition -> request-price -> generate ->
prepare-review -> build-review-scene -> export-video -> render-video ->
export-case-study -> save-case-study
```

Out-of-order calls fail with a clear error (`state.json` tracks completed
stages). Blender is required for `build-shot`, `build-timeline`,
`render-capture`, `generate`, `build-review-scene` and `render-video`; the
other subcommands run under plain `python3` (or all of them under Blender).

```bash
# Shot/project definition YAML is renders/film/demo.yaml (or config film.projects)
blender -b --factory-startup -P renders/scripts/film.py -- prepare-shot --project demo
blender -b --factory-startup -P renders/scripts/film.py -- build-shot --project demo
blender -b --factory-startup -P renders/scripts/film.py -- build-timeline --project demo
blender -b --factory-startup -P renders/scripts/film.py -- render-capture --project demo --shot nas-studio
blender -b --factory-startup -P renders/scripts/film.py -- upload-capture --project demo
python3 renders/scripts/film.py prepare-composition --project demo
python3 renders/scripts/film.py request-price --project demo
blender -b --factory-startup -P renders/scripts/film.py -- generate --project demo
python3 renders/scripts/film.py prepare-review --project demo
blender -b --factory-startup -P renders/scripts/film.py -- build-review-scene --project demo
python3 renders/scripts/film.py export-video --project demo
blender -b --factory-startup -P renders/scripts/film.py -- render-video --project demo
python3 renders/scripts/film.py export-case-study --project demo
python3 renders/scripts/film.py save-case-study --project demo
```

Common flags: `--project` (default `demo`), `--shot` (shot/capture stages),
`--shots` (comma list), `--film/--shots-file`, `--out` (default `renders/out`),
`--manifest`, `--llm-model`, `--offline`, `--env-file`, `--tier`, `--frames`,
`--fps`, `--resolution WxH`, `--samples`, `--previs` (low-tier previs master),
`--name`, `--skip-existing`, `--json`.

Outputs under `renders/out/film/<project>/`:

```
shots/<shot>.json            # validated blockout spec (blockout graybox shots)
shots/<shot>.blend           # shot scene
timeline.json, timeline.blend # editable VSE sequence
captures/<shot>/<shot>.mp4  # rendered capture
composition/composition.json, price.json, master.mp4 | master-previs.mp4
review/review.json, review.blend, review.mp4
export/                      # exported video
case-study/                  # media, recipe, costs
case-study-<project>.zip     # sanitised case-study bundle
state.json                   # stage state
renders/out/film/captures/index.json  # local capture library index (and captures/<project>/<shot>/)
```

Shots can either be graybox blockouts from a description (LLM/template) or
reference a real `model` + `scene` to capture the actual render pipeline
(`demo.yaml` mixes both). `save-case-study` writes a ZIP containing media, the
recipe and costs after running `renders/film/sanitize.py`, which strips
credentials, API keys/Bearer tokens, e-mail addresses, UUIDs, absolute local
paths and URL credentials (tested in `test_film.py`).

---

## 8. PBR assets and HDRI (`render_model.py`)

Final-tier renders upgrade from pure procedural shading to a hybrid PBR
pipeline; preview-tier renders stay procedural and never touch the assets.

* **Vendored CC0 assets** under `renders/assets/` (provenance in
  [`renders/assets/CREDITS.md`](assets/CREDITS.md)): 26 PBR texture families at
  1k from Poly Haven and ambientCG plus 7 x 2k HDRIs from Poly Haven, all CC0.
  * `pbr/` — `albedo`, `normal`, `roughness`, `ao` (+ `metal`) maps:
    `asphalt`, `bark`, `brick`, `brushed_metal`, `carpet`, `concrete`,
    `dark_wood`, `fabric`, `garage_floor`, `grass`, `gravel`, `laminate_floor`,
    `leaves`, `metal_brushed`, `metal_painted`, `office_carpet`,
    `painted_metal_powder`, `plaster_paint`, `plastic`, `plastic_matte`,
    `rubber`, `sand`, `tile`, `white_plaster`, `wood`, `woven_fabric`.
  * `hdri/` — `studio_softbox`, `interior`, `overcast_outdoor`,
    `golden_hour_outdoor`, `clear_day_outdoor`, `server_room`, `workshop`.
  * Asset budget: 128 MiB (`pbr.TOTAL_SIZE_BUDGET_BYTES`), 26 required families.
* **Printed model** — procedural filament graph (STL meshes have no UVs), with
  the `final:` overrides in `presets.py`.
* **Scene materials** — `pbr.py` builds image-based Principled materials with
  box projection and colour tinting; `_props.M(name, colour, family=...)` and
  `bump_material(..., family=...)` route tagged surfaces to the matching
  family. Emissive, transparent and water surfaces stay procedural.
* **HDRI lighting** — studio/lifelike/outdoor final scenes pass
  `hdri="..."` to `_props.scene_world` -> `world_with_hdri`; camera rays keep
  the flat backdrop colour when `keep_background=True`, and a missing HDRI
  falls back to the procedural world.
* **Tier gating** — `defaults.pbr: final`, `tiers.preview.pbr: false`,
  `tiers.final.pbr: true`. Override with `--pbr` / `--no-pbr`; missing/invalid
  assets log a warning and fall back to procedural.
* **Sidecar** — `material.pbr`, `material.final`, `material.families`,
  `material.hdri`, and top-level `pbr: {requested, enabled, families, hdri}`.

Fetch/verify (optional network, CC0 only, idempotent — existing files whose
sha256 matches are skipped):

```bash
python3 renders/scripts/fetch_pbr_assets.py --verify            # verify vendored checksums (offline)
python3 renders/scripts/fetch_pbr_assets.py --dry-run           # show catalogue actions
python3 renders/scripts/fetch_pbr_assets.py                     # fetch missing/changed files
python3 renders/scripts/fetch_pbr_assets.py --only office_carpet --force
python3 renders/scripts/fetch_pbr_assets.py --kind hdri
```

Adding a new asset: add a `CATALOG` entry in `fetch_pbr_assets.py` (source URL,
author, licence CC0, maps), run it, and it regenerates `manifest.yaml` files and
`CREDITS.md`. `validate_assets.py` verifies PBR and HDRI files/sha256/budget.

---

## Render CLI (`render_model.py`)

```
blender -b --factory-startup -P renders/scripts/render_model.py -- [options]
```

| Flag | Description |
| --- | --- |
| `--model MODEL` | Model id, folder name, STL filename/stem, comma list, `all`, or the flag repeated. Required. |
| `--part PART` | Part id, STL filename/stem, comma list or `all`. Default: the model's primary part. |
| `--style STYLE` | `clean`, `printer`, `lifelike`, `household`, `outdoor`, comma list or `all`. |
| `--scene SCENE` | Scene name, comma list or `all`. |
| `--angles ANGLES` | Angle preset name, comma list or `all` (`hero` is an alias of `three_quarter`). |
| `--tier TIER` | `preview` (960×720, 24 samples) or `final` (1920×1440, 96 samples). |
| `--samples N` | Override Cycles samples. |
| `--resolution W` or `WxH` | Override resolution. |
| `--out DIR` | Output root (default `renders/out`). |
| `--pbr` / `--no-pbr` | Force PBR materials/HDRI on or off. |
| `--assets-root DIR` | Override the vendored assets root (default `renders/assets`). |
| `--scene-plan PATH` | Use a generated scene plan/recommendation to restrict scenes. |
| `--skip-existing` | Skip jobs whose PNG already exists. |
| `--seed N` | Override the manifest base seed. |
| `--dry-run` | Print planned jobs as JSON lines and exit (works without Blender too). |
| `--manifest PATH` | Use an alternate `config.yaml`. |

Exit codes: `0` success, `1` render/validation failure, `2` bad arguments or
manifest errors. `--help` works inside and outside Blender.

### Output layout

```
renders/out/<model-id>/<part-id>/<scene>/<angle>.png
renders/out/<model-id>/<part-id>/<scene>/<angle>.json   # metadata sidecar
```

Every render writes a sidecar next to the PNG (`schema_version`, `model`,
`model_name`, `part`, `part_name`, `stl`, `style`, `scene`, `angle`, `tier`,
`commit` from `git rev-parse HEAD`, `resolution`, `samples`, `seed`, `engine`,
`camera`, `material`, `scene_params`, `settings`, `placement`, `slot`,
`render_seconds`, `blender_version`, and `pbr` when applicable). `commit` is
`"unknown"` outside git and `validate_renders.py` flags it as an error.

## Curated gallery

```
renders/gallery/<model-id>/<style>/<scene>-<angle>.png              # primary part
renders/gallery/<model-id>/<part-id>/<style>/<scene>-<angle>.png    # other parts
```

`gallery.py [--from renders/out] [--to renders/gallery] [--curated] [--model]
[--style] [--scene] [--dry-run] [--json]` copies PNGs and writes an enriched
sidecar (source path, curated flag, primary flag, PNG sha256).

## Manifest (`renders/config.yaml`)

Top-level keys (version 1): `version`, `repository` (`models_root`,
`output_root`, `gallery_root`), `assets` (`root`, `pbr_manifest`,
`hdri_manifest`, `props_manifest`, `props_root`), `defaults` (`tier`,
`material`, `colour`, `angles`, `seed`, `pbr`: `final|always|off`), `tiers`
(`preview`/`final`: `resolution`, `samples`, `pbr`), `pipeline` (`briefs_root`,
`blockout_root`, `film_root`, `captures_root`, `clips_root`,
`environments_root`, `llm`: `model`, `enabled`, `max_retries`, `temperature`),
`clips` (`defaults`, `presets`), `environments` (`defaults`, `presets`),
`recommendations` (`max_scenes`, `output`), `film` (`project`, `defaults`,
`projects`), `printers` and `models`.

Each model entry has `id`, `name`, `folder`, `description`, `material`,
`colour`, `printers`, `angles`, `scenes`, `parts` (`id`, `name`, `file`,
`primary`, optional `material`, `colour`, `rotation_deg`, `mount`) and
`curated` (`{scene, angle}` picks).

`validate_assets.py` checks manifest structure, unique ids, model folders and
STL files, scene/printer/material/angle references, scene module files, the PBR
and HDRI manifests (files, sha256, required families, 128 MiB budget), the props
manifest (files, sha256, GLB bounds), brief YAML files and film project YAML.

```bash
python3 renders/scripts/validate_assets.py
python3 renders/scripts/validate_assets.py --skip-pbr-hashes      # fast, no sha256
python3 renders/scripts/validate_assets.py --skip-stl --json
python3 renders/scripts/validate_assets.py --skip-props --skip-briefs --skip-film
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
metadata (`scene_meta(...)`): model slot location/rotation, floor or wall mount,
camera target/crop/margin/azimuth/elevation overrides, and exposure.
`render_model.py` imports the STL, scales mm -> m, centres it on the `MODEL_SLOT`
empty according to the returned placement, assigns the filament material, sets
cameras for each angle preset, applies scene exposure/view settings and renders
with Cycles on CPU (fixed seed).

Scene contents follow Australian norms: summer Christmas (no snow, fireplaces
or radiators), 240 V GPOs with individual switches, metric dimensions,
right-hand-drive vehicles, Colorbond/weatherboard homes, Hills hoist, Australian
flora, Southern Hemisphere seasons and time-of-day sun presets.

### Angles

`hero` (alias of `three_quarter`, 38°, 24°), `three_quarter` (38°, 24°),
`front` (0°, 10°), `side` (90°, 10°), `rear` (155°, 22°), `top` (20°, 68°),
`detail` (−32°, 16°), `hero_low` (30°, 6°), `left` (−90°, 10°) — azimuth,
elevation in degrees relative to the slot's front axis. Wall-mounted parts
clamp azimuth to ±80° and elevation to −20°…72°.

### Printer profiles

`printer_interior_bambulab_p2s` (Bambu Lab P2S-class enclosed printer with
gantry, toolhead, AMS feed tube, chamber lighting) and
`printer_interior_elegoo_centauri_carbon` (Elegoo Centauri Carbon, no AMS).
Dimensions are nominal build volumes in millimetres (`printers` in config).

## Materials

Filament presets in `renders/materials/presets.py` (`petg`, `petg_hs_matte`,
`petg_cf`, `pla`, `pla_silk`, `tpu`), each parameterised by colour, provide
Principled BSDF values plus procedural layer-line bump and optional
speckle/colour variation for carbon-fibre fills. Models and parts select a
preset and hex colour in the manifest. Scene PBR materials come from
`renders/materials/pbr.py` as described above.

## Tests

```bash
python3 -m pytest renders/tests -q
```

* `test_core.py` — manifest, STL parsing, camera math, job planning, validators,
  gallery and contact sheets. Pure Python, fast.
* `test_pbr.py` — PBR/HDRI manifest loading and sha256 validation, budget, tier
  gating, family fallback, final preset merge, `hero` alias and the PBR section
  of `validate_assets.py --json`. Pure Python, fast.
* `test_llm.py` — brief/spec/recommendation schema validation, template
  fallback, prompt construction, mocked litellm completion + retry, `.env`
  loading precedence (process env wins) and missing-key errors.
* `test_blockout.py` — blockout planner, toggles, density ordering, prop
  placement determinism/explicit overrides, CLI `--plan-only`/`--no-props`, and
  a headless Blender build smoke.
* `test_assets_library.py` — props manifest validation, determinism and
  seed-based selection, placement geometry, wall mounts, explicit placements and
  scene queries.
* `test_film.py` — film project validation, stage state transitions/out-of-order
  errors, local estimate, case-study export and sanitisation.
* `test_360_clips.py` — 360/clip config resolution, ffmpeg command and
  duration/fps maths, stills collection/promotion/contact sheets, and Blender
  smokes for a 360 pano and a tiny clip.
* `test_blender_smoke.py` — headless `render_model.py` renders at 160×120 /
  4 samples: preview and `--skip-existing`; final tier asserting
  `material.pbr`, families and `hdri`; preview staying procedural; and final
  tier falling back cleanly with `--assets-root` pointing at a missing
  directory.

Blender smokes skip automatically when `blender` is not on `PATH`; set
`RENDERS_SKIP_BLENDER=1` to force-skip, or `BLENDER` to select a binary.

## Troubleshooting

* **`ffmpeg`/`ffprobe` not found** — clip encoding, `render_360.py --mode
  orbit` and the film capture/master/review stages need both on `PATH` (check
  with `ffmpeg -version`, `ffprobe -version`). Use `--no-encode`, `--no-render`
  or `--dry-run` to inspect plans without encoding.
* **LLM errors / missing key** — Passing `--llm-model` without a key fails with
  a clear `LLMConfigError`. Configure `.env` (see `.env.example`) or export
  `LLM_MODEL` + `LLM_API_KEY` (or a provider key); process env overrides `.env`.
  Install `litellm` and `python-dotenv` (`uv sync --extra llm`). Use `--offline`
  or omit `--llm-model` for the deterministic template fallback.
* **Blender missing** — pure-Python stages (`generate_scene.py`,
  `validate_assets.py`, `fetch_pbr_assets.py`, `blockout.py --plan-only`,
  `render_* --dry-run`, pure film subcommands) still work. Set `BLENDER` to a
  specific binary for Blender stages and tests.
* **OCIO warnings** — some Blender builds (including the validated 5.2.6 LTS)
  bundle an OCIO config newer than the linked OpenColorIO library.
  `render_model.py` patches it by copying the config into `renders/build/ocio`,
  downgrading `ocio_profile_version` and re-executing Blender with `OCIO` set.
  Set `RENDERS_DISABLE_OCIO_FIX=1` to skip; `[OpenColorIO Warning]` lines in
  stderr are harmless.
* **PBR fallback** — if assets are missing or invalid at final tier, renders
  warn and use procedural shading. Run
  `python3 renders/scripts/fetch_pbr_assets.py --verify` to diagnose.
* **Props not appearing** — check `renders/assets/props/manifest.yaml` and GLB
  files exist (`validate_assets.py`), and that the brief `environment` maps to a
  query in `placement.SCENE_PROP_QUERIES` (style fallbacks cover all styles).
  Use `--no-props` to confirm the blockout without them.

## Related tooling

Taskfile, pre-commit hooks, container definitions and GitHub Actions workflows
are maintained separately and invoke the commands documented above.
