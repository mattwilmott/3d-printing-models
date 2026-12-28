"""Scene staging helpers: prop placement, blockout, 360 environments, stills and clips.

Pure-Python planning helpers live at module top level; anything that touches
``bpy`` imports it lazily inside functions so the package is importable (and
testable) without Blender.
"""
