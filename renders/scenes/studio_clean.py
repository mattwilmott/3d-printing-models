"""Clean studio product render: seamless cyclorama, softboxes, shadow catcher."""

from __future__ import annotations

import math

import bmesh
import bpy

from renders.scenes import _props as P
from renders.scenes._props import scene_meta
from renders.scripts import blender_utils as bu


def build(scene: bpy.types.Scene, params: dict | None = None) -> dict:
    """Seamless white sweep with three-point studio lighting and a floating look."""
    params = params or {}
    # Cyclorama: floor curving up into a back wall, built as a single swept profile.
    sweep_mat = P.M("Cyclorama", "#EDEBE6", roughness=0.72, specular=0.35, family="plaster_paint")
    points = [(-3.5, 0.0), (1.4, 0.0)]
    radius = 0.9
    for i in range(1, 13):
        a = (math.pi / 2) * i / 12
        points.append((1.4 + radius * math.sin(a), radius * (1 - math.cos(a))))
    points += [(1.4 + radius, 3.0)]
    profile = [(p[0], p[1]) for p in points] + [(3.5, 3.0), (3.5, -0.05), (-3.5, -0.05)]
    # Extrude along X by building the sweep as a mesh.
    bm = bmesh.new()
    xs = (-4.0, 4.0)
    verts = [[bm.verts.new((x, y, z)) for (y, z) in profile] for x in xs]
    for i in range(len(profile) - 1):
        for j in range(len(xs) - 1):
            bm.faces.new((verts[j][i], verts[j + 1][i], verts[j + 1][i + 1], verts[j][i + 1]))
    bm.normal_update()
    mesh = bpy.data.meshes.new("Cyclorama")
    bm.to_mesh(mesh)
    bm.free()
    cyc = bpy.data.objects.new("Cyclorama", mesh)
    cyc.data.materials.append(sweep_mat)
    bu.link(cyc)

    # Subtle product plinth (plinth gives shadow catcher a clean contact point).
    plinth_mat = P.M("Plinth", "#F6F4EF", roughness=0.55, family="plaster_paint")
    plinth_r = 0.42
    plinth = bu.cylinder("Plinth", plinth_r, 0.05, location=(0.0, 0.26, 0.025), material=plinth_mat, segments=64, bevel=0.006)
    bu.shade_smooth(plinth, 50)

    # Shadow catcher disc sits on the plinth top.
    catcher = bu.cylinder("ShadowCatcher", plinth_r, 0.004, location=(0.0, 0.26, 0.062), material=P.M("ShadowCatcherMat", "#EDEBE6", roughness=0.8), segments=64)
    bu.shadow_catcher(catcher)

    # Lighting: large key softbox, fill and a warm rim strip.
    bu.area_light("KeySoftbox", location=(-1.7, -1.5, 2.2), target=(0.0, 0.26, 0.35), energy=520.0, size=1.8, color=(1.0, 0.97, 0.93), temperature=5600)
    bu.area_light("FillSoftbox", location=(2.2, -1.4, 1.2), target=(0.0, 0.26, 0.3), energy=160.0, size=1.6, color=(0.86, 0.92, 1.0), temperature=6800)
    bu.area_light("RimStrip", location=(0.4, 2.2, 1.8), target=(0.0, 0.26, 0.35), energy=300.0, size=0.5, size_y=1.6, color=(1.0, 0.95, 0.88))
    bu.area_light("TopStrip", location=(0.0, 0.26, 3.0), target=(0.0, 0.26, 0.3), energy=180.0, size=1.4, size_y=0.4, color=(1.0, 1.0, 1.0))

    P.scene_world(scene, colour=(0.045, 0.047, 0.052, 1.0), strength=1.0, hdri="studio_softbox", hdri_strength=0.45)

    return scene_meta(
        slot=(0.0, 0.26, 0.064),
        placement="floor",
        camera=P.camera_cfg(lens=60.0, margin=1.22, angles={"top": (20.0, 58.0)}),
        exposure=0.0,
        description="Clean studio cyclorama with softboxes and shadow catcher",
    )
