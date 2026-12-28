"""Film production stages (local, no Scenario/network dependencies).

The submodules are importable without Blender; Blender-dependent work lives
inside functions that import ``bpy`` lazily.
"""

from renders.film.project import FilmProject, FilmValidationError, ShotDef, load_film_yaml, validate_film_yaml

__all__ = ["FilmProject", "FilmValidationError", "ShotDef", "load_film_yaml", "validate_film_yaml"]
