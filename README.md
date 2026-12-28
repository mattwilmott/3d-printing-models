# 3D Printing Models

A collection of 3D printable models by Chris Harris. Each folder holds the
STL files for printing, plus source files where available. All models are
released under the MIT license. See [LICENSE](LICENSE).

## Models

### 5-Drive NAS Enclosure

Enclosure for a 5-drive NAS build. The folder holds three parts:

| File | Description |
| --- | --- |
| `Caddy_-_V1.stl` | Drive caddy that holds one hard drive. |
| `Drive_Cage_-_V2.stl` | Cage that holds the drive caddies. |
| `Fan_Mount_V1.stl` | Mount for the cooling fan. |

### Mi50 Blower Fan

Blower fan body for a Mi50-style graphics card. The model replaces or adds
forced airflow cooling for the card.

| File | Description |
| --- | --- |
| `mi50-charris-blower-v2-Body.stl` | Blower fan body, version 2. |

### Optiplex Power Brick

Power brick mount sized for a Dell Optiplex small form factor case. The 4-bay
version holds four power bricks in place.

| File | Description |
| --- | --- |
| `optiplex-power-brick-4bay.stl` | Power brick holder, 4-bay version. |

### Wall Hook

Simple wall hook for hanging light items. The folder includes the FreeCAD
source and the printable STL.

| File | Description |
| --- | --- |
| `WallHook.FCStd` | FreeCAD source file. |
| `WallHook-Hook.stl` | Printable hook. |

## Render pipeline

The repository includes a procedural Blender render pipeline under `renders/`.
It renders each model as market-ready product shots across five styles:

* **Clean** — studio cyclorama and floating product shots (`studio_clean`, `floating`).
* **Printer** — textured PEI build plate (`build_plate`) and interior views of a Bambu Lab P2S or Elegoo Centauri Carbon (`printer_interior_*`).
* **Lifelike** — maker's bench, homelab PC, home office, office, server room, engine bay and right-hand-drive car dashboards (`lifelike_bench`, `homelab_pc`, `home_office`, `office`, `server_room`, `engine_bay`, `car_dashboard_patrol`, `car_dashboard_forester`).
* **Household** — Australian loungeroom, bathroom, laundry, bedroom, kids' bedroom, play room and garage.
* **Outdoor** — backyard, beach, golf course, racetrack, pool, garden shed, outdoor seating area and driveway.

All scene geometry and props are procedural and follow Australian norms
(240 V GPOs, right-hand-drive vehicles, summer Christmas, Colorbond, metric).
Final-tier renders add a hybrid PBR pipeline using vendored CC0 texture sets
and HDRIs from Poly Haven and ambientCG under `renders/assets/` (see
[`renders/assets/CREDITS.md`](renders/assets/CREDITS.md)), so everything works
offline. Renders are deterministic and headless, so they run in a container or
CI.

Beyond stills, the pipeline includes an LLM scene-brief wrapper with a
deterministic offline fallback (`renders/llm/`), a graybox blockout stage with
a procedural CC0 prop library (`renders/stage/`, `renders/assets/props/`), 360°
panoramas and turntable orbits, H.264 clips, and an offline shot-based film
workflow (`renders/film/`, `renders/scripts/film.py`).

```bash
# Validate the manifest, scene list, STL files and PBR/HDRI assets
python3 renders/scripts/validate_assets.py

# Render one preview shot (headless Blender, CPU Cycles)
blender -b --factory-startup -P renders/scripts/render_model.py -- \
  --model wall-hook --scene studio_clean --angles three_quarter \
  --tier preview --out renders/out

# Render every configured shot for one model at preview quality
blender -b --factory-startup -P renders/scripts/render_model.py -- \
  --model 5-drive-nas-enclosure --tier preview --out renders/out

# Promote curated shots into the committed gallery and validate both trees
python3 renders/scripts/gallery.py --from renders/out --to renders/gallery --curated
python3 renders/scripts/validate_renders.py --gallery renders/gallery --check-content
```

Working renders are written to `renders/out/` (gitignored); curated final
renders live in `renders/gallery/<model>/<style>/<scene>-<angle>.png` with a
JSON metadata sidecar next to each PNG. Model, scene, material and quality-tier
configuration is in [`renders/config.yaml`](renders/config.yaml); schema, CLI
flags, scene list, material presets and test instructions are documented in
[`renders/README.md`](renders/README.md).


## License

MIT. See [LICENSE](LICENSE).