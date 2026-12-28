# Asset credits and licensing

All vendored assets under `renders/assets/` are **CC0 1.0 Universal (public domain)**
from [Poly Haven](https://polyhaven.com/), downloaded at 1k (textures) / 2k (HDRIs)
resolution and stored in-repo so renders work fully offline (local, container, CI).
No attribution is legally required for CC0; credits are listed here as good practice
and for provenance.

## PBR texture sets (`renders/assets/pbr/`)

| Family | Source asset | Author(s) | License | Maps |
|---|---|---|---|---|
| `plastic` | [polystyrene](https://polyhaven.com/a/polystyrene) | Dario Barresi, Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `plastic_matte` | [polystyrene](https://polyhaven.com/a/polystyrene) | Dario Barresi, Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `wood` | [plywood](https://polyhaven.com/a/plywood) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `plaster_paint` | [painted_plaster_wall](https://polyhaven.com/a/painted_plaster_wall) | Amal Kumar | CC0-1.0 | albedo, ao, normal, roughness |
| `tile` | [floor_tiles_06](https://polyhaven.com/a/floor_tiles_06) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `metal_brushed` | [corrugated_iron](https://polyhaven.com/a/corrugated_iron) | Dimitrios Savva, Jenelle van Heerden | CC0-1.0 | albedo, ao, metal, normal, roughness |
| `metal_painted` | [painted_metal_shutter](https://polyhaven.com/a/painted_metal_shutter) | Charlotte Baglioni, Dario Barresi, Rico Cilliers | CC0-1.0 | albedo, ao, normal, roughness |
| `fabric` | [rough_linen](https://polyhaven.com/a/rough_linen) | Rico Cilliers, colormass | CC0-1.0 | albedo, ao, metal, normal, roughness |
| `carpet` | [dirty_carpet](https://polyhaven.com/a/dirty_carpet) | Rohit Seervi | CC0-1.0 | albedo, ao, normal, roughness |
| `concrete` | [smooth_concrete_floor](https://polyhaven.com/a/smooth_concrete_floor) | Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `rubber` | [rubber_tiles](https://polyhaven.com/a/rubber_tiles) | Amal Kumar | CC0-1.0 | albedo, ao, normal, roughness |
| `grass` | [leafy_grass](https://polyhaven.com/a/leafy_grass) | Charlotte Baglioni | CC0-1.0 | albedo, ao, normal, roughness |
| `sand` | [sand_01](https://polyhaven.com/a/sand_01) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `bark` | [eucalyptus_bark](https://polyhaven.com/a/eucalyptus_bark) | Charlotte Baglioni | CC0-1.0 | albedo, ao, normal, roughness |
| `leaves` | [forest_leaves_02](https://polyhaven.com/a/forest_leaves_02) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `gravel` | [gravel_floor](https://polyhaven.com/a/gravel_floor) | Jenelle van Heerden, Matterfield | CC0-1.0 | albedo, ao, normal, roughness |
| `asphalt` | [asphalt_01](https://polyhaven.com/a/asphalt_01) | Charlotte Baglioni, Dario Barresi | CC0-1.0 | albedo, ao, normal, roughness |
| `brick` | [brick_wall_001](https://polyhaven.com/a/brick_wall_001) | Dimitrios Savva, Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |

## HDRIs (`renders/assets/hdri/`)

| Key | Source asset | Author(s) | License | Resolution |
|---|---|---|---|---|
| `studio_softbox` | [studio_small_09](https://polyhaven.com/a/studio_small_09) | Sergej Majboroda | CC0-1.0 | 2k |
| `overcast_outdoor` | [overcast_soil_puresky](https://polyhaven.com/a/overcast_soil_puresky) | Jarod Guest, Sergej Majboroda | CC0-1.0 | 2k |
| `golden_hour_outdoor` | [industrial_sunset_02_puresky](https://polyhaven.com/a/industrial_sunset_02_puresky) | Jarod Guest, Sergej Majboroda | CC0-1.0 | 2k |
| `interior` | [brown_photostudio_02](https://polyhaven.com/a/brown_photostudio_02) | Sergej Majboroda | CC0-1.0 | 2k |

## Adding or replacing assets

1. Add the files under `renders/assets/pbr/<family>/` or `renders/assets/hdri/`.
2. Update the matching `manifest.yaml` with name, description, source URL, license,
   resolution, file sizes and `sha256` hashes.
3. Record the source in this file.
4. Run `python3 renders/scripts/validate_assets.py` (or `task assets:verify`) to confirm
   all referenced files exist, checksums match and the total stays within budget.
