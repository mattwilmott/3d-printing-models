"""Pure-Python camera, look-at and deterministic seed helpers.

Uses the same conventions as Blender: cameras look down their local -Z axis
with local +Y up, and Euler angles are XYZ (R = Rz @ Ry @ Rx). Kept free of
bpy/mathutils so unit tests can exercise it with the system Python.
"""

from __future__ import annotations

import hashlib
import math
from typing import Iterable, Sequence

Vec3 = tuple[float, float, float]


def _normalize(v: Sequence[float]) -> Vec3:
    length = math.sqrt(sum(c * c for c in v))
    if length < 1e-12:
        raise ValueError("Cannot normalise a zero-length vector")
    return (v[0] / length, v[1] / length, v[2] / length)


def _cross(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _sub(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def look_at_matrix(location: Sequence[float], target: Sequence[float], up: Sequence[float] = (0.0, 0.0, 1.0)) -> tuple[tuple[float, float, float], ...]:
    """Return the 3x3 rotation matrix whose columns are local X, Y, Z axes.

    Local -Z points at ``target``; local +Y is as close to ``up`` as possible.
    """
    forward = _normalize(_sub(target, location))
    right = _cross(forward, up)
    if math.sqrt(sum(c * c for c in right)) < 1e-6:
        # Degenerate: looking straight up/down. Fall back to world +Y as up.
        right = _cross(forward, (0.0, 1.0, 0.0))
    right = _normalize(right)
    true_up = _normalize(_cross(right, forward))
    back = (-forward[0], -forward[1], -forward[2])
    return (
        (right[0], true_up[0], back[0]),
        (right[1], true_up[1], back[1]),
        (right[2], true_up[2], back[2]),
    )


def matrix_to_euler_xyz(m: Sequence[Sequence[float]]) -> Vec3:
    """Convert a 3x3 rotation matrix to XYZ Euler angles in radians (R = Rz Ry Rx)."""
    sy = -m[2][0]
    sy = max(-1.0, min(1.0, sy))
    y = math.asin(sy)
    if abs(sy) < 0.999999:
        x = math.atan2(m[2][1], m[2][2])
        z = math.atan2(m[1][0], m[0][0])
    else:
        # Gimbal lock: fold the Z rotation into X.
        x = math.atan2(-m[1][2], m[1][1])
        z = 0.0
    return (x, y, z)


def look_at_euler(location: Sequence[float], target: Sequence[float], up: Sequence[float] = (0.0, 0.0, 1.0)) -> Vec3:
    """Euler XYZ rotation (radians) for a Blender camera at ``location`` looking at ``target``."""
    return matrix_to_euler_xyz(look_at_matrix(location, target, up))


def orbit_position(
    target: Sequence[float],
    distance: float,
    azimuth_deg: float,
    elevation_deg: float,
) -> Vec3:
    """Position on an orbit around ``target``.

    Azimuth 0 places the camera on the -Y side of the target (Blender's front
    view); positive azimuth orbits towards +X; positive elevation raises the
    camera towards +Z.
    """
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    horizontal = distance * math.cos(el)
    return (
        target[0] + horizontal * math.sin(az),
        target[1] - horizontal * math.cos(az),
        target[2] + distance * math.sin(el),
    )


# Angle presets used by the manifest and scene modules: (azimuth_deg, elevation_deg).
ANGLE_PRESETS: dict[str, tuple[float, float]] = {
    "hero": (38.0, 24.0),
    "three_quarter": (38.0, 24.0),
    "front": (0.0, 10.0),
    "side": (90.0, 10.0),
    "rear": (155.0, 22.0),
    "top": (20.0, 68.0),
    "detail": (-32.0, 16.0),
    "hero_low": (30.0, 6.0),
    "left": (-90.0, 10.0),
}


def angle_orbit(angle: str) -> tuple[float, float]:
    try:
        return ANGLE_PRESETS[angle]
    except KeyError as exc:
        raise KeyError(f"Unknown camera angle {angle!r}. Valid: {', '.join(ANGLE_PRESETS)}") from exc


def framing_distance(
    size: Sequence[float],
    lens_mm: float,
    aspect: float = 4.0 / 3.0,
    sensor_width_mm: float = 36.0,
    margin: float = 1.22,
) -> float:
    """Distance at which a bounding box ``size`` (metres) fits comfortably in frame."""
    sx, sy, sz = size
    radius = 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)
    radius = max(radius, 1e-4)
    sensor_height = sensor_width_mm / aspect
    half_fov_x = math.atan(sensor_width_mm / (2.0 * lens_mm))
    half_fov_y = math.atan(sensor_height / (2.0 * lens_mm))
    half_fov = min(half_fov_x, half_fov_y)
    return (radius / math.sin(half_fov)) * margin


def camera_location(
    target: Sequence[float],
    size: Sequence[float],
    lens_mm: float,
    angle: str,
    aspect: float = 4.0 / 3.0,
    margin: float = 1.22,
    azimuth_offset: float = 0.0,
    elevation_offset: float = 0.0,
    crop: float = 1.0,
) -> tuple[Vec3, Vec3]:
    """Compute (location, euler) for a product camera around the origin-ish target."""
    az, el = angle_orbit(angle)
    distance = framing_distance(size, lens_mm, aspect, margin=margin) * crop
    location = orbit_position(target, distance, az + azimuth_offset, el + elevation_offset)
    return location, look_at_euler(location, target)


def deterministic_seed(base: int, *parts: object) -> int:
    """Stable per-job seed so renders are reproducible across machines/runs."""
    digest = hashlib.sha256(":".join(str(p) for p in (base,) + parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 2_147_483_647


def parse_resolution(value: str | Iterable[int]) -> tuple[int, int]:
    """Parse '1920x1440' or [1920, 1440] into positive (width, height)."""
    if isinstance(value, str):
        text = value.lower().strip()
        if "x" in text:
            w_s, h_s = text.split("x", 1)
            w, h = int(w_s), int(h_s)
        else:
            raise ValueError(f"Resolution must be WIDTHxHEIGHT: {value!r}")
    else:
        w, h = list(value)  # type: ignore[misc]
        w, h = int(w), int(h)
    if w <= 0 or h <= 0:
        raise ValueError(f"Resolution dimensions must be positive: {w}x{h}")
    return w, h
