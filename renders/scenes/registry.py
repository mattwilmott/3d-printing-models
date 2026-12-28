"""Pure-Python scene registry (no bpy imports).

Each entry describes a scene view and its style bucket. The actual scene
module is imported lazily so metadata tooling and unit tests never need
Blender.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SceneSpec:
    name: str
    style: str
    module: str
    description: str
    params: dict[str, Any] = field(default_factory=dict)
    camera_angles: tuple[str, ...] | None = None


_ALL: tuple[SceneSpec, ...] = (
    # Clean product renders
    SceneSpec("studio_clean", "clean", "renders.scenes.studio_clean",
              "Seamless cyclorama with softboxes and shadow catcher."),
    SceneSpec("floating", "clean", "renders.scenes.floating",
              "Product floating on air with rim lighting and a soft floor shadow."),
    # Printer
    SceneSpec("build_plate", "printer", "renders.scenes.build_plate",
              "Textured PEI build plate with purge line and skirt."),
    SceneSpec("printer_interior_bambulab_p2s", "printer", "renders.scenes.printer_interior",
              "Model on the build plate inside a Bambu Lab P2S-class enclosed printer.",
              params={"printer": "bambulab_p2s"}),
    SceneSpec("printer_interior_elegoo_centauri_carbon", "printer", "renders.scenes.printer_interior",
              "Model on the build plate inside an Elegoo Centauri Carbon enclosed printer.",
              params={"printer": "elegoo_centauri_carbon"}),
    # Lifelike
    SceneSpec("lifelike_bench", "lifelike", "renders.scenes.lifelike_bench",
              "Maker's workbench with tools, calipers and filament spools."),
    SceneSpec("homelab_pc", "lifelike", "renders.scenes.homelab_pc",
              "Homelab rack/HTPC corner with server gear and status LEDs."),
    SceneSpec("home_office", "lifelike", "renders.scenes.home_office",
              "Home office desk with monitor, keyboard and Australian GPO."),
    SceneSpec("office", "lifelike", "renders.scenes.office",
              "Commercial office desk with monitor, keyboard and task light."),
    SceneSpec("server_room", "lifelike", "renders.scenes.server_room",
              "Server room aisle with racks, patch cabling and cool lighting."),
    SceneSpec("engine_bay", "lifelike", "renders.scenes.engine_bay",
              "Open bonnet of an Australian 4WD engine bay."),
    SceneSpec("car_dashboard_patrol", "lifelike", "renders.scenes.car_dashboard",
              "RHD 4WD dashboard, Patrol-inspired, with vents and windscreen.",
              params={"theme": "patrol"}),
    SceneSpec("car_dashboard_forester", "lifelike", "renders.scenes.car_dashboard",
              "RHD SUV dashboard, Forester-inspired, with vents and windscreen.",
              params={"theme": "forester"}),
    # Household interiors (Australian)
    SceneSpec("loungeroom", "household", "renders.scenes.loungeroom",
              "Australian loungeroom with summer Christmas touches and a GPO."),
    SceneSpec("bathroom", "household", "renders.scenes.bathroom",
              "Australian bathroom with vanity, tapware and tiled wall."),
    SceneSpec("laundry", "household", "renders.scenes.laundry",
              "Australian laundry with trough, washing machine and wall GPO."),
    SceneSpec("bedroom", "household", "renders.scenes.bedroom",
              "Australian bedroom with bedside table and summer bedding."),
    SceneSpec("kids_bedroom", "household", "renders.scenes.kids_bedroom",
              "Australian kid's bedroom with toys and summer-school-holiday feel."),
    SceneSpec("play_room", "household", "renders.scenes.play_room",
              "Play room with low shelf, rug and toys."),
    SceneSpec("garage", "household", "renders.scenes.garage",
              "Australian garage with Colorbond door, workbench and 4WD."),
    # Outdoor (Southern Hemisphere)
    SceneSpec("outdoor_backyard", "outdoor", "renders.scenes.outdoor_backyard",
              "Sunny Australian backyard with lawn, Colorbond fence and eucalyptus."),
    SceneSpec("outdoor_beach", "outdoor", "renders.scenes.outdoor_beach",
              "Australian beach with sand, surf and summer sun."),
    SceneSpec("outdoor_golf_course", "outdoor", "renders.scenes.outdoor_golf_course",
              "Australian golf course green with sand bunker and gum trees."),
    SceneSpec("outdoor_racetrack", "outdoor", "renders.scenes.outdoor_racetrack",
              "Racetrack pit lane with kerbs, barriers and grandstand."),
    SceneSpec("outdoor_pool", "outdoor", "renders.scenes.outdoor_pool",
              "Backyard swimming pool with paving, fence and summer sun."),
    SceneSpec("outdoor_garden_shed", "outdoor", "renders.scenes.outdoor_garden_shed",
              "Colorbond garden shed with timber bench and garden tools."),
    SceneSpec("outdoor_seating_area", "outdoor", "renders.scenes.outdoor_seating_area",
              "Undercover outdoor seating area with timber deck and BBQ."),
    SceneSpec("outdoor_driveway", "outdoor", "renders.scenes.outdoor_driveway",
              "Suburban Australian driveway with brick veneer and 4WD."),
)

SCENES: dict[str, SceneSpec] = {s.name: s for s in _ALL}
STYLES: tuple[str, ...] = ("clean", "printer", "lifelike", "household", "outdoor")


def get_scene_spec(name: str) -> SceneSpec:
    try:
        return SCENES[name]
    except KeyError as exc:
        raise KeyError(f"Unknown scene view: {name!r}. Valid: {', '.join(SCENES)}") from exc


def import_scene_module(name: str):
    spec = get_scene_spec(name)
    return importlib.import_module(spec.module), spec
