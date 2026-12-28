"""Procedural Blender scene modules for the render pipeline.

Importing this package does not import bpy; scene modules are loaded lazily by
render_model.py via scenes.registry.
"""

from renders.scenes.registry import SCENES, STYLES, SceneSpec, get_scene_spec, import_scene_module

__all__ = ["SCENES", "STYLES", "SceneSpec", "get_scene_spec", "import_scene_module"]
