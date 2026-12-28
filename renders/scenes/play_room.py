"""Play room with low shelf, rug and toys (Australian home)."""

from __future__ import annotations

import math

import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    params = params or {}
    width, depth, height = 4.4, 4.0, 2.6
    P.room(scene, width=width, depth=depth, height=height, floor_colour=P.TIMBER["spotted_gum"], wall_colour="#E9E4D8", floor_reflect=0.2)
    P.skirting(scene, width, depth)

    back_y = depth / 2.0 - 0.01
    # Large picture window looking to the backyard (bright summer day).
    P.window(location=(1.55, back_y, 1.45), size=(1.0, 1.2), name="PlayWindow", view="garden")

    # Low timber shelving unit along the back wall with canvas storage bins and toys.
    shelf_z = 0.82
    timber = P.bump_material("PlayShelf", "#C9A97A", roughness=0.45, scale=8.0, direction="X", strength=0.18, distortion=2.2, noise_detail=4.0, distance=0.002, family="wood")
    shelf_x = -0.85
    bu.box("ShelfSideL", (0.05, 0.36, shelf_z), (shelf_x - 0.9, back_y - 0.2, shelf_z / 2), material=timber, bevel=0.01)
    bu.box("ShelfSideR", (0.05, 0.36, shelf_z), (shelf_x + 0.9, back_y - 0.2, shelf_z / 2), material=timber, bevel=0.01)
    for z in (0.06, 0.33, 0.59, shelf_z):
        bu.box(f"ShelfBoard_{z}", (1.85, 0.36, 0.04), (shelf_x, back_y - 0.2, z), material=timber, bevel=0.008)
    bu.box("ShelfBackPanel", (1.85, 0.02, shelf_z), (shelf_x, back_y - 0.025, shelf_z / 2), material=P.M("ShelfBack", "#D9C7A8", roughness=0.6))
    bin_cols = ["#D94F3D", "#3F7FB5", "#4E9F6B", "#E4B93F", "#E28A3C", "#8E6BBF"]
    for i in range(4):
        col = bin_cols[i]
        bu.box(f"CanvasBin_{i}", (0.38, 0.3, 0.22), (shelf_x - 0.66 + i * 0.44, back_y - 0.21, 0.2), material=P.M(f"CanvasBin_{col}", col, roughness=0.88, sheen=0.25, family="fabric"), bevel=0.02)
        bu.box(f"CanvasBinHandle_{i}", (0.1, 0.012, 0.025), (shelf_x - 0.66 + i * 0.44, back_y - 0.365, 0.24), material=P.M("BinHandle", "#F1EDE2", roughness=0.95))
    # Middle shelf: books, puzzles, a wooden rainbow stacker.
    for i in range(5):
        bu.box(f"PlayBook_{i}", (0.045, 0.22, 0.22 + (i % 2) * 0.03), (shelf_x - 0.72 + i * 0.05, back_y - 0.2, 0.47), rotation=(0, 0.04 * (i - 2), 0), material=P.M(f"PlayBook_{bin_cols[i]}", bin_cols[i], roughness=0.6))
    for i, (w, col) in enumerate(((0.36, "#E28A3C"), (0.29, "#E4B93F"), (0.22, "#4E9F6B"), (0.15, "#3F7FB5"))):
        bu.box(f"RainbowStacker_{i}", (w, 0.06, 0.045), (shelf_x + 0.32, back_y - 0.22, 0.375 + i * 0.047), material=P.M(f"Stacker_{col}", col, roughness=0.45), bevel=0.02)
    # Top shelf: toy dinosaurs and a wooden puzzle.
    for i, col in enumerate(["#4E9F6B", "#D94F3D", "#E4B93F"]):
        bu.box(f"DinoBody_{i}", (0.18, 0.09, 0.09), (shelf_x - 0.62 + i * 0.28, back_y - 0.22, 0.665), material=P.M(f"Dino_{col}", col, roughness=0.5), bevel=0.025)
        bu.box(f"DinoNeck_{i}", (0.04, 0.07, 0.1), (shelf_x - 0.54 + i * 0.28, back_y - 0.22, 0.73), rotation=(0, 0.3, 0), material=P.M(f"Dino_{col}", col, roughness=0.5), bevel=0.02)
        bu.box(f"DinoTail_{i}", (0.14, 0.05, 0.05), (shelf_x - 0.73 + i * 0.28, back_y - 0.22, 0.65), rotation=(0, -0.35, 0), material=P.M(f"Dino_{col}", col, roughness=0.5), bevel=0.02)

    # Play table in the middle with train set / blocks / colouring.
    table_z = 0.56
    bu.box("PlayTableTop", (1.4, 0.8, 0.04), (-0.45, 0.55, table_z - 0.02), material=timber, bevel=0.015)
    for x in (-1.08, 0.18):
        for y in (0.2, 0.9):
            bu.box(f"PlayTableLeg_{x}_{y}", (0.05, 0.05, table_z - 0.04), (x, y, (table_z - 0.04) / 2), material=P.M("PlayTableLeg", "#3F7FB5", roughness=0.45, family="metal_painted"), bevel=0.01)
    # Wooden train tracks (oval) + train on the play table.
    track = P.M("TrackWood", "#C9A97A", roughness=0.55, family="wood")
    for i in range(6):
        a = i * math.pi / 3
        bu.box(f"TrackPiece_{i}", (0.3, 0.055, 0.012), (-0.45 + math.cos(a) * 0.55, 0.55 + math.sin(a) * 0.26, table_z + 0.006), rotation=(0, 0, a + math.pi / 2), material=track, bevel=0.003)
    bu.box("PlayTrain_0", (0.16, 0.09, 0.09), (-0.92, 0.55, table_z + 0.06), rotation=(0, 0, 0.0), material=P.M("PlayTrainRed", "#D94F3D", roughness=0.5, family="plastic_matte"), bevel=0.02)
    bu.cylinder("PlayTrainStack", 0.02, 0.06, (-0.95, 0.55, table_z + 0.13), material=P.M("PlayTrainStack", "#2B2D30", roughness=0.5), segments=12)
    bu.box("PlayTrain_1", (0.16, 0.09, 0.08), (-0.75, 0.55, table_z + 0.055), rotation=(0, 0, 0.0), material=P.M("PlayTrainBlue", "#3F7FB5", roughness=0.5, family="plastic_matte"), bevel=0.02)
    # Coloring paper and crayons on the play table.
    bu.box("ColourPaper", (0.3, 0.22, 0.004), (0.06, 0.65, table_z + 0.003), rotation=(0, 0, -0.14), material=P.M("ColourPaper", "#F4F1EA", roughness=0.85))
    for i, col in enumerate(["#D94F3D", "#4E9F6B", "#3F7FB5", "#E4B93F"]):
        bu.cylinder(f"Crayon_{i}", 0.006, 0.09, (-0.02 + i * 0.04, 0.55 + (i % 2) * 0.12, table_z + 0.007), rotation=(0, math.radians(90), 0.2 * i), material=P.M(f"Crayon_{col}", col, roughness=0.5), segments=10)
    # Toy blocks scattered on the rug.
    r = bu.rng(88)
    block_cols = ["#D94F3D", "#3F7FB5", "#E4B93F", "#4E9F6B"]
    for i in range(7):
        bu.box(f"PlayBlock_{i}", (0.075, 0.075, 0.075), (-0.25 + r.random() * 0.9, 1.35 + r.random() * 0.6, 0.04), rotation=(0, 0, r.random() * 1.2), material=P.M(f"PlayBlock_{block_cols[i % 4]}", block_cols[i % 4], roughness=0.45, family="plastic_matte"), bevel=0.008)

    # Big round play rug with soft colour rings.
    ring_cols = ["#C9D9CC", "#B7CBD9", "#E8D5B0", "#D9B7B7"]
    for i, col in enumerate(ring_cols):
        bu.cylinder(f"PlayRugRing_{i}", 0.95 - i * 0.2, 0.012, (-0.2, 0.55, 0.006 + i * 0.001), material=P.bump_material(f"PlayRug_{col}", col, roughness=0.95, scale=45.0, strength=0.3, distance=0.004, family="carpet"), segments=44)
    # Bookcase with picture books and a bean bag / reading nook.
    bu.box("NookMat", (1.1, 1.0, 0.02), (1.45, 0.65, 0.012), material=P.bump_material("NookMat", "#D9C7A8", roughness=0.95, scale=55.0, strength=0.3, distance=0.004, family="carpet"))
    bean = P.M("PlayBeanBag", "#3F7FB5", roughness=0.9, sheen=0.3, family="fabric")
    bu.sphere("PlayBeanBag", 0.36, (1.45, 0.5, 0.32), material=bean, scale=(1.0, 0.95, 0.85))
    bu.sphere("PlayBeanBagBack", 0.3, (1.45, 0.72, 0.52), material=bean, scale=(0.95, 0.7, 0.9))
    # Low book rack with colourful spines and a toy kitchen hint in the corner.
    for i in range(8):
        bu.box(f"NookBook_{i}", (0.04, 0.2, 0.24), (0.98 + i * 0.055, 0.22, 0.14), rotation=(0, 0.05 * (i - 3), 0), material=P.M(f"NookBook_{i}", block_cols[i % 4], roughness=0.6))
    bu.box("NookBookshelf", (0.62, 0.26, 0.36), (1.24, 0.22, 0.18), material=timber, bevel=0.012)

    # Australian GPOs with switches and a child-safety switch cover, plus light switch.
    P.gpo(location=(-0.3, back_y, 1.1), name="GPO_Play")
    P.gpo(location=(0.25, back_y, 1.1), name="GPO_Play2")
    P.light_switch(location=(2.05, back_y, 1.2), name="LightSwitch_Play")
    # Wall art: generic Australian animals / map prints (no licensed characters).
    for i, (x, col) in enumerate(((-1.55, "#E28A3C"), (-1.2, "#4E9F6B"), (-0.85, "#3F7FB5"))):
        bu.box(f"WallPrint_{i}", (0.26, 0.02, 0.34), (x, back_y - 0.015, 1.55), material=P.M(f"WallPrintFrame_{i}", col, roughness=0.5))
        bu.box(f"WallPrintPaper_{i}", (0.21, 0.004, 0.29), (x, back_y - 0.03, 1.55), material=P.M("WallPrintPaper", "#F4F1EA", roughness=0.8))

    P.scene_world(scene, colour=(0.045, 0.05, 0.06, 1.0), strength=0.68, hdri="interior", hdri_strength=0.28)
    bu.area_light("PlayWindowFill", location=(1.55, 1.2, 1.55), target=(0.2, 1.2, 0.8), energy=200.0, size=1.3, color=(0.95, 0.97, 1.0), temperature=5600)
    bu.area_light("PlayKey", location=(-0.8, 0.2, 2.4), target=(-0.2, 1.2, 0.75), energy=130.0, size=1.5, color=(1.0, 0.94, 0.85), temperature=4200)
    bu.area_light("PlayRim", location=(0.2, 2.1, 2.0), target=(-0.2, 1.6, 0.9), energy=80.0, size=0.9, color=(1.0, 0.92, 0.84))

    return scene_meta(
        slot=(-0.45, 0.55, table_z + 0.001),
        placement="floor",
        wall=(-0.3, back_y, 1.0),
        camera=P.camera_cfg(lens=38.0, margin=1.4, elevation_offset=4.0),
        exposure=-0.05,
        description="Play room with low shelf, rug, toys, train table and Australian GPOs",
    )
