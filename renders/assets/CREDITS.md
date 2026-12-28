# Asset credits and licensing

All vendored assets under `renders/assets/` are **CC0 1.0 Universal (public domain)**
from [Poly Haven](https://polyhaven.com/) and [ambientCG](https://ambientcg.com/),
downloaded at 1k JPG maps (textures) / 2k HDRIs and stored in-repo so renders work
fully offline (local, container, CI). Additional families can be re-fetched or added
with `python3 renders/scripts/fetch_pbr_assets.py` (idempotent, CC0 only).
No attribution is legally required for CC0; credits are listed here as good practice
and for provenance.

## PBR texture sets (`renders/assets/pbr/`)

| Family | Source asset | Author(s) | License | Maps |
|---|---|---|---|---|
| `asphalt` | [asphalt](https://polyhaven.com/a/asphalt_01) | Charlotte Baglioni, Dario Barresi | CC0-1.0 | albedo, ao, normal, roughness |
| `bark` | [bark](https://polyhaven.com/a/eucalyptus_bark) | Charlotte Baglioni | CC0-1.0 | albedo, ao, normal, roughness |
| `brick` | [brick](https://polyhaven.com/a/brick_wall_001) | Dimitrios Savva, Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `brushed_metal` | [Metal009](https://ambientcg.com/view?id=Metal009) | ambientCG | CC0-1.0 | albedo, metal, normal, roughness |
| `carpet` | [carpet](https://polyhaven.com/a/dirty_carpet) | Rohit Seervi | CC0-1.0 | albedo, ao, normal, roughness |
| `concrete` | [concrete](https://polyhaven.com/a/smooth_concrete_floor) | Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `dark_wood` | [dark_wood](https://polyhaven.com/a/dark_wood) | Dario Barresi, Dimitrios Savva, Rico Cilliers | CC0-1.0 | albedo, ao, normal, roughness |
| `fabric` | [fabric](https://polyhaven.com/a/rough_linen) | Rico Cilliers, colormass | CC0-1.0 | albedo, ao, metal, normal, roughness |
| `garage_floor` | [garage_floor](https://polyhaven.com/a/garage_floor) | Jenelle van Heerden | CC0-1.0 | albedo, ao, normal, roughness |
| `grass` | [grass](https://polyhaven.com/a/leafy_grass) | Charlotte Baglioni | CC0-1.0 | albedo, ao, normal, roughness |
| `gravel` | [gravel](https://polyhaven.com/a/gravel_floor) | Jenelle van Heerden, Matterfield | CC0-1.0 | albedo, ao, normal, roughness |
| `laminate_floor` | [laminate_floor](https://polyhaven.com/a/laminate_floor) | Dario Barresi, Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `leaves` | [leaves](https://polyhaven.com/a/forest_leaves_02) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `metal_brushed` | [metal_brushed](https://polyhaven.com/a/corrugated_iron) | Dimitrios Savva, Jenelle van Heerden | CC0-1.0 | albedo, ao, metal, normal, roughness |
| `metal_painted` | [metal_painted](https://polyhaven.com/a/painted_metal_shutter) | Charlotte Baglioni, Dario Barresi, Rico Cilliers | CC0-1.0 | albedo, ao, normal, roughness |
| `office_carpet` | [Carpet012](https://ambientcg.com/view?id=Carpet012) | ambientCG | CC0-1.0 | albedo, ao, normal, roughness |
| `painted_metal_powder` | [Metal027](https://ambientcg.com/view?id=Metal027) | ambientCG | CC0-1.0 | albedo, metal, normal, roughness |
| `plaster_paint` | [plaster_paint](https://polyhaven.com/a/painted_plaster_wall) | Amal Kumar | CC0-1.0 | albedo, ao, normal, roughness |
| `plastic` | [plastic](https://polyhaven.com/a/polystyrene) | Dario Barresi, Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `plastic_matte` | [plastic_matte](https://polyhaven.com/a/polystyrene) | Dario Barresi, Dimitrios Savva | CC0-1.0 | albedo, ao, normal, roughness |
| `rubber` | [rubber](https://polyhaven.com/a/rubber_tiles) | Amal Kumar | CC0-1.0 | albedo, ao, normal, roughness |
| `sand` | [sand](https://polyhaven.com/a/sand_01) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `tile` | [tile](https://polyhaven.com/a/floor_tiles_06) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `white_plaster` | [white_plaster_02](https://polyhaven.com/a/white_plaster_02) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `wood` | [wood](https://polyhaven.com/a/plywood) | Rob Tuytel | CC0-1.0 | albedo, ao, normal, roughness |
| `woven_fabric` | [Fabric061](https://ambientcg.com/view?id=Fabric061) | ambientCG | CC0-1.0 | albedo, ao, normal, roughness |

## HDRIs (`renders/assets/hdri/`)

| Key | Source asset | Author(s) | License | Resolution |
|---|---|---|---|---|
| `clear_day_outdoor` | [kloofendal_43d_clear_puresky](https://polyhaven.com/a/kloofendal_43d_clear_puresky) | Greg Zaal | CC0-1.0 | 2k |
| `golden_hour_outdoor` | [golden_hour_outdoor](https://polyhaven.com/a/industrial_sunset_02_puresky) | Jarod Guest, Sergej Majboroda | CC0-1.0 | 2k |
| `interior` | [interior](https://polyhaven.com/a/brown_photostudio_02) | Sergej Majboroda | CC0-1.0 | 2k |
| `overcast_outdoor` | [overcast_outdoor](https://polyhaven.com/a/overcast_soil_puresky) | Jarod Guest, Sergej Majboroda | CC0-1.0 | 2k |
| `server_room` | [small_empty_room_2](https://polyhaven.com/a/small_empty_room_2) | Sergej Majboroda | CC0-1.0 | 2k |
| `studio_softbox` | [studio_softbox](https://polyhaven.com/a/studio_small_09) | Sergej Majboroda | CC0-1.0 | 2k |
| `workshop` | [skylit_garage](https://polyhaven.com/a/skylit_garage) | Greg Zaal, Rico Cilliers | CC0-1.0 | 2k |

## Adding or replacing assets

1. Add the files under `renders/assets/pbr/<family>/` or `renders/assets/hdri/`.
2. Update the matching `manifest.yaml` with name, description, source URL, license,
   resolution, file sizes and `sha256` hashes.
3. Record the source in this file (or add a catalog entry to
   `renders/scripts/fetch_pbr_assets.py` and run it).
4. Run `python3 renders/scripts/validate_assets.py` (or `task assets:verify`) to confirm
   all referenced files exist, checksums match and the total stays within budget.
